# Architecture Outline

## Shared Components

### Payload Contract

- `id`: unique message id
- `tool_type`: enum for accessory tool
- `version`: schema version
- `content_kind`: `text | image | qr | mixed`
- `payload`: encoded data
- `integrity`: checksum/signature
- `targeting`: criteria expression
- `expires_at`: optional expiry

### Authoring Flow (DM)

1. Choose tool type.
2. Input hidden content.
3. Choose targeting criteria.
4. Generate artifacts.
5. Push to selected player clients.

### Decipher Flow (Player)

1. Receive challenge.
2. Open matching decipher tool.
3. Capture/import required artifact(s).
4. Decode and verify payload.
5. Display reveal + log event.

### Logging & Metrics

- `decode_attempt_started`
- `decode_attempt_failed`
- `decode_attempt_succeeded`
- `decode_fallback_used`
- `decode_duration_ms`
- `device_profile`

### Trial Requirement

- Every tool implementation must include one standalone trial page in `static/`.
- Naming convention: `static/<tool_name>_trial.html`.
- Trial page should support both generation and decipher test loop for that tool.

## Additional Variants (Planned)

### Temporal Split Image

- Author hidden payload split across N frames (N = 2..4).
- Single frame should look harmless.
- Decoder recombines captured frames to recover symbol/image.

### Dual-key Reveal

- One artifact can decode into different outputs based on key profile.
- Key profile can be bound to player metadata (class/faction/tag).

### Moire Pair

- Two-layer card system (base + overlay key).
- Alignment markers + opacity/blend controls in decoder.

### Parallax Pair

- Encode signal in disparity between two near-identical images.
- Decoder estimates disparity map and reconstructs hidden layer.

### Angle-dependent Decode

- Payload intentionally warped.
- Decoder performs pose correction from camera feed before extraction.

### Frequency-domain Hide

- Embed payload in selected DCT/FFT coefficient bands.
- Decoder runs inverse extraction and confidence checks.

### Microtexture Glyph Field

- Encode bits in local texture orientation.
- Decoder estimates orientation field and reconstructs glyph.

### Audio-assisted Unlock

- Visual payload decode requires matching audio/signal key.
- Decoder verifies key and chooses correct extraction pipeline.

## Stacked Transparency Mechanism (Priority)

### Cipher Variant v1

- Mode: 2-of-2 visual shares.
- Input: hidden monochrome target image.
- Output: `share_a.png`, `share_b.png`.
- Each share includes alignment markers in corners.
- Single share should not reveal useful content.

### Decipher Variant v1

- Accept uploaded or camera-captured shares.
- Auto-detect markers and perform geometric alignment.
- Blend mode defaults to multiply/darken.
- Run threshold enhancement to increase contrast.
- Output reconstructed hidden image.

### Future Extensions

- 2-of-3 threshold share schemes.
- Role-bound shares (class/faction-specific).
- Physical print transparency mode.
- Decoy layers and keyed alternate outputs.
