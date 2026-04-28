# Dreaming Gate - Act 1 Authoring Blueprint

Purpose: character-agnostic scene design for Act 1 that can be entered into the current authoring UI.

## Design Principles

- Keep one anchor truth per core scene, then layer clue lanes.
- Use typed passive checks for clarity and explainability.
- Avoid party-specific assumptions; any party composition should still progress.
- Use tier text as confidence/depth, not just verbosity.

## Act 1 Arc (High Level)

1. Arrival establishes uncanny familiarity.
2. Entry scene confirms structural mismatch.
3. Investigation scene introduces faction/location drift.
4. Pressure scene introduces nightmare behavior and urgency.
5. Pivot scene points toward deeper investigation (Wizard / Harper thread).

---

## Scene 1 - `act1_city_entry_projection`

**Goal:** Players suspect this is a projection of Baldur's Gate, not the real city.

### Element A (VITAL) - `entry_familiar_but_wrong`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `passive_perception >= 12` -> Tier 1
  - `insight >= 3` -> Tier 2
  - `passive_perception >= 16` -> Tier 3
- Tier intent:
  - T1: city feels familiar but off
  - T2: multiple details are inconsistent
  - T3: "this feels curated/projection-like"

### Element B (OPTIONAL) - `entry_map_discrepancy`
- Trigger type: PASSIVE
- Your desired rule (modeled with current system):
  - `history >= 3` -> Tier 2
  - `intelligence >= 15` -> Tier 3
- Notes:
  - Current typed passive uses highest passed tier (no strict AND grouping yet).
  - Practical effect: high-history or high-int sees clues; both feel more certain via T3 text.
- Handouts:
  - Tier image URL: canonical BG map
  - Tier image URL: current projected city map

### Element C (OPTIONAL) - `entry_visual_glitch_cues`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `passive_investigation >= 13` -> Tier 2
  - `arcana >= 4` -> Tier 3
- Visual cues list:
  - roads that should intersect but do not
  - duplicated landmarks/signs
  - subtle parallax shimmer on major skyline features

---

## Scene 2 - `act1_inner_district_orientation`

**Goal:** Encourage player intent to seek known institutions (Harpers, Emerald Enclave, Order).

### Element A (VITAL) - `district_layout_conflict`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `history >= 2` -> Tier 1
  - `history >= 4` -> Tier 2
  - `intelligence >= 15` -> Tier 3
- Tier idea:
  - T1: district labels are odd
  - T2: known districts are shifted
  - T3: institutional locations are not where they should be

### Element B (OPTIONAL) - `faction_signage_drift`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `religion >= 3` -> Tier 2
  - `history >= 3` -> Tier 2
  - `insight >= 4` -> Tier 3
- Cue examples:
  - temple patron signs mismatch expected faith
  - heraldry combinations that should not co-exist

### Element C (REACTIVE) - `ask_for_harpers_or_enclave`
- Trigger type: REACTIVE
- Trigger actions:
  - "ask for harpers"
  - "ask for emerald enclave"
  - "ask for order of the gauntlet"
- Tier idea:
  - T1: directions are confident but vague
  - T2: locals repeat near-identical phrases
  - T3: direction loops back subtly to same district

---

## Scene 3 - `act1_street_pressure_first_contact`

**Goal:** Introduce danger pattern and imply intent behind threats.

### Element A (VITAL) - `nightmare_dragons_pattern`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `passive_perception >= 13` -> Tier 1
  - `insight >= 3` -> Tier 2
  - `arcana >= 5` -> Tier 3
- Tier idea:
  - T1: dragons are present and aggressive
  - T2: attack vectors seem herding, not random
  - T3: behavior implies containment around a specific district

### Element B (ACTIVE) - `emotion_not_creature_signature`
- Trigger type: ACTIVE
- Typed active conditions:
  - `roll_field=arcana`, `dc=16`, `tier=2`
  - `roll_field=arcana`, `dc=18`, `tier=3`
- Tier idea:
  - T2: energy does not behave like normal creatures
  - T3: manifestation aligns with emotional residue (guilt/fear)

---

## Scene 4 - `act1_wizard_vector`

**Goal:** Seed null-location thread and create investigative pivot.

### Element A (VITAL) - `wizard_wrong_right`
- Trigger type: REACTIVE
- Trigger actions:
  - "review notes"
  - "ask about anomalies"
  - "inspect study"
- Tier idea:
  - T1: wizard has conflicting theories
  - T2: notes include a null-location anomaly
  - T3: null location is repeatedly ignored in his process

### Element B (OPTIONAL) - `null_location_signature`
- Trigger type: PASSIVE
- Suggested passive conditions:
  - `passive_investigation >= 13` -> Tier 1
  - `arcana >= 4` -> Tier 2
  - `arcana >= 6` -> Tier 3
- Tier idea:
  - T1: data gap exists
  - T2: gap is stable/reproducible
  - T3: gap behaves like deliberate omission rather than noise

---

## Cross-Scene Cue Library (reuse as needed)

- architecture from conflicting eras adjacent in impossible ways
- recurring NPC phrase fragments
- repeated route convergence despite different paths
- faction symbols in wrong district context
- skyline shimmer around major landmarks

---

## Current Engine Constraints (Important)

- Typed passive conditions currently resolve by highest passed tier; no explicit `ALL/ANY` grouping yet.
- Use tier ladder design to emulate compound certainty.
- Legacy `domain_tags + thresholds` can remain as fallback while testing.

---

## Suggested Next Authoring Pass

1. Enter Scene 1 + Scene 2 first.
2. Playtest feel of tier outputs with random party preview.
3. Adjust thresholds/condition values before adding Scene 3/4.
4. Keep notes on where UI feels unclear; use that to drive next UX revision.
