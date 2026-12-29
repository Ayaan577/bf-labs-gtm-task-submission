from __future__ import annotations

from datetime import date
from typing import Any

from .config import RECENT_REGISTRY_UPDATE_DAYS, SCORE_CAPS, WEIGHTS


def portfolio_size_band(trial_count: int) -> str:
    if trial_count <= 2:
        return "Small (1–2 trials)"
    if trial_count <= 5:
        return "Medium (3–5 trials)"
    return "Broad (6+ trials)"


def score_sponsor(sponsor: dict[str, Any]) -> dict[str, Any]:
    """Calculate a transparent 100-point sponsor research-priority heuristic.

    Recruiting and other-active counts are mutually exclusive so active trials
    are not double-counted. Registry freshness uses a capped count rather than
    a ratio to avoid inflating single-trial sponsors. Sponsor class is used to
    segment the industry-only shortlist rather than adding flat bonus points.
    """
    total = int(sponsor["trial_count"])
    active = int(sponsor["active_trial_count"])
    recruiting = int(sponsor["recruiting_trial_count"])
    other_active = int(sponsor.get("other_active_trial_count", active - recruiting))
    upcoming = int(sponsor.get("upcoming_trial_count", 0))
    recently_updated = int(sponsor["recently_updated_trial_count"])

    if total <= 0:
        raise ValueError("A sponsor must have at least one qualifying trial")
    if not 0 <= recruiting <= active <= total:
        raise ValueError("Sponsor pipeline counts must satisfy 0 <= recruiting <= active <= total")
    if other_active != active - recruiting:
        raise ValueError("other_active_trial_count must equal active_trial_count - recruiting_trial_count")
    if not 0 <= upcoming <= total - active:
        raise ValueError("upcoming_trial_count must be between 0 and total - active")
    if not 0 <= recently_updated <= total:
        raise ValueError("Recently updated trial count must be between zero and trial count")

    components = {
        "trial_volume_score": min(total / SCORE_CAPS["trial_volume_trials"], 1.0) * WEIGHTS["trial_volume"],
        "recruiting_pipeline_score": min(recruiting / SCORE_CAPS["recruiting_pipeline_trials"], 1.0) * WEIGHTS["recruiting_pipeline"],
        "other_active_pipeline_score": min(other_active / SCORE_CAPS["other_active_pipeline_trials"], 1.0) * WEIGHTS["other_active_pipeline"],
        "recent_registry_update_score": min(recently_updated / SCORE_CAPS["recent_registry_update_trials"], 1.0) * WEIGHTS["recent_registry_update"],
    }
    components = {key: round(value, 2) for key, value in components.items()}
    priority_score = round(sum(components.values()), 2)
    if not 0.0 <= priority_score <= 100.0:
        raise ValueError(f"Score out of bounds [0, 100]: {priority_score}")

    phase2_only = int(sponsor.get("phase_2_only_count", 0))
    phase12 = int(sponsor.get("combined_phase_1_2_count", 0))
    phase23 = int(sponsor.get("combined_phase_2_3_count", 0))
    other_combined = int(sponsor.get("other_combined_phase_count", 0))
    combined_total = phase12 + phase23 + other_combined
    latest = sponsor.get("latest_update_date") or "not available"
    sponsor_class = str(sponsor["sponsor_class"]).upper()

    explanation = (
        f"{total} qualifying ulcerative-colitis Phase 2 trial(s) ({portfolio_size_band(total)} portfolio): "
        f"{phase2_only} Phase 2-only and {combined_total} combined-phase; "
        f"{active} active ({recruiting} recruiting, {other_active} other active), "
        f"{upcoming} upcoming (not yet recruiting); "
        f"{recently_updated} registry record(s) updated within {RECENT_REGISTRY_UPDATE_DAYS} days; "
        f"latest registry update {latest}; lead sponsor class {sponsor_class}. "
        "Registry-update recency measures record freshness; these signals do not establish purchasing intent."
    )

    return {
        **sponsor,
        "other_active_trial_count": other_active,
        "upcoming_trial_count": upcoming,
        **components,
        "portfolio_size_band": portfolio_size_band(total),
        "research_priority_score": priority_score,
        "ranking_reason": explanation,
    }


def rank_sponsors(sponsors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score and deterministically rank sponsor aggregates."""
    scored = [score_sponsor(sponsor) for sponsor in sponsors]

    def sort_key(sponsor: dict[str, Any]) -> tuple[Any, ...]:
        latest = sponsor["latest_update_date"]
        latest_ordinal = date.fromisoformat(latest).toordinal() if latest else 0
        return (
            -sponsor["research_priority_score"],
            -sponsor["trial_count"],
            -sponsor["recruiting_trial_count"],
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
    industry_only = [
        s for s in sponsors if str(s.get("sponsor_class") or "").upper().strip() == "INDUSTRY"
    ]
    return rank_sponsors(industry_only)
