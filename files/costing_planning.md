# AI Assist Costing Planning (Foundry / Campaign Authoring)

Purpose: keep a practical reference for pricing and architecture decisions before AI Assist is productized.

## Context

- Manual authoring will remain available (free path).
- AI Assist is optional and likely used intermittently (for many creators, about one campaign/week or less).
- Current concern: raw model costs may be too high for an unlimited free AI feature.

## Token Usage Ranges (Per Campaign Build)

These are planning ranges, not exact benchmarks.

- Light usage: `0.5M - 1.5M` tokens/campaign
- Typical usage: `1.5M - 4M` tokens/campaign
- Heavy usage: `4M - 10M+` tokens/campaign

## Rough Cost Ranges (Per Campaign Build)

Depends on model/provider pricing at the time of launch.

- Light: `$2 - $10`
- Typical: `$10 - $40`
- Heavy: `$40 - $120+`

## Monthly Cost Intuition (1 Campaign/Week)

Approx. 4 campaigns/month:

- Light creator: `$8 - $40 / month`
- Typical creator: `$40 - $160 / month`
- Heavy creator: can exceed `$200 / month`

Implication: unlimited free AI generation is risky.

## Recommended Product Model

1. **Manual mode (free)**  
   - Full campaign authoring without AI.

2. **AI Assist (metered / premium)**  
   Choose one:
   - Credits included in paid tier + overage credits
   - Hard monthly cap by tier
   - Bring-your-own-key (BYOK) option for power users

3. **Hybrid AI/manual workflow (cost saver)**  
   - AI only for high-leverage steps:
     - scene decomposition draft
     - cue/tier rewrite suggestions
     - consistency checks
   - user edits manually in between

## Cost-Control Techniques (Engineering)

- Send only scoped context (current act/scene), not whole campaign each call.
- Keep a compact campaign summary memory (instead of full transcript replay).
- Enforce strict JSON output and output length caps.
- Use two-model strategy:
  - cheaper model for extraction/classification
  - stronger model for final synthesis
- Cache stable transforms (doc parsing, outline extraction).
- Add request budgets and graceful fallback when token cap is reached.

## Suggested Next Step (After Act 1 Coding)

Create a small instrumentation checklist:

- tokens_in / tokens_out per AI action
- average retries
- cost per completed campaign section
- conversion: AI draft accepted vs heavily rewritten

This enables pricing based on real usage, not assumptions.
