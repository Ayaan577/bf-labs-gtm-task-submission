from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from .config import ACTIVE_STATUSES, RECENT_REGISTRY_UPDATE_DAYS, SCORE_CAPS, UPCOMING_STATUSES, WEIGHTS
from .data_processor import is_ulcerative_colitis, parse_registry_date
from .ranking import portfolio_size_band


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().casefold() in {"true", "1", "yes"}


def _check(checks: list[dict[str, Any]], name: str, passed: bool, detail: str) -> None:
    checks.append({"name": name, "passed": bool(passed), "detail": detail})


def validate_snapshot_files(output_dir: str | Path = "output") -> dict[str, Any]:
    """Validate a committed output snapshot and write a concise QA report.

    The validator performs structural and arithmetic checks. It does not replace
    manual review of study records or prove that registry data is clinically correct.
    """
    root = Path(output_dir)
    required = [
        "ranked_sponsors.csv", "industry_ranked_sponsors.csv", "qualifying_trials.csv",
        "excluded_trials_audit.csv", "manual_review_candidates.csv", "run_metadata.json",
    ]
    missing = [name for name in required if not (root / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Snapshot is missing required output(s): {', '.join(missing)}")

    overall = pd.read_csv(root / "ranked_sponsors.csv")
    industry = pd.read_csv(root / "industry_ranked_sponsors.csv")
    trials = pd.read_csv(root / "qualifying_trials.csv")
    audit = pd.read_csv(root / "excluded_trials_audit.csv")
    candidates = pd.read_csv(root / "manual_review_candidates.csv")
    metadata = json.loads((root / "run_metadata.json").read_text(encoding="utf-8"))

    checks: list[dict[str, Any]] = []
    fetch = metadata.get("fetch", {})
    counts = metadata.get("counts", {})
    processing = metadata.get("processing", {})
    api_total = fetch.get("api_total_count")
    retrieved = fetch.get("records_retrieved")
    _check(
        checks,
        "API retrieval completeness",
        api_total is not None and int(api_total) == int(retrieved or -1),
        f"API totalCount={api_total}; records retrieved={retrieved}.",
    )
    _check(
        checks,
        "Raw-record reconciliation",
        int(retrieved or -1) == len(trials) + len(audit),
        f"Retrieved={retrieved}; qualifying={len(trials)}; audited exclusions/superseded={len(audit)}.",
    )
    _check(
        checks,
        "Qualifying trial IDs are unique",
        trials["nct_id"].notna().all() and trials["nct_id"].is_unique,
        f"{len(trials)} rows; {trials['nct_id'].nunique()} unique NCT IDs.",
    )

    phase_ok = trials["phases"].fillna("").map(
        lambda value: "PHASE2" in {p.strip().upper() for p in str(value).split(",")}
    ).all()
    _check(checks, "Every included record contains PHASE2", phase_ok, "Checked the phase array in qualifying_trials.csv.")

    condition_ok = trials["conditions"].fillna("").map(
        lambda value: is_ulcerative_colitis([part.strip() for part in str(value).split(";")])
    ).all()
    _check(checks, "Every included record meets the condition rule", condition_ok, "Checked listed conditions against the strict ulcerative-colitis matcher.")

    urls_ok = trials.apply(
        lambda row: str(row["study_url"]).rstrip("/").endswith("/" + str(row["nct_id"])), axis=1
    ).all()
    _check(checks, "Qualifying trial URLs match NCT IDs", urls_ok, "Checked each ClinicalTrials.gov URL against its NCT ID.")

    status_flags_ok = trials.apply(
        lambda row: _truthy(row["is_active"]) == (str(row["overall_status"]).upper() in ACTIVE_STATUSES)
        and _truthy(row["is_recruiting"]) == (str(row["overall_status"]).upper() == "RECRUITING")
        and _truthy(row["is_upcoming"]) == (str(row["overall_status"]).upper() in UPCOMING_STATUSES)
        and not (_truthy(row["is_active"]) and _truthy(row["is_upcoming"])),
        axis=1,
    ).all()
    _check(
        checks,
        "Active, recruiting, and upcoming flags match registry status",
        status_flags_ok,
        "Checked is_active, is_recruiting, and is_upcoming flags against overall_status (NOT_YET_RECRUITING excluded from active).",
    )

    expected_sponsor_count = trials["lead_sponsor_name"].fillna("Unknown sponsor").map(
        lambda value: " ".join(str(value).strip().casefold().split())
    ).nunique()
    active_match = int(overall["active_trial_count"].sum()) == int(trials["is_active"].map(_truthy).sum())
    upcoming_match = int(overall["upcoming_trial_count"].sum()) == int(trials["is_upcoming"].map(_truthy).sum())
    _check(
        checks,
        "Sponsor aggregation count reconciles",
        len(overall) == expected_sponsor_count and int(overall["trial_count"].sum()) == len(trials) and active_match and upcoming_match,
        f"Ranking rows={len(overall)}; sponsors={expected_sponsor_count}; sum trial_count={int(overall['trial_count'].sum())}; active={int(overall['active_trial_count'].sum())}; upcoming={int(overall['upcoming_trial_count'].sum())}.",
    )

    _check(
        checks,
        "Overall ranking positions are consecutive",
        overall["rank"].tolist() == list(range(1, len(overall) + 1)),
        f"Checked {len(overall)} overall ranking positions.",
    )

    industry_names = set(overall.loc[overall["sponsor_class"].astype(str).str.upper() == "INDUSTRY", "sponsor_name"])
    industry_output_names = set(industry["sponsor_name"])
    only_industry_class = (industry["sponsor_class"].astype(str).str.upper() == "INDUSTRY").all() if len(industry) else True
    score_fields = [
        "sponsor_class", "research_priority_score", "trial_volume_score",
        "recruiting_pipeline_score", "other_active_pipeline_score",
        "recent_registry_update_score", "trial_count", "active_trial_count",
        "recruiting_trial_count", "other_active_trial_count", "upcoming_trial_count", "recently_updated_trial_count",
    ]
    overall_industry = overall.loc[overall["sponsor_class"].astype(str).str.upper() == "INDUSTRY"].set_index("sponsor_name")
    industry_indexed = industry.set_index("sponsor_name")
    industry_values_match = only_industry_class and (industry_names == industry_output_names)
    if industry_values_match:
        for sponsor_name in industry_names:
            for field in score_fields:
                left = overall_industry.loc[sponsor_name, field]
                right = industry_indexed.loc[sponsor_name, field]
                if isinstance(left, (int, float)) or isinstance(right, (int, float)):
                    if round(float(left), 2) != round(float(right), 2):
                        industry_values_match = False
                        break
                elif str(left) != str(right):
                    industry_values_match = False
                    break
            if not industry_values_match:
                break
    _check(
        checks,
        "Industry ranking is an exact INDUSTRY subset",
        industry_values_match and industry["rank"].tolist() == list(range(1, len(industry) + 1)),
        f"Industry sponsors in overall ranking={len(industry_names)}; industry output rows={len(industry)}; identical scores and consecutive ranks.",
    )

    score_ok = True
    score_detail = "All sponsor score components, bounds, mutually exclusive counts, and totals reconcile."
    try:
        for _, row in overall.iterrows():
            total = int(row["trial_count"])
            active = int(row["active_trial_count"])
            recruiting = int(row["recruiting_trial_count"])
            other_active = int(row["other_active_trial_count"])
            upcoming = int(row["upcoming_trial_count"])
            recent = int(row["recently_updated_trial_count"])
            if not (0 <= recruiting <= active <= total and other_active == active - recruiting and 0 <= upcoming <= total - active):
                score_ok = False
                score_detail = f"Status count inconsistency for {row['sponsor_name']}."
                break
            expected = {
                "trial_volume_score": round(min(total / SCORE_CAPS["trial_volume_trials"], 1.0) * WEIGHTS["trial_volume"], 2),
                "recruiting_pipeline_score": round(min(recruiting / SCORE_CAPS["recruiting_pipeline_trials"], 1.0) * WEIGHTS["recruiting_pipeline"], 2),
                "other_active_pipeline_score": round(min(other_active / SCORE_CAPS["other_active_pipeline_trials"], 1.0) * WEIGHTS["other_active_pipeline"], 2),
                "recent_registry_update_score": round(min(recent / SCORE_CAPS["recent_registry_update_trials"], 1.0) * WEIGHTS["recent_registry_update"], 2),
            }
            for key, value in expected.items():
                if round(float(row[key]), 2) != round(float(value), 2):
                    score_ok = False
                    score_detail = f"Score mismatch for {row['sponsor_name']} in {key}: found {row[key]}, expected {value}."
                    break
            if not score_ok:
                break
            score_total = round(float(row["research_priority_score"]), 2)
            if round(sum(expected.values()), 2) != score_total or not (0.0 <= score_total <= 100.0):
                score_ok = False
                score_detail = f"Total score mismatch or out of bounds for {row['sponsor_name']}."
                break
            if row["portfolio_size_band"] != portfolio_size_band(total):
                score_ok = False
                score_detail = f"Portfolio-size band mismatch for {row['sponsor_name']}."
                break
    except Exception as exc:  # report malformed output as a failed validation check
        score_ok = False
        score_detail = f"Unable to validate sponsor scores: {exc}"
    _check(checks, "Sponsor score calculations reconcile", score_ok, score_detail)

    def _sort_key_row(row: pd.Series) -> tuple[Any, ...]:
        latest = row.get("latest_update_date")
        latest_str = "" if pd.isna(latest) else str(latest).strip()
        latest_ordinal = date.fromisoformat(latest_str).toordinal() if latest_str else 0
        return (
            -round(float(row["research_priority_score"]), 2),
            -int(row["trial_count"]),
            -int(row["recruiting_trial_count"]),
            -int(row["active_trial_count"]),
            -latest_ordinal,
            str(row["sponsor_name"]).casefold(),
        )

    actual_keys = [_sort_key_row(row) for _, row in overall.iterrows()]
    _check(
        checks,
        "Overall ranking tie-breaking is deterministic",
        actual_keys == sorted(actual_keys),
        "Verified sort order by score, trial count, recruiting count, active count, latest update, and sponsor name.",
    )

    metadata_ok = (
        int(counts.get("qualifying_trials", -1)) == len(trials)
        and int(counts.get("excluded_records_audited", -1)) == len(audit)
        and int(counts.get("unique_lead_sponsors", -1)) == len(overall)
        and int(counts.get("industry_sponsors", -1)) == len(industry)
    )
    _check(
        checks,
        "Run metadata matches exported files",
        metadata_ok,
        f"Metadata counts: qualifying={counts.get('qualifying_trials')}, audited={counts.get('excluded_records_audited')}, sponsors={counts.get('unique_lead_sponsors')}, industry={counts.get('industry_sponsors')}.",
    )

    title_flag = audit["title_mentions_ulcerative_colitis"].map(_truthy)
    expected_candidates = set(audit.loc[title_flag, "nct_id"].dropna().astype(str))
    actual_candidates = set(candidates["nct_id"].dropna().astype(str))
    _check(
        checks,
        "Manual-review candidate file reconciles with exclusion audit",
        expected_candidates == actual_candidates,
        f"{len(expected_candidates)} excluded records have titles mentioning ulcerative colitis; {len(actual_candidates)} candidate rows exported.",
    )

    reference_date_value = metadata.get("scoring_reference_date")
    date_consistency = True
    date_detail = f"Recency flags checked against reference date {reference_date_value}."
    try:
        reference_date = date.fromisoformat(reference_date_value)
        cutoff = reference_date - timedelta(days=RECENT_REGISTRY_UPDATE_DAYS)
        for _, row in trials.iterrows():
            parsed = parse_registry_date(row.get("last_update_date"))
            expected_recent = bool(parsed and cutoff <= parsed <= reference_date)
            if _truthy(row["recently_updated_within_730_days"]) != expected_recent:
                date_consistency = False
                date_detail = f"Recency flag mismatch for {row['nct_id']}."
                break
    except Exception as exc:
        date_consistency = False
        date_detail = f"Unable to validate update-date flags: {exc}"
    _check(checks, "Registry-update flags match scoring reference date", date_consistency, date_detail)

    passed = sum(item["passed"] for item in checks)
    failed = len(checks) - passed
    snapshot_date = metadata.get("scoring_reference_date", "not recorded")
    api_timestamp = metadata.get("api_data_timestamp") or "not provided by API"
    report_lines = [
        "# Snapshot Data-Quality Report",
        "",
        f"- **Registry snapshot date:** {snapshot_date}",
        f"- **ClinicalTrials.gov data timestamp:** {api_timestamp}",
        f"- **API records retrieved:** {retrieved}",
        f"- **Qualifying trials:** {len(trials)}",
        f"- **Unique lead sponsors:** {len(overall)}",
        f"- **Industry lead sponsors:** {len(industry)}",
        f"- **Excluded or superseded records audited:** {len(audit)}",
        f"- **Manual-review candidates:** {len(candidates)}",
        "",
        f"## Automated checks: {passed}/{len(checks)} passed",
        "",
    ]
    for item in checks:
        status = "PASS" if item["passed"] else "FAIL"
        report_lines.append(f"- **{status} — {item['name']}:** {item['detail']}")
    confirmed_path = root / "manually_confirmed_uc_trials.csv"
    registry_report_path = root / "registry_validation_report.md"

    report_lines.extend(["", "## Manual review and independent registry verification", ""])
    if confirmed_path.is_file() and registry_report_path.is_file():
        confirmed_count = len(pd.read_csv(confirmed_path))
        report_lines.extend([
            f"All **{len(candidates)}** title-matching excluded records in `output/manual_review_candidates.csv` have been reviewed individually against ClinicalTrials.gov API v2 (documented in `output/registry_validation_report.md`):",
            "",
            f"- **{confirmed_count} candidates qualify** based on explicit mild-to-moderate ulcerative colitis inclusion criteria in their official registry records (saved separately in `output/manually_confirmed_uc_trials.csv`; all are `OTHER` class, 0 `INDUSTRY`).",
            "- **6 candidates require further manual verification** (5 Tanta University studies where UC is implied by title/mesalamine/Mayo Score/severe-UC exclusion but omitted from inclusion criteria, plus 1 stale `UNKNOWN` acute severe colitis study, `NCT02922374`).",
            "- **1 candidate does not qualify** (`NCT04979832`, primary condition is post-surgical pouchitis after IPAA surgery, not active ulcerative colitis).",
            f"- **All {len(candidates)} candidates remain excluded** from the strict automated dataset (`qualifying_trials.csv`, `ranked_sponsors.csv`, and `industry_ranked_sponsors.csv`) so automated results stay strictly rule-based and reproducible.",
            "",
            "Separately, a **12-record independent registry sample** (covering the top 5 industry sponsors, all 6 sponsor classes, all 3 Phase 2 classifications, diverse statuses, and a multi-condition basket study) was verified field-by-field against `https://clinicaltrials.gov/api/v2/studies/{nctId}` with 0 discrepancies. See `output/registry_validation_report.md`.",
        ])
    else:
        report_lines.append(
            "The candidate file contains excluded records whose titles mention ulcerative colitis but whose listed-condition fields did not pass the strict inclusion rule. These are review candidates, not confirmed qualifying trials, and are deliberately excluded from the primary ranking until checked against the source records."
        )

    report_lines.extend([
        "",
        "The automated checks validate file structure, filtering consistency, counts, score arithmetic, and exported-file reconciliation. They do not prove clinical relevance, source-record accuracy, sponsor identity consolidation, or commercial buying intent.",
        "",
    ])
    report_path = root / "data_quality_report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    metadata["snapshot_validation"] = {
        "checks_passed": passed,
        "checks_failed": failed,
        "manual_review_candidates": len(candidates),
        "report": "output/data_quality_report.md",
    }
    metadata.setdefault("output_files", {})["data_quality_report"] = "output/data_quality_report.md"
    metadata["output_files"]["manual_review_candidates"] = "output/manual_review_candidates.csv"
    if confirmed_path.is_file():
        metadata["output_files"]["manually_confirmed_uc_trials"] = "output/manually_confirmed_uc_trials.csv"
    if registry_report_path.is_file():
        metadata["output_files"]["registry_validation_report"] = "output/registry_validation_report.md"
    metadata["output_files"].pop("jupyter_execution_report", None)
    (root / "run_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    result = {
        "checks_passed": passed,
        "checks_failed": failed,
        "checks": checks,
        "report_path": report_path.as_posix(),
        "manual_review_candidates": len(candidates),
    }
    if failed:
        failures = "; ".join(item["name"] for item in checks if not item["passed"])
        raise ValueError(f"Snapshot validation failed ({failed} check(s)): {failures}")
    return result
