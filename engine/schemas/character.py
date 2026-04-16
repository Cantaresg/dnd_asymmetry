"""
Character schema for the Asymmetric RPG Engine.
System-agnostic: stats are key-value pairs, not hardcoded fields.
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class SenseProfile(BaseModel):
    """Supernatural and enhanced senses a character possesses."""
    darkvision: int = 0          # range in feet; 0 = no darkvision
    blindsight: int = 0
    tremorsense: int = 0
    truesight: int = 0


class CharacterTraits(BaseModel):
    """
    All stat-bearing traits used by the perception engine.
    Deliberately system-agnostic: skills and attributes are free-form dicts.
    """
    skills: dict[str, int] = Field(default_factory=dict)
    # e.g. {"arcana": 9, "perception": 5, "investigation": 4}

    senses: SenseProfile = Field(default_factory=SenseProfile)

    languages: list[str] = Field(default_factory=list)

    proficiencies: list[str] = Field(default_factory=list)
    # e.g. ["stonecutting", "thieves_tools", "dwarf"]
    # used for +4 racial/tool bonus per matching domain

    attributes: dict[str, int] = Field(default_factory=dict)
    # e.g. {"intelligence": 16, "wisdom": 12, "strength": 10}

    custom: dict = Field(default_factory=dict)
    # escape hatch for non-5e systems


class CharacterSheet(BaseModel):
    """
    Full character representation. Both preset (campaign JSON) and
    manually entered characters produce this same object.
    """
    character_id: str
    player_name: str
    character_name: str
    system: str = "5e"           # e.g. "5e", "pathfinder2e", "custom"
    color: str = "#8b7355"       # hex color for DM console display
    icon: str = "⚔️"             # emoji or asset key

    traits: CharacterTraits = Field(default_factory=CharacterTraits)

    def intelligence(self) -> int:
        """Convenience accessor for the intelligence attribute."""
        return self.traits.attributes.get("intelligence", 10)
