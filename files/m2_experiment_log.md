# M2 Experiment Log (Authoring UX)

Purpose: persistent working memory for iterative M2 design experiments.

## Current Focus
- Unlock/gating UX for scene elements.
- Distinguish passive criteria vs active roll checks.
- Keep authoring robust under heavy iteration before schema lock-in.

## Decisions So Far
- Added explicit `Generate random party` action in author rail.
- Fixed unlock path reset bug caused by inline handlers writing via non-global `el`.
- Clarified unlock path labels:
  - `Check skill (for active roll)`
  - `Passive requirement`
- Added temporary UX experiment campaigns and hub links:
  - `unlock_exp_v1_cards`
  - `unlock_exp_v2_type_first`
  - `unlock_exp_v3_matrix`

## New Capability
- Tier reveals can now include optional image URLs alongside text.
- Schema field: `SceneElement.tier_image_urls` (index-aligned with `tier_texts`).
- Validation warning treats a tier as filled if either text or image is present.

## Open Questions
- Best long-term unlock model:
  - single element with multiple clue variants
  - separate linked elements per clue family
  - hybrid anchor + clue elements
- Ruleset abstraction depth for non-5e systems.

## Next Candidate Experiments
- Behaviorally distinct UX versions (not just visual variants):
  1. Single Fact + Tiers
  2. Fact Pack (multi-clue inside one element)
  3. Linked Element Graph
