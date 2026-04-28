# TODO

## Global

- [ ] Finalize payload contract and versioning.
- [ ] Add criteria targeting integration points.
- [ ] Add shared telemetry event emitters.
- [ ] Define fallback reveal policy and permissions.
- [ ] Enforce trial-page convention: `static/<tool_name>_trial.html` for every tool.

## Stacked Transparency (Implement First)

### Cipher

- [ ] Define input constraints (resolution, color mode, size limit).
- [ ] Implement 2-of-2 share generation algorithm.
- [ ] Add alignment marker renderer.
- [ ] Add fixture set for known hidden images.

### Decipher

- [ ] Build share upload/camera intake.
- [ ] Implement marker detection and perspective correction.
- [ ] Implement blend pipeline and threshold enhancement.
- [ ] Add confidence scoring and user hints.
- [ ] Add decode result verification (checksum/signature).

### Author/Player Integration

- [ ] Add DM authoring entry point.
- [ ] Add criteria-based push support.
- [ ] Add player challenge screen and reveal screen.
- [ ] Add fallback force-reveal action for DM.

## Pulse QR

- [ ] Define frame timing and QR capacity profile.
- [ ] Implement alternating-frame generator.
- [ ] Implement synchronized scanning and frame reconstruction.
- [ ] Create `static/pulse_qr_trial.html` for generator + decipher loop.

## Temporal Split Image

- [ ] Define frame split modes (xor/additive) and frame counts.
- [ ] Implement multi-frame generator.
- [ ] Implement frame recomposition decoder.
- [ ] Create `static/temporal_split_trial.html` for generator + decipher loop.

## Dual-key Reveal

- [ ] Define key profile model (class/faction/tag/custom).
- [ ] Implement key-conditioned encode/decode outputs.
- [ ] Bind key profile to player metadata pipeline.
- [ ] Create `static/dual_key_reveal_trial.html` for keyed decode loop.

## Moire Pair

- [ ] Implement base/overlay pair generator with alignment markers.
- [ ] Implement overlay alignment and blend decoder.
- [ ] Create `static/moire_pair_trial.html` for generator + decipher loop.

## Parallax Pair

- [ ] Implement near-identical pair generator with hidden disparity.
- [ ] Implement disparity-based payload reconstruction.
- [ ] Create `static/parallax_pair_trial.html` for generator + decipher loop.

## Angle-dependent Decode

- [ ] Define pose/tilt constraints and marker strategy.
- [ ] Implement perspective correction decode pipeline.
- [ ] Create `static/angle_dependent_trial.html` for decode loop.

## Autostereogram

- [ ] Define machine-decodable stereogram format.
- [ ] Implement generator with controlled disparity map.
- [ ] Implement decoder for app/camera intake.
- [ ] Create `static/autostereogram_trial.html` for generator + decipher loop.

## Steganography

- [ ] Evaluate color-channel vs frequency embedding.
- [ ] Implement encoder with error correction.
- [ ] Implement decoder and reliability tests.
- [ ] Create `static/stereogram_steganography_trial.html` for generator + decipher loop.

## Frequency-domain Hide

- [ ] Define DCT/FFT embedding strategy and coefficient bands.
- [ ] Implement frequency-domain encoder.
- [ ] Implement frequency-domain decoder and confidence scoring.
- [ ] Create `static/frequency_domain_trial.html` for generator + decipher loop.

## Microtexture Glyph Field

- [ ] Define orientation bit mapping strategy.
- [ ] Implement texture-field encoder.
- [ ] Implement orientation-field decoder.
- [ ] Create `static/microtexture_glyph_trial.html` for generator + decipher loop.

## Audio-assisted Unlock

- [ ] Define audio key format and sync strategy.
- [ ] Implement key-gated visual decode path.
- [ ] Add failure messaging and fallback when sync fails.
- [ ] Create `static/audio_assisted_trial.html` for generator + decipher loop.

## Audio FFT Filter (Mask + Recover)

- [ ] Define in-band speech profile and out-of-band mask profile.
- [ ] Implement cipher mixer for rustle/crowd masking with band-targeted payload.
- [ ] Implement decipher FFT passband and confidence scoring.
- [ ] Add fallback reveal when filtered decode confidence is low.
- [ ] Create `static/audio_fft_filter_trial.html` for generator + decipher loop.
