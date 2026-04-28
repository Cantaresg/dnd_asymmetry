"""
Local speech ingestion + VAD/transcription helpers.

Design goals:
- Work without optional ML dependencies (safe fallback).
- Use local STT first when available (faster-whisper).
- Provide optional cleanup hook for a small local LLM (Qwen-like).
"""
from __future__ import annotations

import os
import math
import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class SpeechChunk:
    session_id: str
    source_type: str  # "player" | "dm"
    source_id: str
    pcm16: bytes
    sample_rate: int
    ts_start_ms: int
    ts_end_ms: int


def rms_from_pcm16_mono(pcm16: bytes) -> float:
    if not pcm16:
        return 0.0
    n = len(pcm16) // 2
    if n <= 0:
        return 0.0
    acc = 0.0
    for i in range(0, len(pcm16) - 1, 2):
        # little-endian int16
        v = int.from_bytes(pcm16[i:i + 2], byteorder="little", signed=True) / 32768.0
        acc += v * v
    return math.sqrt(acc / n)


class LocalSpeechService:
    def __init__(self):
        self.vad_rms_threshold = float(os.getenv("VOICE_VAD_RMS", "0.018"))
        self.min_chunk_ms = int(os.getenv("VOICE_MIN_CHUNK_MS", "600"))
        self.enable_cleanup = os.getenv("VOICE_ENABLE_CLEANUP", "0").lower() in ("1", "true", "yes", "on")
        self.stt_model_name = os.getenv("VOICE_STT_MODEL", "base")
        self._stt = None
        self._stt_error = None
        self._load_stt()

    def _load_stt(self) -> None:
        try:
            # Optional dependency.
            from faster_whisper import WhisperModel  # type: ignore
            device = os.getenv("VOICE_STT_DEVICE", "auto")
            compute = os.getenv("VOICE_STT_COMPUTE", "int8")
            self._stt = WhisperModel(self.stt_model_name, device=device, compute_type=compute)
        except Exception as exc:  # noqa: BLE001
            self._stt = None
            self._stt_error = str(exc)

    def should_process(self, chunk: SpeechChunk) -> tuple[bool, float]:
        dur_ms = max(1, int(chunk.ts_end_ms - chunk.ts_start_ms))
        if dur_ms < self.min_chunk_ms:
            return False, 0.0
        rms = rms_from_pcm16_mono(chunk.pcm16)
        return rms >= self.vad_rms_threshold, rms

    def transcribe_pcm16(self, pcm16: bytes, sample_rate: int) -> tuple[str, float]:
        """
        Returns: (raw_text, confidence)
        """
        if not pcm16:
            return "", 0.0

        # If no STT runtime, return a minimal placeholder that still logs speech activity.
        if self._stt is None:
            return "[speech detected]", 0.2

        try:
            import numpy as np  # type: ignore

            audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
            if sample_rate and sample_rate != 16000:
                # Light, dependency-free downsample via linear interpolation.
                old_n = len(audio)
                new_n = int(old_n * 16000 / sample_rate)
                if new_n > 8:
                    x_old = np.linspace(0.0, 1.0, old_n, dtype=np.float32)
                    x_new = np.linspace(0.0, 1.0, new_n, dtype=np.float32)
                    audio = np.interp(x_new, x_old, audio).astype(np.float32)

            segments, info = self._stt.transcribe(audio, language=os.getenv("VOICE_LANG", None), vad_filter=False)
            text_parts = []
            conf_vals = []
            for s in segments:
                t = (s.text or "").strip()
                if t:
                    text_parts.append(t)
                    # faster-whisper exposes avg_logprob per segment.
                    lp = float(getattr(s, "avg_logprob", -1.5))
                    conf_vals.append(max(0.0, min(1.0, math.exp(lp))))
            text = " ".join(text_parts).strip()
            if not text:
                return "", 0.0
            conf = sum(conf_vals) / len(conf_vals) if conf_vals else 0.5
            return text, conf
        except Exception:
            return "[speech detected]", 0.2

    def cleanup_text(self, raw_text: str) -> str:
        """
        Optional lightweight cleanup, reserved for future local Qwen integration.
        """
        if not raw_text:
            return ""
        # Placeholder deterministic cleanup even when model disabled.
        cleaned = " ".join(raw_text.strip().split())
        if not self.enable_cleanup:
            return cleaned
        # Future: call local Qwen endpoint/runtime here.
        return cleaned

    def process_chunk(self, chunk: SpeechChunk) -> Optional[dict]:
        ok, rms = self.should_process(chunk)
        if not ok:
            return None
        raw_text, conf = self.transcribe_pcm16(chunk.pcm16, chunk.sample_rate)
        if not raw_text.strip():
            return None
        clean_text = self.cleanup_text(raw_text)
        return {
            "source_type": chunk.source_type,
            "source_id": chunk.source_id,
            "ts_start": chunk.ts_start_ms,
            "ts_end": chunk.ts_end_ms,
            "raw_text": raw_text,
            "clean_text": clean_text,
            "confidence": conf,
            "status": "final",
            "rms": rms,
            "processed_at": int(time.time() * 1000),
        }

