"""
Scene schema for the Asymmetric RPG Engine.
Schema only in M1. Perception logic lives in engine/perception.py (M2).
"""
from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, Field


ElementType = Literal["VITAL", "OPTIONAL", "TRAP", "REACTIVE", "EASTER_EGG", "BREADCRUMB"]
TriggerType = Literal["IMMEDIATE", "PASSIVE", "ACTIVE", "COLLABORATIVE", "REACTIVE"]
PassiveConditionKind = Literal["numeric", "passive_skill", "boolean"]
ConditionOp = Literal[">=", ">", "==", "<", "<=", "is", "is_not"]


class FalseTier(BaseModel):
    """
    Trap element false information delivery.
    Characters whose score falls in [min_score, max_score) receive false_text.
    Characters above max_score see true tier text. Below min_score: invisible.
    """
    min_score: int
    max_score: int
    text: str
    image_url: Optional[str] = None
    # optional image shown with false text (e.g. quick author upload)


class UnlockPath(BaseModel):
    """
    One independent route to perceiving a vital element.
    Vital elements must have at least two UnlockPaths.
    """
    path_id: str
    description: str             # human-readable, for DM reference only

    # Stat-based path: requires domains to score above threshold
    required_domains: list[str] = Field(default_factory=list)
    required_score: Optional[int] = None

    # Roll-based path: any character can attempt a DC check
    roll_ability: Optional[str] = None   # e.g. "investigation"
    roll_dc: Optional[int] = None

    # Proficiency-based path: racial or tool proficiency, no roll
    required_proficiency: Optional[str] = None

    # Collaborative path: character A needs elem X AND character B has elem Y
    collaborative_prereq_elements: list[str] = Field(default_factory=list)


class PassiveCondition(BaseModel):
    """Typed passive gate condition used by the M2 authoring experiments."""
    kind: PassiveConditionKind = "numeric"
    field: str
    op: ConditionOp
    value: int | float | bool | str
    tier: Optional[int] = None


class ActiveCondition(BaseModel):
    """Typed active roll condition (skill/stat + DC)."""
    roll_field: str
    dc: int
    tier: Optional[int] = None


class SceneElement(BaseModel):
    """
    A single perceivable detail within a scene.
    domain_tags drive the perception scoring formula.
    tier_texts[0] = tier 1 text, tier_texts[1] = tier 2, tier_texts[2] = tier 3.
    Tier 0 = invisible (score below first threshold).
    """
    element_id: str
    element_description: str = ""
    # DM-facing: what this element is (not shown to players as-is; guides authoring).

    element_type: ElementType
    trigger_type: TriggerType

    domain_tags: list[str] = Field(default_factory=list)
    # e.g. ["arcana", "undead", "necrotic"] or ["stonecutting", "architecture"]


    threshold_scores: list[int] = Field(default_factory=lambda: [0, 10, 14, 18])
    #threshold_scores: list[int] = Field(default_factory=list)
    # e.g. [0, 10, 14, 18]
    # score >= threshold_scores[3] → tier 3, >= threshold_scores[2] → tier 2, etc.

    #thresholds: list[int] = Field(default=[0, 10, 14, 18])
    # 4 values: [invisible_cutoff, tier1, tier2, tier3]
    # score >= thresholds[3] → tier 3, >= thresholds[2] → tier 2, etc.

    tier_texts: list[str] = Field(default_factory=list)
    # index 0 = tier 1, index 1 = tier 2, index 2 = tier 3
    # must have exactly 3 entries
    tier_image_urls: list[str] = Field(default_factory=list)
    # optional image URL per tier, same indexing as tier_texts

    false_tier: Optional[FalseTier] = None
    # only valid for TRAP elements

    unlock_paths: list[UnlockPath] = Field(default_factory=list)
    # required for VITAL elements; must have >= 2 independent paths

    beat: int = 1
    # which beat wave releases this element (PASSIVE trigger only)
    # beat 0 = fires on scene load (used for IMMEDIATE elements)

    # REACTIVE / EASTER_EGG: the action string(s) that trigger this element
    trigger_actions: list[str] = Field(default_factory=list)
    # e.g. ["examine throne", "touch mosaic", "smell air"]

    # ACTIVE: free-form roll threshold conditions authored by DM
    trigger_conditions: list[str] = Field(default_factory=list)
    # e.g. ["history > +1", "investigation >= 14"]
    passive_conditions: list[PassiveCondition] = Field(default_factory=list)
    active_conditions: list[ActiveCondition] = Field(default_factory=list)

    # BREADCRUMB: the future scene + element this crumb points toward
    breadcrumb_scene_id: Optional[str] = None
    breadcrumb_element_id: Optional[str] = None


class Scene(BaseModel):
    """
    A location or narrative moment in the campaign.
    Contains a list of SceneElements the engine evaluates per character.
    """
    scene_id: str
    title: str
    description: str             # DM-facing scene summary

    elements: list[SceneElement] = Field(default_factory=list)

    total_beats: int = 3
    # how many beat advances this scene supports before it is considered exhausted

    act: Optional[str] = None    # e.g. "act1", "act2" — campaign-defined grouping
