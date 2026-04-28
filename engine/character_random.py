"""
Random D&D 5e-style characters for testing and presets.

**Monoclass only:** each random character has exactly one class entry (level 1).
Multiclassing is intentionally not generated — keep generation simple and predictable.

``strict_primary`` enforces the class's main ability at or above ``primary_minimum``
(default 15, i.e. >14). Uses 4d6 drop-lowest for the six scores, assigns the highest
roll to the class primary, then fills skill modifiers (proficient class skills get +2).

Not a full legal character builder — tight enough for playtests, not audit-proof.
"""
from __future__ import annotations

import random
import uuid
from typing import Optional

from engine.schemas.character import (
    CharacterSheet,
    CharacterTraits,
    Dnd5eCharacterData,
    Dnd5eClassEntry,
    DND5E_ABILITY_KEYS,
    DND5E_SKILL_KEYS,
    SenseProfile,
)

# ---------------------------------------------------------------------------
# 5e reference: one primary ability per class (multiclass ignored)
# ---------------------------------------------------------------------------

CLASS_PRIMARY: dict[str, str] = {
    "barbarian": "strength",
    "bard": "charisma",
    "cleric": "wisdom",
    "druid": "wisdom",
    "fighter": "strength",
    "monk": "dexterity",
    "paladin": "strength",
    "ranger": "dexterity",
    "rogue": "dexterity",
    "sorcerer": "charisma",
    "warlock": "charisma",
    "wizard": "intelligence",
}

CLASS_SKILLS: dict[str, tuple[str, ...]] = {
    "barbarian": ("animal_handling", "athletics", "intimidation", "nature", "perception", "survival"),
    "bard": (
        "acrobatics",
        "animal_handling",
        "arcana",
        "athletics",
        "deception",
        "insight",
        "intimidation",
        "investigation",
        "nature",
        "perception",
        "performance",
        "persuasion",
        "religion",
        "sleight_of_hand",
        "stealth",
    ),
    "cleric": ("history", "insight", "medicine", "persuasion", "religion"),
    "druid": ("arcana", "animal_handling", "insight", "medicine", "nature", "perception", "religion", "survival"),
    "fighter": ("acrobatics", "animal_handling", "athletics", "history", "insight", "intimidation", "perception", "survival"),
    "monk": ("acrobatics", "athletics", "history", "insight", "religion", "stealth"),
    "paladin": ("athletics", "insight", "intimidation", "medicine", "persuasion", "religion"),
    "ranger": ("animal_handling", "athletics", "insight", "investigation", "nature", "perception", "stealth", "survival"),
    "rogue": (
        "acrobatics",
        "athletics",
        "deception",
        "insight",
        "intimidation",
        "investigation",
        "perception",
        "performance",
        "persuasion",
        "sleight_of_hand",
        "stealth",
    ),
    "sorcerer": ("arcana", "deception", "insight", "intimidation", "persuasion", "religion"),
    "warlock": ("arcana", "deception", "history", "intimidation", "investigation", "nature", "religion"),
    "wizard": ("arcana", "history", "insight", "investigation", "medicine", "religion"),
}

SKILL_ABILITY: dict[str, str] = {
    "acrobatics": "dexterity",
    "animal_handling": "wisdom",
    "arcana": "intelligence",
    "athletics": "strength",
    "deception": "charisma",
    "history": "intelligence",
    "insight": "wisdom",
    "intimidation": "charisma",
    "investigation": "intelligence",
    "medicine": "wisdom",
    "nature": "intelligence",
    "perception": "wisdom",
    "performance": "charisma",
    "persuasion": "charisma",
    "religion": "intelligence",
    "sleight_of_hand": "dexterity",
    "stealth": "dexterity",
    "survival": "wisdom",
}

RACES = (
    "Human",
    "Elf",
    "Dwarf",
    "Halfling",
    "Dragonborn",
    "Gnome",
    "Half-Elf",
    "Half-Orc",
    "Tiefling",
)

ALIGNMENTS = ("LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE")

CLASS_KEYS = tuple(CLASS_PRIMARY.keys())


def _four_d6_drop_lowest() -> int:
    dice = [random.randint(1, 6) for _ in range(4)]
    dice.sort(reverse=True)
    return sum(dice[:3])


def _ability_modifier(score: int) -> int:
    return (score - 10) // 2


def _roll_six_scores() -> list[int]:
    return [_four_d6_drop_lowest() for _ in range(6)]


def _pick_fighter_primary() -> str:
    return random.choice(("strength", "dexterity"))


def _primary_for_class(class_key: str) -> str:
    if class_key == "fighter":
        return _pick_fighter_primary()
    return CLASS_PRIMARY[class_key]


def _assign_scores_to_abilities(scores: list[int], primary: str) -> dict[str, int]:
    """Highest rolled score goes to primary; the other five scores shuffle across the rest."""
    scores = sorted(scores, reverse=True)
    others = [a for a in DND5E_ABILITY_KEYS if a != primary]
    random.shuffle(others)
    out: dict[str, int] = {primary: scores[0]}
    for i, ab in enumerate(others):
        out[ab] = scores[i + 1]
    return out


def _enforce_strict_primary(attrs: dict[str, int], primary: str, minimum: int) -> None:
    if attrs[primary] >= minimum:
        return
    attrs[primary] = random.randint(minimum, min(17, minimum + 2))


def _race_darkvision_ft(race: str) -> int:
    r = race.lower()
    if r in ("elf", "half-elf", "dwarf", "gnome", "tiefling", "dragonborn", "half-orc"):
        return 60
    return 0


def _fill_skills(class_key: str, attrs: dict[str, int], num_proficient: int = 4) -> dict[str, int]:
    pool = list(CLASS_SKILLS.get(class_key, ("perception", "insight", "investigation")))
    k = min(num_proficient, len(pool))
    chosen = random.sample(pool, k)
    profs = set(chosen)
    skills: dict[str, int] = {}
    for sk in DND5E_SKILL_KEYS:
        ab = SKILL_ABILITY.get(sk)
        if not ab:
            continue
        mod = _ability_modifier(attrs.get(ab, 10))
        if sk in profs:
            mod += 2
        skills[sk] = mod
    return skills


def _build_traits_dnd5e(
    class_key: str,
    *,
    strict_primary: bool,
    primary_minimum: int,
) -> tuple[CharacterTraits, str]:
    primary = _primary_for_class(class_key)
    scores = _roll_six_scores()
    attrs = _assign_scores_to_abilities(scores, primary)
    if strict_primary:
        _enforce_strict_primary(attrs, primary, primary_minimum)
    skills = _fill_skills(class_key, attrs)
    traits = CharacterTraits(
        skills=skills,
        attributes=dict(attrs),
        proficiencies=[],
        languages=[],
        senses=SenseProfile(),
        custom={},
    )
    return traits, primary


def random_dnd5e_character_sheet(
    *,
    player_name: str = "Player",
    character_name: Optional[str] = None,
    class_key: Optional[str] = None,
    strict_primary: bool = True,
    primary_minimum: int = 15,
) -> CharacterSheet:
    """
    Random level-1-oriented 5e character as a :class:`CharacterSheet`.

    Parameters
    ----------
    strict_primary
        If True, primary ability for the class is at least ``primary_minimum`` (default 15).
    primary_minimum
        Minimum primary score when ``strict_primary`` is True (15 => strictly > 14).
    """
    ck = (class_key or random.choice(CLASS_KEYS)).lower()
    if ck not in CLASS_PRIMARY:
        ck = "fighter"
    traits, _ = _build_traits_dnd5e(ck, strict_primary=strict_primary, primary_minimum=primary_minimum)
    race = random.choice(RACES)
    traits.senses.darkvision = _race_darkvision_ft(race)
    name = character_name or f"Random {ck.title()}"
    dnd = Dnd5eCharacterData(
        race=race,
        alignment=random.choice(ALIGNMENTS),
        classes=[Dnd5eClassEntry(name=ck.title(), level=1)],
    )
    return CharacterSheet(
        character_id=uuid.uuid4().hex[:8],
        player_name=player_name,
        character_name=name,
        system="5e",
        ruleset="dnd5e",
        dnd5e=dnd,
        traits=traits,
    )


def random_dnd5e_preset(
    preset_id: Optional[str] = None,
    *,
    class_key: Optional[str] = None,
    strict_primary: bool = True,
    primary_minimum: int = 15,
):
    """
    Random **monoclass** level-1-style 5e preset for campaign JSON
    (:class:`~engine.campaign.PresetCharacter`).
    """
    from engine.campaign import PresetCharacter

    ck = (class_key or random.choice(CLASS_KEYS)).lower()
    if ck not in CLASS_PRIMARY:
        ck = "fighter"
    traits, primary = _build_traits_dnd5e(ck, strict_primary=strict_primary, primary_minimum=primary_minimum)
    race = random.choice(RACES)
    traits.senses.darkvision = _race_darkvision_ft(race)
    pid = preset_id or f"random_{uuid.uuid4().hex[:10]}"
    dnd = Dnd5eCharacterData(
        race=race,
        alignment=random.choice(ALIGNMENTS),
        classes=[Dnd5eClassEntry(name=ck.title(), level=1)],
        racial_traits=[f"Primary: {primary}"],
    )
    return PresetCharacter(
        preset_id=pid,
        character_name=f"{race} {ck.title()}",
        icon=random.choice(["⚔️", "🛡️", "🔮", "🏹", "🗡️"]),
        color=f"#{random.randint(0x40, 0xbf):02x}{random.randint(0x50, 0xbf):02x}{random.randint(0x40, 0x9f):02x}",
        system="5e",
        ruleset="dnd5e",
        dnd5e=dnd,
        traits=traits,
        lore_notes="",
    )
