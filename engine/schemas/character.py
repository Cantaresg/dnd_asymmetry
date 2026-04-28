"""
Character schema for the Asymmetric RPG Engine.

Architecture
------------
- **CharacterTraits** — normalized runtime payload for perception and scoring:
  skills / attributes / proficiencies / languages / senses as flexible dicts and lists.
  Any TTRPG should be able to map into this shape.

- **Ruleset-specific blocks** (e.g. **Dnd5eCharacterData**) — structured identity and
  display metadata (race, class levels, racial trait names). Add new models for other
  games (Pathfinder 2e, etc.) and optional fields on CharacterSheet / PresetCharacter.

- **ruleset** — which block is authoritative for authoring/UI; ``generic`` means
  only traits dicts (legacy / minimal).

Existing campaigns without these fields load with ``ruleset="generic"`` and null blocks.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Ruleset identifiers (extend as you add game-specific models)
# ---------------------------------------------------------------------------

RulesetId = Literal["generic", "dnd5e", "pathfinder2e"]


# ---------------------------------------------------------------------------
# D&D 5e — structured sheet data (authoring / import / UI)
# Perception still uses CharacterTraits.skills etc.
# ---------------------------------------------------------------------------


class Dnd5eClassEntry(BaseModel):
    """One class (or multiclass segment) on a 5e character."""

    name: str = ""
    subclass: str = ""
    level: int = 1


class Dnd5eCharacterData(BaseModel):
    """
    D&D 5e-specific fields: ancestry, levels, flavor.
    Does not replace CharacterTraits — map bonuses into traits for the engine.
    """

    race: str = ""
    subrace: str = ""
    background: str = ""
    alignment: str = ""
    classes: list[Dnd5eClassEntry] = Field(default_factory=list)
    racial_traits: list[str] = Field(
        default_factory=list,
        description="Short labels or descriptions for racial traits (for UI / export).",
    )


# ---------------------------------------------------------------------------
# Pathfinder 2e — stub (fill in ancestry, class feats, etc. later)
# ---------------------------------------------------------------------------


class Pathfinder2eCharacterData(BaseModel):
    """Placeholder for Pathfinder 2e structured data."""

    ancestry: str = ""
    heritage: str = ""
    background: str = ""
    classes: list[dict[str, Any]] = Field(
        default_factory=list,
        description="e.g. [{'name': 'Wizard', 'level': 3}] until typed properly.",
    )
    notes: str = ""


# ---------------------------------------------------------------------------
# Senses & shared traits (runtime)
# ---------------------------------------------------------------------------


class SenseProfile(BaseModel):
    """Supernatural and enhanced senses a character possesses."""

    darkvision: int = 0  # range in feet; 0 = no darkvision
    blindsight: int = 0
    tremorsense: int = 0
    truesight: int = 0


class CharacterTraits(BaseModel):
    """
    Stat-bearing traits used by the perception engine.
    System-agnostic: skills and attributes are free-form dicts keyed by stable names.
    """

    skills: dict[str, int] = Field(default_factory=dict)
    senses: SenseProfile = Field(default_factory=SenseProfile)
    languages: list[str] = Field(default_factory=list)
    proficiencies: list[str] = Field(default_factory=list)
    attributes: dict[str, int] = Field(default_factory=dict)
    custom: dict = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Reference lists — D&D 5e (for validators, importers, UI; not enforced on traits dicts)
# ---------------------------------------------------------------------------

DND5E_ABILITY_KEYS: tuple[str, ...] = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)

DND5E_SKILL_KEYS: tuple[str, ...] = (
    "acrobatics",
    "animal_handling",
    "arcana",
    "athletics",
    "deception",
    "history",
    "insight",
    "intimidation",
    "investigation",
    "medicine",
    "nature",
    "perception",
    "performance",
    "persuasion",
    "religion",
    "sleight_of_hand",
    "stealth",
    "survival",
)


class CharacterSheet(BaseModel):
    """
    Full character for sessions: join flow and runtime.
    ``system`` is a loose label (e.g. \"5e\"); ``ruleset`` selects structured blocks.
    """

    character_id: str
    player_name: str
    character_name: str
    system: str = "5e"
    color: str = "#8b7355"
    icon: str = "⚔️"

    ruleset: RulesetId = "generic"
    dnd5e: Optional[Dnd5eCharacterData] = None
    pathfinder2e: Optional[Pathfinder2eCharacterData] = None

    traits: CharacterTraits = Field(default_factory=CharacterTraits)

    def intelligence(self) -> int:
        return self.traits.attributes.get("intelligence", 10)

    @classmethod
    def random_dnd5e(
        cls,
        *,
        player_name: str = "Player",
        character_name: Optional[str] = None,
        class_key: Optional[str] = None,
        strict_primary: bool = True,
        primary_minimum: int = 15,
    ) -> CharacterSheet:
        """
        Build a random D&D 5e-style character for testing (see ``engine.character_random``).

        **Monoclass only** (level 1); multiclass is not generated.

        When ``strict_primary`` is True, the class's main ability is at least
        ``primary_minimum`` (default 15 = strictly greater than 14).
        """
        from engine.character_random import random_dnd5e_character_sheet

        return random_dnd5e_character_sheet(
            player_name=player_name,
            character_name=character_name,
            class_key=class_key,
            strict_primary=strict_primary,
            primary_minimum=primary_minimum,
        )
