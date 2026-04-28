# Accessory Tools Plan

## Scope

Accessory tools for DM-to-player hidden information delivery:

1. Autostereogram cipher
2. Autostereogram decoder
3. Stereogram steganography cipher
4. Stereogram steganography decoder
5. Pulse image hidden-QR creator
6. Frequency-synced scanner
7. Stacked transparency cipher
8. Stacked transparency decipher
9. Temporal split image cipher
10. Temporal split image decipher
11. Dual-key reveal
12. Moire pair cipher
13. Moire pair decipher
14. Parallax pair cipher
15. Parallax pair decipher
16. Angle-dependent decipher
17. Frequency-domain cipher
18. Frequency-domain decipher
19. Microtexture glyph cipher
20. Microtexture glyph decipher
21. Audio-assisted image unlock
22. Audio FFT filter cipher
23. Audio FFT filter decipher

## Build Order (Recommended)

1. `stacked_transparency_cipher` + `stacked_transparency_decipher`
2. `pulse_qr_creator` + `frequency_synced_scanner`
3. `autostereogram_cipher` + `autostereogram_decoder`
4. `stereogram_steganography_cipher` + `stereogram_steganography_decoder`
5. `temporal_split_cipher` + `temporal_split_decipher`
6. `dual_key_reveal`
7. `moire_pair_cipher` + `moire_pair_decipher`
8. `parallax_pair_cipher` + `parallax_pair_decipher`
9. `angle_dependent_decipher`
10. `frequency_domain_cipher` + `frequency_domain_decipher`
11. `microtexture_glyph_cipher` + `microtexture_glyph_decipher`
12. `audio_assisted_unlock`

Rationale: stacking has highest gameplay clarity and lowest technical risk, making it ideal as first implementation.

## Phases

### Phase 0 - Shared Foundations

- Define common payload format (`tool_id`, `version`, `content_type`, `payload`, `checksum`, `expires_at`).
- Define criteria targeting model for DM push.
- Define event logging schema for decode attempts.

### Phase 1 - Stacked Transparency (MVP)

- Generator: produce 2-of-2 shares with alignment markers.
- Decipher: allow upload/camera of shares, auto-align, blend, reveal hidden image.
- Fallback: DM can force reveal if decode fails.

### Phase 2 - Pulse QR

- Generator: create alternating frame sequences carrying hidden QR data.
- Scanner: frame sampling and temporal reconstruction.
- Reliability tools: confidence score and user guidance.

### Phase 3 - Autostereogram

- Generator: controlled repeat pattern + depth payload.
- Decoder: perspective correction + disparity extraction + payload parse.

### Phase 4 - Stereogram Steganography

- Generator: frequency/channel embedding with error correction.
- Decoder: extraction pipeline + decode confidence.

### Phase 5 - Temporal Split Image

- Generator: split hidden payload across 2-4 temporal frames.
- Decoder: recombine captured frames (xor/additive) to recover payload.

### Phase 6 - Dual-key Reveal

- Single artifact with key-dependent decode output.
- Key sources: player class, faction, item tag, or authored secret key.

### Phase 7 - Moire Pair Cards

- Generator: base card + overlay key card.
- Decoder: digital alignment/overlay reveals hidden symbol.

### Phase 8 - Parallax Pair

- Generator: pair with controlled spatial disparity.
- Decoder: computes pair disparity and reconstructs hidden layer.

### Phase 9 - Angle-dependent Decode

- Decoder applies perspective/pose correction to recover warped payload.

### Phase 10 - Frequency-domain + Microtexture + Audio-assisted

- Frequency-domain: DCT/FFT band embedding and extraction.
- Microtexture: local orientation encoding and decode.
- Audio-assisted: visual decode pipeline gated by synchronized audio key.
- Audio FFT filter: hide/recover voice in noisy mixes using target FFT passbands.

## Exit Criteria Per Tool

- Can be authored by DM in UI.
- Can be pushed by criteria to selected players.
- Player decode flow completes under 60 seconds on median device.
- Accessibility fallback exists and is testable.
- Telemetry is captured for success/failure.
- Includes a standalone browser trial page at `static/<tool_name>_trial.html`.

## Implementation Plan (Execution Order)

Use this as the active build/debug sequence from now on.

### Track A - Already Scaffolded (debug and harden first)

1. `stacked_transparency_cipher` + `stacked_transparency_decipher`
   - Trial: `static/stacked_cipher_trial.html`
   - Current status: implemented MVP flow; needs debugging/hardening.
2. `pulse_qr_creator` + `frequency_synced_scanner`
   - Trial: `static/pulse_qr_trial.html`
   - Current status: scaffolded; needs true sync accumulation and reliability passes.
3. `autostereogram_cipher` + `autostereogram_decoder`
   - Trial: `static/autostereogram_trial.html`
   - Current status: controlled-format trial; needs camera/pose robustness.
4. `stereogram_steganography_cipher` + `stereogram_steganography_decoder`
   - Trial: `static/stereogram_steganography_trial.html`
   - Current status: LSB baseline trial; needs stronger error correction and noise tolerance.

### Track B - Next Implementations (easy -> hard)

5. `temporal_split_cipher` + `temporal_split_decipher`
   - Trial target: `static/temporal_split_trial.html`
6. `dual_key_reveal`
   - Trial target: `static/dual_key_reveal_trial.html`
7. `moire_pair_cipher` + `moire_pair_decipher`
   - Trial target: `static/moire_pair_trial.html`
8. `parallax_pair_cipher` + `parallax_pair_decipher`
   - Trial target: `static/parallax_pair_trial.html`
9. `angle_dependent_decipher`
   - Trial target: `static/angle_dependent_trial.html`
10. `frequency_domain_cipher` + `frequency_domain_decipher`
    - Trial target: `static/frequency_domain_trial.html`
11. `microtexture_glyph_cipher` + `microtexture_glyph_decipher`
    - Trial target: `static/microtexture_glyph_trial.html`
12. `audio_assisted_unlock`
   - Trial target: `static/audio_assisted_trial.html`
13. `audio_fft_filter_cipher` + `audio_fft_filter_decipher`
   - Trial target: `static/audio_fft_filter_trial.html`

### Per-tool Delivery Checklist

For each tool in order:

1. Build/upgrade trial page until decode loop is stable.
2. Add/verify API contract and payload schema.
3. Integrate DM authoring + player decipher flow.
4. Add consumed/replay safety rules where applicable.
5. Run device variance checks and log failure modes in `bugs.md`.
6. Record completion and next hardening tasks in `todo.md`.

### Debug Gates Before Advancing to Next Tool

- Trial page works for at least 3 consecutive runs.
- No blocker-level issue remains open in `bugs.md`.
- Basic fallback path is present and tested.
- Tool meets minimum acceptance behavior for a live table demo.
