# Accessory Tools Workspace

This folder tracks concept-to-implementation work for hidden-information tools used in the campaign.

## Goals

- Keep each tool isolated so we can build one at a time.
- Maintain a single shared plan and decision log.
- Track TODOs and known bugs/risks early.

## Working Rules

- Build tools in small vertical slices (generator -> decoder -> author UI -> player UX).
- Do not start a new tool implementation until the current tool has a usable demo and fallback path.
- Every tool must support:
  - DM targeting criteria
  - Player fallback reveal path
  - basic telemetry (attempts, success/fail, decode time)

## Folder Map

- `plan.md` - phased roadmap and implementation order
- `outline.md` - architecture and shared components
- `todo.md` - active implementation checklist
- `bugs.md` - defects, risks, and unknowns
- `autostereogram_cipher/` - generate stereogram payloads
- `autostereogram_decoder/` - camera/app decode for stereograms
- `stereogram_steganography_cipher/` - encode hidden data in image structure
- `stereogram_steganography_decoder/` - decode stego payloads
- `pulse_qr_creator/` - alternating-frame hidden QR creator
- `frequency_synced_scanner/` - scanner tuned for pulsing/frequency reveals
- `stacked_transparency_cipher/` - share generation for stack/overlay reveal
- `stacked_transparency_decipher/` - stacking/auto-align/decode workflow
- `temporal_split_cipher/` - multi-frame split image generator
- `temporal_split_decipher/` - multi-frame recomposition and reveal
- `dual_key_reveal/` - same artifact, role/key-dependent reveal output
- `moire_pair_cipher/` - base + overlay mask pair generator
- `moire_pair_decipher/` - alignment/overlay reveal workflow
- `parallax_pair_cipher/` - near-identical pair with hidden disparity payload
- `parallax_pair_decipher/` - disparity reconstruction from pair
- `angle_dependent_decipher/` - camera pose-corrected reveal
- `frequency_domain_cipher/` - DCT/FFT band embedding generator
- `frequency_domain_decipher/` - frequency-space extraction/decoding
- `microtexture_glyph_cipher/` - orientation-field texture encoding
- `microtexture_glyph_decipher/` - orientation map extraction/rebuild
- `audio_assisted_unlock/` - decode gated by synced audio key
- `audio_fft_filter_cipher/` - hide speech in masked audio with band-targeted encoding
- `audio_fft_filter_decipher/` - recover masked speech with FFT band filtering
