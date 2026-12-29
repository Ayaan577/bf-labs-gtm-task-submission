from __future__ import annotations

import logging
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from src.api_client import fetch_all_studies, fetch_api_version
from src.config import (
    ACTIVE_STATUSES,
    CONDITION_QUERY,
    OTHER_ACTIVE_STATUSES,
    PHASE_FILTER_QUERY,
    RECENT_REGISTRY_UPDATE_DAYS,
    SCORE_CAPS,
    UPCOMING_STATUSES,
    WEIGHTS,
)
from src.data_processor import aggregate_by_sponsor, process_studies
from src.exporter import print_ranking_table, write_outputs
from src.ranking import rank_industry_sponsors, rank_sponsors
from src.snapshot_validation import validate_snapshot_files


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    print("BF Labs — Clinical Trial Sponsor Intelligence")
    print("Retrieving live ClinicalTrials.gov records...\n")

    studies, fetch_metadata = fetch_all_studies()
    try:
        api_metadata = fetch_api_version()
    except Exception as exc:
        print(f"Warning: unable to retrieve API version metadata: {exc}")
        api_metadata = {"api_version": None, "data_timestamp": None}

    run_date = date.today()
    trials, excluded_trials, processing_stats = process_studies(studies, today=run_date)
    sponsor_aggregates = aggregate_by_sponsor(trials)
    overall_ranking = rank_sponsors(sponsor_aggregates)
    industry_ranking = rank_industry_sponsors(sponsor_aggregates)

    phase_counts = Counter(t["phase_classification"] for t in trials)
    run_metadata = {
        "project": "BF Labs Clinical Trial Sponsor Intelligence",
        "api_endpoint": "https://clinicaltrials.gov/api/v2/studies",
        "api_version": api_metadata.get("api_version"),
        "api_data_timestamp": api_metadata.get("data_timestamp"),
        "retrieval_date_utc": datetime.now(timezone.utc).isoformat(),
        "scoring_reference_date": run_date.isoformat(),
        "query": {
            "query.cond": CONDITION_QUERY,
            "filter.advanced": PHASE_FILTER_QUERY,
            "phase_inclusion_rule": "Include records whose phase array contains PHASE2; distinguish combined phases in outputs.",
            "condition_inclusion_rule": "At least one listed condition must explicitly name ulcerative colitis, including the word-order variation Colitis, Ulcerative.",
        },
        "fetch": fetch_metadata,
        "processing": processing_stats,
        "counts": {
            "qualifying_trials": len(trials),
            "active_trials": sum(bool(t["is_active"]) for t in trials),
            "recruiting_trials": sum(bool(t["is_recruiting"]) for t in trials),
            "upcoming_trials": sum(bool(t["is_upcoming"]) for t in trials),
            "excluded_records_audited": len(excluded_trials),
            "unique_lead_sponsors": len(sponsor_aggregates),
            "industry_sponsors": len(industry_ranking),
            "phase_2_only_trials": phase_counts.get("Phase 2 only", 0),
            "combined_phase_1_2_trials": phase_counts.get("Combined Phase 1/2", 0),
            "combined_phase_2_3_trials": phase_counts.get("Combined Phase 2/3", 0),
            "other_combined_phase_2_trials": sum(
                v for k, v in phase_counts.items() if k.startswith("Other combined Phase 2 study")
            ),
            "phase_classification_counts": dict(phase_counts),
        },
        "scoring_methodology": {
            "type": "Sponsor research-priority heuristic (0-100); not calibrated against actual buyer behaviour and not a prediction of purchase intent, budget, product fit, scientific quality, or clinical success.",
            "weights": WEIGHTS,
            "score_caps": SCORE_CAPS,
            "trial_volume": f"min(qualifying_trials / {SCORE_CAPS['trial_volume_trials']}, 1) * {WEIGHTS['trial_volume']}",
            "recruiting_pipeline": f"min(recruiting_qualifying_trials / {SCORE_CAPS['recruiting_pipeline_trials']}, 1) * {WEIGHTS['recruiting_pipeline']}",
            "other_active_pipeline": f"min(other_active_qualifying_trials / {SCORE_CAPS['other_active_pipeline_trials']}, 1) * {WEIGHTS['other_active_pipeline']} (excludes RECRUITING to avoid double-counting)",
            "recent_registry_update": f"min(trials_updated_within_{RECENT_REGISTRY_UPDATE_DAYS}_days / {SCORE_CAPS['recent_registry_update_trials']}, 1) * {WEIGHTS['recent_registry_update']}",
            "sponsor_class_handling": "No flat bonus points awarded for INDUSTRY classification. Sponsor class is used strictly to filter the separate industry-only ranking, with the exact same 0-100 formula applied to both rankings.",
            "recent_registry_update_interpretation": "A data-freshness proxy using a capped count; an update does not prove trial progress or purchase intent.",
            "active_statuses": sorted(ACTIVE_STATUSES),
            "other_active_statuses": sorted(OTHER_ACTIVE_STATUSES),
            "upcoming_statuses": sorted(UPCOMING_STATUSES),
            "upcoming_pipeline_handling": "`NOT_YET_RECRUITING` trials are excluded from active, recruiting and other-active pipeline counts and are reported separately through `upcoming_trial_count`. They remain included in total qualifying-trial volume and registry-update recency, but receive no separate upcoming-pipeline score.",
            "industry_view": "Filter overall sponsor aggregates to lead sponsor class INDUSTRY, then re-rank the subset from 1 using the same scores and tie-breakers.",
            "tie_breaking": "(-research_priority_score, -trial_count, -recruiting_trial_count, -active_trial_count, -latest_update_ordinal, sponsor_name.casefold())",
            "deduplication": "Validate records before deduplication. For duplicate qualifying NCT IDs, retain the record with the newest valid last-update date; ties retain the first record.",
        },
    }

    paths = write_outputs(
        trials=trials,
        excluded_trials=excluded_trials,
        ranked_sponsors=overall_ranking,
        industry_ranked_sponsors=industry_ranking,
        run_metadata=run_metadata,
        output_dir=Path("output"),
    )

    print(f"API records retrieved: {fetch_metadata['records_retrieved']}")
    print(f"API totalCount: {fetch_metadata['api_total_count']}")
    print(f"Pages retrieved: {fetch_metadata['pages_retrieved']}")
    print(f"Qualifying ulcerative-colitis Phase 2 trials: {len(trials)}")
    print(f"Excluded records written to audit: {len(excluded_trials)}")
    print(
        "Audited excluded titles mentioning ulcerative colitis: "
        f"{processing_stats['audited_titles_mention_ulcerative_colitis']}"
    )
    print(f"Unique lead sponsors: {len(sponsor_aggregates)}")
    print(f"Industry lead sponsors: {len(industry_ranking)}")
    print(f"Trials with valid update dates: {processing_stats['trials_with_valid_update_date']}")
    print(f"Trials updated within {RECENT_REGISTRY_UPDATE_DAYS} days: {processing_stats['recent_registry_updates_within_730_days']}")
    print(f"Phase classification counts: {dict(phase_counts)}")

    print_ranking_table(overall_ranking, "OVERALL SPONSOR RANKING — TOP 15")
    print_ranking_table(industry_ranking, "INDUSTRY-ONLY SPONSOR RESEARCH SHORTLIST — TOP 15")

    validation = validate_snapshot_files(Path("output"))
    paths["data_quality_report"] = validation["report_path"]
    print(
        f"\nSnapshot validation: {validation['checks_passed']} checks passed; "
        f"{validation['manual_review_candidates']} manual-review candidates written."
    )

    print("\nGenerated files:")
    for name, path in paths.items():
        print(f"- {name}: {path}")


if __name__ == "__main__":
    main()
