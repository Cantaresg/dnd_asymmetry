"""
Campaign data layer for the Asymmetric RPG Engine.
Handles the Campaign model, preset characters, skill domain mappings,
and all disk I/O (load / save / list / delete).

Imports from engine/schemas/ only. Never imports from engine/main.py.
Campaigns persist at: campaigns/<slug>/campaign.json
Assets folder:        campaigns/<slug>/assets/
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

from engine.schemas.character import (
    CharacterTraits,
    Dnd5eCharacterData,
    Pathfinder2eCharacterData,
    RulesetId,
)
from engine.schemas.scene import Scene


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CAMPAIGNS_DIR = "campaigns"


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------


class PresetCharacter(BaseModel):
    """
    A ready-made character the DM authors so players can select on join.
    Full stats are stored here; only name + icon are sent to the join page.

    ``ruleset`` + optional ``dnd5e`` / ``pathfinder2e`` hold structured TTRPG identity;
    ``traits`` remains the normalized numbers the engine uses for perception.
    """
    preset_id: str                          # filesystem-safe slug, e.g. "mira_ashveil"
    character_name: str
    icon: str = "⚔️"
    color: str = "#8b7355"
    system: str = "5e"                      # display / loose label (e.g. "5e", "pathfinder2e")
    ruleset: RulesetId = "generic"
    dnd5e: Optional[Dnd5eCharacterData] = None
    pathfinder2e: Optional[Pathfinder2eCharacterData] = None
    traits: CharacterTraits = Field(default_factory=CharacterTraits)
    lore_notes: str = ""                    # DM-only; never transmitted to players

    @classmethod
    def random_dnd5e(
        cls,
        preset_id: Optional[str] = None,
        *,
        class_key: Optional[str] = None,
        strict_primary: bool = True,
        primary_minimum: int = 15,
    ) -> PresetCharacter:
        """Random test preset; see ``engine.character_random.random_dnd5e_preset``."""
        from engine.character_random import random_dnd5e_preset

        return random_dnd5e_preset(
            preset_id,
            class_key=class_key,
            strict_primary=strict_primary,
            primary_minimum=primary_minimum,
        )


class SkillDomainMap(BaseModel):
    """
    Per-campaign mapping of skill names to the domain tags they count toward
    during perception scoring. Different campaigns may use different taxonomies.

    Example:
        {"arcana": ["arcana", "magic", "necrotic", "undead", "fey", "planar"],
         "stonecutting": ["stonecutting", "architecture", "structural", "dwarf"]}
    """
    mappings: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "arcana":         ["arcana", "magic", "necrotic", "undead", "fey", "planar"],
            "investigation":  ["investigation", "structural", "hidden", "mechanical"],
            "perception":     ["perception", "ambush", "concealment", "weather"],
            "insight":        ["insight", "deception", "emotion", "motive"],
            "nature":         ["nature", "plants", "animals", "weather", "fey"],
            "history":        ["history", "architecture", "battles", "nobility"],
            "medicine":       ["medicine", "poison", "disease", "undead"],
            "religion":       ["religion", "undead", "celestial", "fiend", "necrotic"],
            "stealth":        ["stealth", "ambush", "concealment"],
            "animal_handling":["animal_handling", "animals", "beast"],
            "athletics":      ["athletics", "structural", "climbing"],
            "survival":       ["survival", "plants", "animals", "weather", "tracking"],
            "stonecutting":   ["stonecutting", "architecture", "structural", "dwarf"],
            "thieves_tools":  ["thieves_tools", "mechanical", "hidden", "locks"],
        }
    )


class Campaign(BaseModel):
    """
    Full campaign representation. Serialised to campaigns/<slug>/campaign.json.
    Round-trip must be lossless: load → save → load produces identical data.
    """
    slug: str                               # filesystem-safe, e.g. "dreaming_gate"
    name: str                               # display name, e.g. "Dreaming Gate"
    description: str = ""
    acts: list[str] = Field(default_factory=list)   # e.g. ["act1", "act2"]
    scenes: list[Scene] = Field(default_factory=list)
    preset_characters: list[PresetCharacter] = Field(default_factory=list)
    domain_map: SkillDomainMap = Field(default_factory=SkillDomainMap)
    created_at: str = ""                    # ISO 8601, set on first save
    updated_at: str = ""                    # ISO 8601, updated on every save


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class ValidationWarning(BaseModel):
    severity: Literal["error", "warning"]
    location: str       # e.g. "scene:act1_entry / element:dream_dead"
    message: str


def validate_campaign(campaign: Campaign) -> list[ValidationWarning]:
    """
    Returns a list of ValidationWarning objects.
    severity='error'   → save must be blocked in the UI.
    severity='warning' → shown inline but save is allowed.
    """
    warnings: list[ValidationWarning] = []

    # Track element_ids per scene for uniqueness check
    for scene in campaign.scenes:

        # Error: scene has no elements
        if not scene.elements:
            warnings.append(ValidationWarning(
                severity="error",
                location=f"scene:{scene.scene_id}",
                message=f"Scene '{scene.scene_id}' is empty. Add at least one element.",
            ))

        seen_elem_ids: set[str] = set()
        passive_count = 0

        for elem in scene.elements:

            # Error: duplicate element_id within scene
            if elem.element_id in seen_elem_ids:
                warnings.append(ValidationWarning(
                    severity="error",
                    location=f"scene:{scene.scene_id} / element:{elem.element_id}",
                    message=f"Duplicate element_id '{elem.element_id}' in scene '{scene.scene_id}'.",
                ))
            seen_elem_ids.add(elem.element_id)

            loc = f"scene:{scene.scene_id} / element:{elem.element_id}"

            # Error: VITAL element — must have >= 2 unlock paths
            if elem.element_type == "VITAL":
                if len(elem.unlock_paths) < 2:
                    warnings.append(ValidationWarning(
                        severity="error",
                        location=loc,
                        message=(
                            f"VITAL element '{elem.element_id}' has "
                            f"{len(elem.unlock_paths)} unlock path(s). At least 2 required."
                        ),
                    ))
                # Error: unlock path with no mechanism
                for path in elem.unlock_paths:
                    has_mechanism = (
                        path.required_domains
                        or path.roll_ability
                        or path.required_proficiency
                        or path.collaborative_prereq_elements
                    )
                    if not has_mechanism:
                        warnings.append(ValidationWarning(
                            severity="error",
                            location=loc,
                            message=(
                                f"Unlock path '{path.path_id}' in element '{elem.element_id}' "
                                f"has no stat, roll, or proficiency defined."
                            ),
                        ))

            # Error: TRAP element must have a false_tier defined
            if elem.element_type == "TRAP" and elem.false_tier is None:
                warnings.append(ValidationWarning(
                    severity="error",
                    location=loc,
                    message=(
                        f"TRAP element '{elem.element_id}' has no false tier. "
                        f"Add one or change the element type."
                    ),
                ))

            # Warning: blank tier reveals (no text and no image URL)
            tier_images = list(getattr(elem, "tier_image_urls", []) or [])
            for i, text in enumerate(elem.tier_texts):
                image_url = tier_images[i] if i < len(tier_images) else ""
                if not text.strip() and not str(image_url).strip():
                    warnings.append(ValidationWarning(
                        severity="warning",
                        location=loc,
                        message=(
                            f"Element '{elem.element_id}' has blank Tier {i + 1} reveal. "
                            f"Players will receive an empty card."
                        ),
                    ))

            # Typed passive/active condition validation (M2 experimental)
            if elem.passive_conditions:
                for ci, cond in enumerate(elem.passive_conditions, start=1):
                    c_loc = f"{loc} / passive_condition:{ci}"
                    if not str(cond.field).strip():
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message="Passive condition has empty field.",
                        ))
                    if cond.kind in {"numeric", "passive_skill"} and cond.op in {"is", "is_not"}:
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message=f"Passive condition kind '{cond.kind}' should use numeric operators, not '{cond.op}'.",
                        ))
                    if cond.kind == "boolean" and cond.op not in {"is", "is_not"}:
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message="Boolean passive condition should use 'is' or 'is_not'.",
                        ))
                    if cond.tier is not None and cond.tier not in {1, 2, 3}:
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message="Passive condition tier should be 1, 2, or 3 when provided.",
                        ))
            if elem.active_conditions:
                for ci, cond in enumerate(elem.active_conditions, start=1):
                    c_loc = f"{loc} / active_condition:{ci}"
                    if not str(cond.roll_field).strip():
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message="Active condition has empty roll_field.",
                        ))
                    if cond.tier is not None and cond.tier not in {1, 2, 3}:
                        warnings.append(ValidationWarning(
                            severity="warning",
                            location=c_loc,
                            message="Active condition tier should be 1, 2, or 3 when provided.",
                        ))
            if elem.trigger_type == "PASSIVE" and elem.passive_conditions and (elem.domain_tags or elem.threshold_scores):
                warnings.append(ValidationWarning(
                    severity="warning",
                    location=loc,
                    message=(
                        "PASSIVE element has both typed passive_conditions and legacy domain/threshold fields. "
                        "Typed conditions take precedence in M2 previews."
                    ),
                ))
            if elem.trigger_type == "ACTIVE" and elem.active_conditions and elem.trigger_conditions:
                warnings.append(ValidationWarning(
                    severity="warning",
                    location=loc,
                    message=(
                        "ACTIVE element has both typed active_conditions and legacy trigger_conditions. "
                        "Typed conditions are preferred; keep legacy values only as fallback."
                    ),
                ))

            # Count passive elements for beat-count check
            if elem.trigger_type == "PASSIVE":
                passive_count += 1

        # Warning: more passive elements than beats
        if passive_count > scene.total_beats:
            warnings.append(ValidationWarning(
                severity="warning",
                location=f"scene:{scene.scene_id}",
                message=(
                    f"Scene '{scene.scene_id}' has {passive_count} PASSIVE element(s) "
                    f"but only {scene.total_beats} beat(s). Some elements will never fire."
                ),
            ))

        # Warning: VITAL elements present but no IMMEDIATE/PASSIVE elements alongside
        vital_ids = {e.element_id for e in scene.elements if e.element_type == "VITAL"}
        visible_triggers = {e.trigger_type for e in scene.elements}
        if vital_ids and not (visible_triggers & {"IMMEDIATE", "PASSIVE"}):
            warnings.append(ValidationWarning(
                severity="warning",
                location=f"scene:{scene.scene_id}",
                message=(
                    f"Scene '{scene.scene_id}' has VITAL elements but no IMMEDIATE or "
                    f"PASSIVE elements — nothing is guaranteed visible on load."
                ),
            ))

    # Warning: no preset characters defined
    if not campaign.preset_characters:
        warnings.append(ValidationWarning(
            severity="warning",
            location="campaign",
            message="No preset characters defined. Players must enter stats manually.",
        ))

    # Warning: preset character with no modifiers
    for pc in campaign.preset_characters:
        if not pc.traits.skills and not pc.traits.proficiencies:
            warnings.append(ValidationWarning(
                severity="warning",
                location=f"preset:{pc.preset_id}",
                message=(
                    f"Preset '{pc.preset_id}' has no skill modifiers or proficiencies set. "
                    f"They will perceive everything at minimum tier."
                ),
            ))

    return warnings


# ---------------------------------------------------------------------------
# Slug helpers
# ---------------------------------------------------------------------------


_SLUG_RE = re.compile(r"^[a-z0-9_]+$")


def slugify(name: str) -> str:
    """Convert a display name to a filesystem-safe slug."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def is_valid_slug(slug: str) -> bool:
    return bool(_SLUG_RE.match(slug))


# ---------------------------------------------------------------------------
# Disk I/O
# ---------------------------------------------------------------------------


def _campaign_path(slug: str) -> str:
    return os.path.join(CAMPAIGNS_DIR, slug, "campaign.json")


def _assets_dir(slug: str) -> str:
    return os.path.join(CAMPAIGNS_DIR, slug, "assets")


def list_campaigns() -> list[dict]:
    """
    Returns a summary list of all campaigns found on disk.
    Format: [{"slug", "name", "scene_count", "updated_at"}]
    """
    results = []
    if not os.path.isdir(CAMPAIGNS_DIR):
        return results

    for slug in os.listdir(CAMPAIGNS_DIR):
        path = _campaign_path(slug)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            results.append({
                "slug": slug,
                "name": raw.get("name", slug),
                "scene_count": len(raw.get("scenes", [])),
                "updated_at": raw.get("updated_at", ""),
            })
        except (json.JSONDecodeError, OSError):
            # Corrupt file — skip silently in list, raise loudly in load
            pass

    return sorted(results, key=lambda r: r["updated_at"], reverse=True)


def load_campaign(slug: str) -> Campaign:
    """
    Load and parse a campaign from disk.
    Raises FileNotFoundError if the slug folder or JSON does not exist.
    Raises ValueError with a clear message if the JSON is malformed.
    """
    path = _campaign_path(slug)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Campaign '{slug}' not found at {path}")

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Campaign '{slug}' has malformed JSON at {path}: {exc}"
        ) from exc

    return Campaign.model_validate(data)


def save_campaign(campaign: Campaign) -> None:
    """
    Persist a campaign to disk. Creates the campaign folder and assets/
    subfolder if they do not exist. Updates the updated_at timestamp.
    Raises ValueError if the slug is not filesystem-safe.
    """
    if not is_valid_slug(campaign.slug):
        raise ValueError(
            f"Campaign slug '{campaign.slug}' is not filesystem-safe. "
            f"Use lowercase letters, digits, and underscores only."
        )

    now = _utc_now()
    if not campaign.created_at:
        campaign.created_at = now
    campaign.updated_at = now

    campaign_dir = os.path.join(CAMPAIGNS_DIR, campaign.slug)
    assets_dir = _assets_dir(campaign.slug)
    os.makedirs(campaign_dir, exist_ok=True)
    os.makedirs(assets_dir, exist_ok=True)

    path = _campaign_path(campaign.slug)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(campaign.model_dump(), f, indent=2, ensure_ascii=False)


def delete_campaign(slug: str) -> None:
    """
    Delete a campaign folder and all its contents from disk.
    Raises FileNotFoundError if the campaign does not exist.
    """
    campaign_dir = os.path.join(CAMPAIGNS_DIR, slug)
    if not os.path.isdir(campaign_dir):
        raise FileNotFoundError(f"Campaign '{slug}' not found.")
    shutil.rmtree(campaign_dir)


def save_asset(slug: str, filename: str, data: bytes) -> str:
    """
    Save an uploaded asset (image, map) to campaigns/<slug>/assets/.
    Returns the relative path string stored in campaign JSON.
    Raises FileNotFoundError if the campaign folder does not exist.
    """
    campaign_dir = os.path.join(CAMPAIGNS_DIR, slug)
    if not os.path.isdir(campaign_dir):
        raise FileNotFoundError(f"Campaign '{slug}' not found.")

    assets_dir = _assets_dir(slug)
    os.makedirs(assets_dir, exist_ok=True)

    safe_filename = re.sub(r"[^a-zA-Z0-9._\-]", "_", filename)
    dest = os.path.join(assets_dir, safe_filename)
    with open(dest, "wb") as f:
        f.write(data)

    return f"campaigns/{slug}/assets/{safe_filename}"


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
