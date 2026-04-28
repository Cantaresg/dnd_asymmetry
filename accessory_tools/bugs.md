# Bugs, Risks, and Unknowns

## Open Risks

- **Accessibility risk:** stereogram and subtle stego may be unusable for some players.
- **Device variance risk:** camera quality, refresh rates, and lighting may break decode reliability.
- **Staleness risk:** repeating one mechanic can become predictable.
- **Security expectation risk:** these are puzzle-obfuscation tools, not strong cryptography.

## Stacked Transparency Specific

- **Alignment drift:** small capture skew can blur final reveal.
  - Mitigation: strong corner markers + robust homography solve.
- **Share leakage:** poorly generated shares may hint hidden shape.
  - Mitigation: strict visual cryptography pattern validation.
- **Contrast failure:** reveal may be too faint on low-end devices.
  - Mitigation: adaptive threshold and post-process controls.

## Pulse QR Specific

- **Frame desync:** scanner may miss alternation phase.
  - Mitigation: pilot pattern and automatic phase lock.
- **Flicker discomfort:** some players sensitive to pulsing.
  - Mitigation: lower contrast mode + non-pulsing fallback.

## Tracking Template

Use this format for new items:

- `[STATUS] [TOOL] title`
  - Repro:
  - Expected:
  - Actual:
  - Severity:
  - Owner:
