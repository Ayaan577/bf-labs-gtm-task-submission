from __future__ import annotations

from datetime import date
from typing import Any

from .config import RECENT_REGISTRY_UPDATE_DAYS, WEIGHTS


def score_sponsor(sponsor: dict[str, Any]) -> dict[str, Any]:
    """Calculate the transparent 100-point commercial-priority heuristic."""
    total = int(sponsor["trial_count"])
    if total <= 0:
        raise ValueError("A sponsor must have at least one qualifying trial")

    active = int(sponsor["active_trial_count"])
    recently_updated = int(sponsor["recently_updated_trial_count"])
    volume_score = min(total / 4.0, 1.0) * WEIGHTS["trial_volume"]
    active_score = (active / total) * WEIGHTS["active_pipeline"]
    recent_score = (recently_updated / total) * WEIGHTS["recent_registry_update"]
    commercial_score = (
        WEIGHTS["commercial_relevance"]
        if sponsor["sponsor_class"] == "INDUSTRY" else 0.0
    )
    total_score = volume_score + active_score + recent_score + commercial_score

    phase2_only = int(sponsor.get("phase_2_only_count", 0))
    phase12 = int(sponsor.get("combined_phase_1_2_count", 0))
    phase23 = int(sponsor.get("combined_phase_2_3_count", 0))
    other_combined = int(sponsor.get("other_combined_phase_count", 0))
    combined_total = phase12 + phase23 + other_combined
    recruiting = int(sponsor.get("recruiting_trial_count", 0))
    latest = sponsor.get("latest_update_date") or "not available"

    explanation = (
        f"{total} qualifying ulcerative-colitis Phase 2 trial(s): {phase2_only} Phase 2-only "
        f"and {combined_total} combined-phase; {active} active, including {recruiting} recruiting; "
        f"{recently_updated} registry record(s) updated within the last "
        f"{RECENT_REGISTRY_UPDATE_DAYS} days; latest registry update {latest}; "
        f"lead sponsor class {sponsor['sponsor_class']}. Registry-update recency measures "
        f"record freshness, not trial progress or buying intent."
    )

    return {
        **sponsor,
        "trial_volume_score": round(volume_score, 2),
        "active_pipeline_score": round(active_score, 2),
        "recent_registry_update_score": round(recent_score, 2),
        "commercial_relevance_score": round(commercial_score, 2),
        "overall_score": round(total_score, 2),
        "ranking_reason": explanation,
    }


def rank_sponsors(sponsors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score and deterministically rank sponsor aggregates."""
    scored = [score_sponsor(sponsor) for sponsor in sponsors]

    def sort_key(sponsor: dict[str, Any]) -> tuple[Any, ...]:
        latest = sponsor["latest_update_date"]
        latest_ordinal = date.fromisoformat(latest).toordinal() if latest else 0
        return (
            -sponsor["overall_score"],
            -sponsor["trial_count"],
            -sponsor["active_trial_count"],
            -latest_ordinal,
            sponsor["sponsor_name"].casefold(),
        )

    scored.sort(key=sort_key)
    for index, sponsor in enumerate(scored, start=1):
        sponsor["rank"] = index
    return scored


def rank_industry_sponsors(sponsors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter INDUSTRY sponsors and re-rank the subset from 1, unchanged scores."""
    industry_only = [s for s in sponsors if s.get("sponsor_class") == "INDUSTRY"]
    return rank_sponsors(industry_only)
