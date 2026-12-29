from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


def build_commercial_summary(
    industry_ranked: list[dict[str, Any]],
    *,
    all_ranked: list[dict[str, Any]] | None = None,
    trials: list[dict[str, Any]] | None = None,
    run_metadata: dict[str, Any] | None = None,
) -> str:
    """Create an evidence-backed research summary from registry metrics.

    Explicitly separates registry facts, derived metrics, and commercial
    hypotheses requiring independent validation.
    """
    meta = run_metadata or {}
    retrieval_date = meta.get("scoring_reference_date") or "not recorded"
    api_timestamp = meta.get("api_data_timestamp") or "not provided by API"
    counts = meta.get("counts") or {}
    qualifying_count = counts.get(
        "qualifying_trials",
        len(trials) if trials is not None else sum(int(x.get("trial_count", 0)) for x in (all_ranked or industry_ranked)),
    )
    lines = [
        "# Commercial Research Summary",
        "",
        f"- **Snapshot reference date:** {retrieval_date}",
        f"- **ClinicalTrials.gov data timestamp:** {api_timestamp}",
        f"- **Qualifying trials:** {qualifying_count}",
        f"- **Unique lead sponsors:** {counts.get('unique_lead_sponsors', len(all_ranked or industry_ranked))}",
        f"- **Industry lead sponsors:** {counts.get('industry_sponsors', len(industry_ranked))}",
        "",
        "This report is a desk-research shortlist built from ClinicalTrials.gov API v2 records.",
        "It does **not** establish purchasing intent, budget, vendor spend, internal technology stack,",
        "outsourcing decisions, decision-maker contacts, or BF Labs product fit.",
        "",
        "## A. Registry facts (directly from ClinicalTrials.gov)",
        "",
    ]

    if trials:
        from collections import Counter
        status_counts = Counter(t.get("overall_status", "UNKNOWN") for t in trials)
        phase_counts = Counter(t.get("phase_classification", "UNKNOWN") for t in trials)
        class_counts = Counter(t.get("lead_sponsor_class", "UNKNOWN") for t in trials)
        lines.append(
            "- **Study statuses (qualifying trials):** "
            + ", ".join(f"{k}={v}" for k, v in status_counts.most_common())
            + "."
        )
        lines.append(
            "- **Phase classifications:** "
            + ", ".join(f"{k}={v}" for k, v in phase_counts.most_common())
            + "."
        )
        lines.append(
            "- **Lead sponsor classes (by trial count):** "
            + ", ".join(f"{k}={v}" for k, v in class_counts.most_common())
            + "."
        )
    else:
        lines.append("- Trial-level breakdown not supplied to summary builder.")
    lines.append("")

    if not industry_ranked:
        lines.extend(["No lead sponsors classified as INDUSTRY met the current filters.", ""])
        return "\n".join(lines)

    lines.extend([
        "## B. Derived metrics (industry sponsor shortlist)",
        "",
        "Scores apply the same 100-point heuristic to overall and industry-only rankings with no flat "
        "sponsor-class bonus. `other_active_trial_count` excludes `RECRUITING` (no double-counting) and "
        "`NOT_YET_RECRUITING` (reported separately as upcoming, not active).",
        "",
    ])

    def add_section(title: str, rows: list[dict[str, Any]], description: str) -> None:
        lines.extend([f"### {title}", "", description, ""])
        if not rows:
            lines.extend(["No sponsors matched this section.", ""])
            return
        for item in rows:
            other_active = item.get(
                "other_active_trial_count",
                item["active_trial_count"] - item["recruiting_trial_count"],
            )
            lines.append(
                f"- **{item['sponsor_name']}** — score **{item['research_priority_score']:.2f}/100**; "
                f"{item['trial_count']} qualifying trial(s) ({item['portfolio_size_band'].lower()}); "
                f"{item['active_trial_count']} active ({item['recruiting_trial_count']} recruiting, "
                f"{other_active} other active), {item.get('upcoming_trial_count', 0)} upcoming; "
                f"{item['recently_updated_trial_count']} updated within 730 days; "
                f"latest update: {item['latest_update_date'] or 'not available'}; "
                f"Phase 2-only: {item.get('phase_2_only_count', 0)}, "
                f"combined: {item.get('combined_phase_1_2_count', 0) + item.get('combined_phase_2_3_count', 0) + item.get('other_combined_phase_count', 0)}; "
                f"NCT IDs: {item['nct_ids']}."
            )
        lines.append("")

    add_section(
        "Top 10 industry sponsors by research-priority score",
        industry_ranked[:10],
        "Sorted using the documented 30/35/25/10 heuristic and deterministic tie-breakers.",
    )

    largest_pipelines = sorted(
        industry_ranked,
        key=lambda x: (
            -x["trial_count"],
            -x["recruiting_trial_count"],
            -x["active_trial_count"],
            x["sponsor_name"].casefold(),
        ),
    )[:5]
    add_section(
        "Largest qualifying trial portfolios",
        largest_pipelines,
        "Sorted by total qualifying Phase 2 UC trial count (includes historical/completed studies).",
    )

    most_active = sorted(
        industry_ranked,
        key=lambda x: (-x["active_trial_count"], -x["recruiting_trial_count"], -x["trial_count"], x["sponsor_name"].casefold()),
    )[:5]
    add_section(
        "Most active qualifying trials",
        most_active,
        "Active statuses are RECRUITING, ENROLLING_BY_INVITATION, and ACTIVE_NOT_RECRUITING. "
        "NOT_YET_RECRUITING is excluded here and reported separately as upcoming.",
    )

    upcoming_sponsors = sorted(
        [x for x in industry_ranked if x.get("upcoming_trial_count", 0) >= 1],
        key=lambda x: (-x.get("upcoming_trial_count", 0), -x["active_trial_count"], -x["trial_count"], x["sponsor_name"].casefold()),
    )
    add_section(
        "Upcoming qualifying trials (NOT_YET_RECRUITING)",
        upcoming_sponsors,
        "`NOT_YET_RECRUITING` trials are excluded from active, recruiting and other-active pipeline counts "
        "and are reported separately through `upcoming_trial_count`. They remain included in total "
        "qualifying-trial volume and registry-update recency, but receive no separate upcoming-pipeline score.",
    )

    most_recruiting = sorted(
        industry_ranked,
        key=lambda x: (-x["recruiting_trial_count"], -x["trial_count"], x["sponsor_name"].casefold()),
    )[:5]
    add_section(
        "Most recruiting qualifying trials",
        most_recruiting,
        "Counts only trials whose overall status is exactly RECRUITING.",
    )

    most_recent = sorted(
        industry_ranked,
        key=lambda x: (-x["recently_updated_trial_count"], -(int(bool(x["active_trial_count"]))), x["sponsor_name"].casefold()),
    )[:5]
    add_section(
        "Most recently updated trial records (within 730 days)",
        most_recent,
        "Registry-update count is a data-freshness proxy; updates can also reflect close-out or administrative edits on inactive trials.",
    )

    smaller_active = [
        x for x in industry_ranked
        if 1 <= x["trial_count"] <= 3
        and x["active_trial_count"] >= 1
        and x["recently_updated_trial_count"] >= 1
    ]
    smaller_active.sort(
        key=lambda x: (
            -x["recruiting_trial_count"],
            -x["active_trial_count"],
            -x["recently_updated_trial_count"],
            -x["research_priority_score"],
            x["sponsor_name"].casefold(),
        )
    )
    add_section(
        "Smaller industry sponsors (1–3 trials) with active and recently updated records",
        smaller_active[:10],
        "Includes emerging or focused sponsors with active UC Phase 2 studies. Treat these as lower-volume desk-research leads.",
    )

    if all_ranked:
        non_ind_top = [s for s in all_ranked[:10] if str(s.get("sponsor_class", "")).upper() != "INDUSTRY"]
        if non_ind_top:
            lines.extend([
                "### Non-industry sponsors in the overall top 10",
                "",
                "Because sponsor class no longer adds flat bonus points, academic and government sponsors "
                "with strong active pipelines appear honestly in `ranked_sponsors.csv` and are separated "
                "from `industry_ranked_sponsors.csv`:",
                "",
            ])
            for item in non_ind_top:
                lines.append(
                    f"- **{item['sponsor_name']}** ({item['sponsor_class']}) — overall rank #{item['rank']}, "
                    f"score **{item['research_priority_score']:.2f}/100**; "
                    f"{item['trial_count']} trial(s), {item['active_trial_count']} active, "
                    f"{item['recruiting_trial_count']} recruiting; NCT IDs: {item['nct_ids']}."
                )
            lines.append("")

    # Commercial hypotheses strictly framed as unverified research directions.
    top_names = ", ".join(item["sponsor_name"] for item in industry_ranked[:5])
    active_industry_count = sum(1 for item in industry_ranked if item["active_trial_count"] >= 1)
    recruiting_industry_count = sum(1 for item in industry_ranked if item["recruiting_trial_count"] >= 1)
    upcoming_only_count = sum(
        1 for item in industry_ranked
        if item["active_trial_count"] == 0 and item.get("upcoming_trial_count", 0) >= 1
    )
    inactive_only_count = sum(
        1 for item in industry_ranked
        if item["active_trial_count"] == 0 and item.get("upcoming_trial_count", 0) == 0
    )
    lines.extend([
        "## C. Commercial hypotheses (require independent validation)",
        "",
        f"- **Tier-1 research queue:** {top_names} combine multi-trial UC Phase 2 portfolios with "
        "current active or recently updated studies. *Hypothesis:* these sponsors are more likely to "
        "have ongoing clinical-operations activity worth researching further than historical-only sponsors.",
        f"- **Active pipeline concentration:** Only {active_industry_count} of {len(industry_ranked)} "
        f"industry sponsors ({recruiting_industry_count} recruiting) currently have active Phase 2 UC trials; "
        f"{upcoming_only_count} have upcoming-only (`NOT_YET_RECRUITING`) records and {inactive_only_count} "
        "have only inactive/historical records. *Hypothesis:* filtering on active/recruiting status avoids "
        "wasting GTM research time on dormant portfolios.",
        "- **Focused biotech research:** Smaller sponsors (1–3 trials) with recruiting Phase 2 UC studies "
        "may have fewer legacy enterprise processes, *hypothesis* that warrants verification rather than assumption.",
        "- **Corporate entity review:** Lead sponsor names are not rolled up to parent companies "
        "(e.g., Janssen Research & Development, LLC is a Johnson & Johnson entity; Genentech, Inc. is a Roche subsidiary). "
        "*Hypothesis:* manual entity resolution would consolidate portfolios before outreach planning.",
        "",
        "## What information is missing",
        "",
        "- Parent-company ownership and corporate group consolidation.",
        "- Trial enrollment targets, site counts, and operational complexity.",
        "- Outsourcing arrangements (CRO usage, internal vs external teams).",
        "- Sponsor budgets, procurement cycles, software stack, and buying intent.",
        "- Verified decision-makers or contact details.",
        "- Non-lead collaborator roles (collaborators are intentionally not aggregated as lead sponsors).",
        "",
        "## Limitations",
        "",
        "- Registry data is self-reported by sponsors and may lag real-world trial status.",
        "- Scores reflect observable ClinicalTrials.gov signals under a transparent heuristic, not validated commercial conversion outcomes.",
        "- Recent registry updates capture administrative edits and study close-outs as well as active progression.",
        "- Basket/platform studies listing multiple conditions including ulcerative colitis are included under the condition rule.",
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
    """Write trial, exclusion, review-candidate, ranking, and metadata files."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    trial_columns = [
        "nct_id", "brief_title", "study_url", "conditions", "phases",
        "phase_classification", "is_combined_phase", "lead_sponsor_name",
        "lead_sponsor_class", "overall_status", "is_active", "is_recruiting", "is_upcoming",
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
        "rank", "sponsor_name", "sponsor_class", "research_priority_score",
        "portfolio_size_band", "trial_volume_score", "recruiting_pipeline_score",
        "other_active_pipeline_score", "recent_registry_update_score",
        "trial_count", "active_trial_count", "recruiting_trial_count",
        "other_active_trial_count", "upcoming_trial_count", "recently_updated_trial_count",
        "latest_update_date", "phase_2_only_count", "combined_phase_1_2_count",
        "combined_phase_2_3_count", "other_combined_phase_count",
        "nct_ids", "ranking_reason",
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
        "manual_review_candidates": output_path / "manual_review_candidates.csv",
        "commercial_summary": output_path / "commercial_summary.md",
        "run_metadata": output_path / "run_metadata.json",
    }

    trials_df.to_csv(paths["qualifying_trials"], index=False, encoding="utf-8-sig")
    excluded_df.to_csv(paths["excluded_trials_audit"], index=False, encoding="utf-8-sig")
    sponsors_df.to_csv(paths["ranked_sponsors"], index=False, encoding="utf-8-sig")
    industry_df.to_csv(paths["industry_ranked_sponsors"], index=False, encoding="utf-8-sig")

    review_candidates = excluded_df.loc[
        excluded_df["title_mentions_ulcerative_colitis"].fillna(False).astype(bool)
    ].copy()
    review_candidates["review_note"] = (
        "Manual review required: title mentions ulcerative colitis, but listed conditions did not meet "
        "the strict inclusion rule. This record is not included in the primary results."
    )
    review_candidates.to_csv(paths["manual_review_candidates"], index=False, encoding="utf-8-sig")

    paths["commercial_summary"].write_text(
        build_commercial_summary(
            industry_ranked_sponsors,
            all_ranked=ranked_sponsors,
            trials=trials,
            run_metadata=run_metadata,
        ),
        encoding="utf-8",
    )

    metadata = dict(run_metadata)
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    metadata["output_files"] = {key: value.as_posix() for key, value in paths.items()}
    with paths["run_metadata"].open("w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2, ensure_ascii=False, default=str)

    return {key: value.as_posix() for key, value in paths.items()}


def print_ranking_table(ranked: list[dict[str, Any]], title: str, limit: int = 15) -> None:
    """Print a compact sponsor ranking without notebook-specific APIs."""
    print(f"\n{title}")
    print("-" * len(title))
    if not ranked:
        print("No sponsors matched this view.")
        return
    frame = pd.DataFrame(ranked)
    display_columns = [
        "rank", "sponsor_name", "sponsor_class", "research_priority_score",
        "trial_count", "active_trial_count", "recruiting_trial_count",
        "other_active_trial_count", "upcoming_trial_count", "recently_updated_trial_count", "portfolio_size_band",
    ]
    print(frame[display_columns].head(limit).to_string(index=False))
