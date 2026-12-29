from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


def build_commercial_summary(industry_ranked: list[dict[str, Any]]) -> str:
    """Create a concise, evidence-backed research summary from sponsor metrics."""
    lines = [
        "# Commercial Research Summary",
        "",
        "This summary is generated from the qualifying ClinicalTrials.gov records in this run.",
        "It identifies research signals for review; it does not establish purchasing intent, budget,",
        "product fit, or willingness to buy BF Labs software.",
        "",
    ]

    if not industry_ranked:
        lines.extend(["No lead sponsors classified as INDUSTRY met the current filters.", ""])
        return "\n".join(lines)

    def add_section(title: str, rows: list[dict[str, Any]], description: str) -> None:
        lines.extend([f"## {title}", "", description, ""])
        if not rows:
            lines.extend(["No sponsors matched this section.", ""])
            return
        for item in rows:
            lines.append(
                f"- **{item['sponsor_name']}** — {item['trial_count']} qualifying trial(s); "
                f"{item['active_trial_count']} active; {item['recruiting_trial_count']} recruiting; "
                f"{item['recently_updated_trial_count']} registry record(s) updated within 730 days; "
                f"latest update: {item['latest_update_date'] or 'not available'}; "
                f"NCT IDs: {item['nct_ids']}."
            )
        lines.append("")

    add_section(
        "Top five industry sponsors by heuristic score",
        industry_ranked[:5],
        "Sorted using the documented 100-point score and deterministic tie-breakers.",
    )

    largest_pipelines = sorted(
        industry_ranked,
        key=lambda x: (
            -x["trial_count"],
            -x["active_trial_count"],
            -x["recruiting_trial_count"],
            x["sponsor_name"].casefold(),
        ),
    )[:5]
    add_section(
        "Industry sponsors with the largest qualifying trial portfolios",
        largest_pipelines,
        "Sorted by absolute qualifying-trial count, then active and recruiting trial counts. "
        "This view highlights pipeline size separately from the composite heuristic score.",
    )

    most_active = sorted(
        industry_ranked,
        key=lambda x: (-x["active_trial_count"], -x["trial_count"], x["sponsor_name"].casefold()),
    )[:5]
    add_section(
        "Sponsors with the most active qualifying trials",
        most_active,
        "Active statuses are RECRUITING, NOT_YET_RECRUITING, ENROLLING_BY_INVITATION, and ACTIVE_NOT_RECRUITING.",
    )

    most_recruiting = sorted(
        industry_ranked,
        key=lambda x: (-x["recruiting_trial_count"], -x["trial_count"], x["sponsor_name"].casefold()),
    )[:5]
    add_section(
        "Sponsors with the most recruiting qualifying trials",
        most_recruiting,
        "This view counts trials whose overall status is exactly RECRUITING.",
    )

    smaller_active = [
        x for x in industry_ranked
        if 1 <= x["trial_count"] <= 3
        and x["active_trial_count"] >= 1
        and x["recently_updated_trial_count"] >= 1
    ]
    smaller_active.sort(
        key=lambda x: (
            -x["recently_updated_trial_count"],
            -x["active_trial_count"],
            -x["overall_score"],
            x["sponsor_name"].casefold(),
        )
    )
    add_section(
        "Smaller industry sponsors with active and recently updated records",
        smaller_active[:10],
        "This descriptive segment includes sponsors with 1–3 qualifying trials, at least one active trial, and at least one registry record updated within 730 days.",
    )

    lines.extend([
        "## Interpretation and limitations",
        "",
        "- A registry update is a data-freshness signal. It does not establish trial progress or indicate that a sponsor is seeking external software.",
        "- Active status is not the same as recruiting status; the report displays both separately.",
        "- Sponsor classification is taken from the registry's lead-sponsor class and is only a coarse commercial filter.",
        "- NCT IDs are included so each research observation can be checked against its source record.",
        "",
    ])
    return "\n".join(lines)


def write_outputs(
    trials: list[dict[str, Any]],
    excluded_trials: list[dict[str, Any]],
    ranked_sponsors: list[dict[str, Any]],
    industry_ranked_sponsors: list[dict[str, Any]],
    run_metadata: dict[str, Any],
    output_dir: str | Path = "output",
) -> dict[str, str]:
    """Write source trials, exclusions, rankings, metadata, and summary."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    trial_columns = [
        "nct_id", "brief_title", "study_url", "conditions", "phases",
        "phase_classification", "is_combined_phase", "lead_sponsor_name",
        "lead_sponsor_class", "overall_status", "is_active", "is_recruiting",
        "last_update_posted_date", "last_update_date", "has_valid_update_date",
        "recently_updated_within_730_days", "future_update_date",
        "study_start_date", "primary_completion_date",
    ]
    excluded_columns = [
        "nct_id", "brief_title", "title_mentions_ulcerative_colitis", "study_url", "listed_conditions", "phases",
        "lead_sponsor_name", "lead_sponsor_class", "overall_status",
        "last_update_posted_date", "rejection_reason",
    ]
    sponsor_columns = [
        "rank", "sponsor_name", "sponsor_class", "overall_score",
        "trial_volume_score", "active_pipeline_score", "recent_registry_update_score",
        "commercial_relevance_score", "trial_count", "active_trial_count",
        "recruiting_trial_count", "recently_updated_trial_count", "latest_update_date",
        "phase_2_only_count", "combined_phase_1_2_count", "combined_phase_2_3_count",
        "other_combined_phase_count", "nct_ids", "ranking_reason",
    ]

    trials_df = pd.DataFrame(trials).reindex(columns=trial_columns)
    excluded_df = pd.DataFrame(excluded_trials).reindex(columns=excluded_columns)
    sponsors_df = pd.DataFrame(ranked_sponsors).reindex(columns=sponsor_columns)
    industry_df = pd.DataFrame(industry_ranked_sponsors).reindex(columns=sponsor_columns)

    paths = {
        "ranked_sponsors": output_path / "ranked_sponsors.csv",
        "industry_ranked_sponsors": output_path / "industry_ranked_sponsors.csv",
        "qualifying_trials": output_path / "qualifying_trials.csv",
        "excluded_trials_audit": output_path / "excluded_trials_audit.csv",
        "commercial_summary": output_path / "commercial_summary.md",
        "run_metadata": output_path / "run_metadata.json",
    }

    trials_df.to_csv(paths["qualifying_trials"], index=False, encoding="utf-8-sig")
    excluded_df.to_csv(paths["excluded_trials_audit"], index=False, encoding="utf-8-sig")
    sponsors_df.to_csv(paths["ranked_sponsors"], index=False, encoding="utf-8-sig")
    industry_df.to_csv(paths["industry_ranked_sponsors"], index=False, encoding="utf-8-sig")
    paths["commercial_summary"].write_text(
        build_commercial_summary(industry_ranked_sponsors), encoding="utf-8"
    )

    metadata = dict(run_metadata)
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    metadata["output_files"] = {key: str(value) for key, value in paths.items()}
    with paths["run_metadata"].open("w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2, ensure_ascii=False, default=str)

    return {key: str(value) for key, value in paths.items()}


def print_ranking_table(ranked: list[dict[str, Any]], title: str, limit: int = 15) -> None:
    """Print a compact sponsor ranking without notebook-specific APIs."""
    print(f"\n{title}")
    print("-" * len(title))
    if not ranked:
        print("No sponsors matched this view.")
        return
    frame = pd.DataFrame(ranked)
    display_columns = [
        "rank", "sponsor_name", "sponsor_class", "overall_score",
        "trial_count", "active_trial_count", "recruiting_trial_count",
        "recently_updated_trial_count",
    ]
    print(frame[display_columns].head(limit).to_string(index=False))
