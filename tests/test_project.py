from datetime import date
import json
from pathlib import Path

import pandas as pd
import pytest

from src.api_client import fetch_all_studies
from src.data_processor import (
    aggregate_by_sponsor,
    classify_phase,
    is_ulcerative_colitis,
    parse_registry_date,
    process_studies,
    title_mentions_ulcerative_colitis,
)
from src.exporter import build_commercial_summary, write_outputs
from src.ranking import rank_industry_sponsors, rank_sponsors, score_sponsor
from src.snapshot_validation import validate_snapshot_files


def test_condition_variants_and_reject_unrelated():
    assert is_ulcerative_colitis(["Ulcerative Colitis"])
    assert is_ulcerative_colitis(["Colitis, Ulcerative"])
    assert not is_ulcerative_colitis(["Crohn Disease"])
    assert not is_ulcerative_colitis(["Colitis"])
    assert not is_ulcerative_colitis(["Non-ulcerative colitis"])
    assert not is_ulcerative_colitis([])


def test_title_match_is_audit_only_and_handles_both_word_orders():
    assert title_mentions_ulcerative_colitis("A study in ulcerative colitis")
    assert title_mentions_ulcerative_colitis("Colitis, Ulcerative: a clinical study")
    assert not title_mentions_ulcerative_colitis("A study in Crohn disease")


def test_phase_classification():
    assert classify_phase(["PHASE2"]) == "Phase 2 only"
    assert classify_phase(["PHASE1", "PHASE2"]) == "Combined Phase 1/2"
    assert classify_phase(["PHASE2", "PHASE3"]) == "Combined Phase 2/3"


def test_date_parsing_and_invalid_values():
    assert parse_registry_date("2025-03-15") == date(2025, 3, 15)
    assert parse_registry_date("2025-03") == date(2025, 3, 1)
    assert parse_registry_date("2025") == date(2025, 1, 1)
    assert parse_registry_date("2025-13-40") is None
    assert parse_registry_date("not-a-date") is None
    assert parse_registry_date(None) is None


def test_process_filters_and_creates_rejection_audit(make_study):
    studies = [
        make_study("NCT00000001"),
        make_study(
            "NCT00000002",
            conditions=["Inflammatory Bowel Diseases"],
            title="A clinical study in ulcerative colitis",
        ),
        make_study("NCT00000003", phases=["PHASE3"]),
        make_study(None),
    ]
    trials, audit, stats = process_studies(studies)
    assert len(trials) == 1
    assert len(audit) == 3
    assert stats["rejected_condition"] == 1
    assert stats["rejected_phase"] == 1
    assert stats["rejected_missing_nct_id"] == 1
    reasons = {row["rejection_reason"] for row in audit}
    assert "Listed conditions do not explicitly identify ulcerative colitis." in reasons
    excluded_by_condition = next(row for row in audit if row["nct_id"] == "NCT00000002")
    assert excluded_by_condition["title_mentions_ulcerative_colitis"] is True
    assert stats["audited_titles_mention_ulcerative_colitis"] == 1


def test_validate_before_dedup_and_keep_newest_qualifying_record(make_study):
    # An early non-qualifying record must not suppress a later qualifying record.
    invalid_first = make_study("NCT00000010", conditions=["Crohn Disease"], update="2025-01-01")
    valid_later = make_study("NCT00000010", update="2026-12-01", title="Valid later version")
    older_valid = make_study("NCT00000011", update="2025-01-01", title="Older version")
    newer_valid = make_study("NCT00000011", update="2026-12-02", title="Newer version")

    trials, audit, stats = process_studies([invalid_first, valid_later, older_valid, newer_valid])
    by_id = {trial["nct_id"]: trial for trial in trials}
    assert set(by_id) == {"NCT00000010", "NCT00000011"}
    assert by_id["NCT00000010"]["brief_title"] == "Valid later version"
    assert by_id["NCT00000011"]["brief_title"] == "Newer version"
    assert stats["rejected_condition"] == 1
    assert stats["duplicates_removed"] == 1
    assert stats["duplicate_records_replaced_by_newer_update"] == 1
    assert len(audit) == 2


def test_recent_registry_update_is_freshness_not_trial_progress(make_study):
    today = date(2026, 12, 16)
    recent = make_study("NCT00000020", update="2026-12-01")
    old = make_study("NCT00000021", update="2022-01-01", sponsor="Old Pharma")
    invalid = make_study("NCT00000022", update="not-a-date", sponsor="Unknown Date Pharma")
    future = make_study("NCT00000023", update="2027-01-01", sponsor="Future Date Pharma")

    trials, _, stats = process_studies([recent, old, invalid, future], today=today)
    by_id = {t["nct_id"]: t for t in trials}
    assert by_id["NCT00000020"]["recently_updated_within_730_days"] is True
    assert by_id["NCT00000021"]["recently_updated_within_730_days"] is False
    assert by_id["NCT00000022"]["has_valid_update_date"] is False
    assert by_id["NCT00000023"]["future_update_date"] is True
    assert by_id["NCT00000023"]["recently_updated_within_730_days"] is False
    assert stats["trials_with_valid_update_date"] == 3
    assert stats["trials_with_missing_or_invalid_update_date"] == 1
    assert stats["trials_with_future_update_date"] == 1


def test_aggregation_and_ranking_explanations_and_industry_view(make_study):
    trials_raw = [
        make_study("NCT00000031", sponsor="Example Pharma", status="RECRUITING"),
        make_study("NCT00000032", sponsor="Example Pharma", status="ACTIVE_NOT_RECRUITING", phases=["PHASE1", "PHASE2"]),
        make_study("NCT00000033", sponsor="University", sponsor_class="OTHER"),
    ]
    trials, _, _ = process_studies(trials_raw)
    aggregates = aggregate_by_sponsor(trials)
    overall = rank_sponsors(aggregates)
    industry = rank_industry_sponsors(aggregates)

    assert len(overall) == 2
    assert len(industry) == 1
    assert industry[0]["rank"] == 1
    assert industry[0]["sponsor_name"] == "Example Pharma"
    assert industry[0]["other_active_trial_count"] == 1
    # 2/10*30 (6.0) + 1/4*35 (8.75) + 1/4*25 (6.25) + 2/5*10 (4.0) = 25.0
    assert industry[0]["research_priority_score"] == 25.0
    assert industry[0]["portfolio_size_band"] == "Small (1–2 trials)"
    assert industry[0]["recruiting_pipeline_score"] == 8.75
    assert industry[0]["other_active_pipeline_score"] == 6.25
    assert industry[0]["combined_phase_1_2_count"] == 1
    assert trials[0]["study_start_date"] == "2024-01-01"
    assert "1 Phase 2-only" in industry[0]["ranking_reason"]
    assert "1 recruiting, 1 other active" in industry[0]["ranking_reason"]
    assert "record freshness" in industry[0]["ranking_reason"]
    assert "do not establish purchasing intent" in industry[0]["ranking_reason"]
    # Same formula applied to both rankings (no flat INDUSTRY bonus).
    uni = next(x for x in overall if x["sponsor_name"] == "University")
    ind_in_overall = next(x for x in overall if x["sponsor_name"] == "Example Pharma")
    assert uni["research_priority_score"] == 13.75  # 3.0 + 8.75 + 0 + 2.0
    assert ind_in_overall["research_priority_score"] == industry[0]["research_priority_score"]


def test_ranking_handles_ties_deterministically(make_study):
    today = date.today().isoformat()
    raw = [
        make_study("NCT00000041", sponsor="Zulu Pharma", update=today),
        make_study("NCT00000042", sponsor="Alpha Pharma", update=today),
    ]
    trials, _, _ = process_studies(raw)
    ranked = rank_sponsors(aggregate_by_sponsor(trials))
    assert [x["sponsor_name"] for x in ranked] == ["Alpha Pharma", "Zulu Pharma"]
    assert [x["rank"] for x in ranked] == [1, 2]


def test_pagination_uses_next_page_token_and_checks_all_records():
    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload
        def raise_for_status(self):
            pass
        def json(self):
            return self.payload

    class FakeSession:
        def __init__(self):
            self.calls = []
        def get(self, url, params, timeout):
            self.calls.append(dict(params))
            if len(self.calls) == 1:
                return FakeResponse({"totalCount": 2, "studies": [{"id": 1}], "nextPageToken": "next"})
            return FakeResponse({"studies": [{"id": 2}]})

    session = FakeSession()
    studies, metadata = fetch_all_studies(session=session, page_size=1)
    assert len(studies) == 2
    assert metadata["pages_retrieved"] == 2
    assert session.calls[1]["pageToken"] == "next"
    assert session.calls[0]["query.cond"] == session.calls[1]["query.cond"]


def test_pagination_raises_on_incomplete_retrieval():
    class FakeResponse:
        def raise_for_status(self):
            pass
        def json(self):
            return {"totalCount": 3, "studies": [{"id": 1}]}

    class FakeSession:
        def get(self, *args, **kwargs):
            return FakeResponse()

    with pytest.raises(RuntimeError, match="Incomplete API retrieval"):
        fetch_all_studies(session=FakeSession(), page_size=10)


def test_pagination_raises_on_repeated_token_and_non_dict_payload():
    class RepeatedTokenSession:
        def get(self, *args, **kwargs):
            class R:
                def raise_for_status(self): pass
                def json(self): return {"totalCount": 2, "studies": [{"id": 1}], "nextPageToken": "loop"}
            return R()

    with pytest.raises(RuntimeError, match="repeated page token"):
        fetch_all_studies(session=RepeatedTokenSession(), page_size=1)

    class BadPayloadSession:
        def get(self, *args, **kwargs):
            class R:
                def raise_for_status(self): pass
                def json(self): return ["not", "an", "object"]
            return R()

    with pytest.raises(ValueError, match="not an object"):
        fetch_all_studies(session=BadPayloadSession(), page_size=1)


def test_malformed_records_and_whitespace_fields_handled_safely(make_study):
    bad_studies = [
        None,
        "not-a-dict",
        {"protocolSection": {"identificationModule": {"nctId": "   "}}},
        {"protocolSection": {
            "identificationModule": {"nctId": "nct00000099"},
            "conditionsModule": {"conditions": "Ulcerative Colitis"},  # wrong type (str not list)
            "designModule": {"phases": ["PHASE2"]},
        }},
        make_study("  nct00000100 ", sponsor="   ", sponsor_class="  "),
    ]
    trials, audit, stats = process_studies(bad_studies)
    assert len(trials) == 1
    assert trials[0]["nct_id"] == "NCT00000100"
    assert trials[0]["lead_sponsor_name"] == "Unknown sponsor"
    assert trials[0]["lead_sponsor_class"] == "UNKNOWN"
    assert stats["rejected_missing_nct_id"] == 3
    assert stats["rejected_condition"] == 1
    assert len(audit) == 4


def test_pagination_raises_on_unexpected_extra_records():
    class ExtraSession:
        def get(self, *args, **kwargs):
            class R:
                def raise_for_status(self): pass
                def json(self): return {"totalCount": 1, "studies": [{"id": 1}, {"id": 2}]}
            return R()

    with pytest.raises(RuntimeError, match="Incomplete API retrieval"):
        fetch_all_studies(session=ExtraSession(), page_size=10)


@pytest.mark.parametrize("payload", [
    {"studies": []},
    {"totalCount": None, "studies": []},
    {"totalCount": -1, "studies": []},
    {"totalCount": "1", "studies": [{"id": 1}]},
    {"totalCount": True, "studies": [{"id": 1}]},
    {"totalCount": False, "studies": []},
])
def test_fetch_rejects_invalid_total_count(payload):
    class BadTotalSession:
        def get(self, *args, **kwargs):
            class R:
                def raise_for_status(self): pass
                def json(self): return payload
            return R()

    with pytest.raises(ValueError, match="non-negative integer"):
        fetch_all_studies(session=BadTotalSession(), page_size=10)


def test_future_date_does_not_gain_recent_points(make_study):
    trials, _, _ = process_studies([
        make_study("NCT00000051", update="2027-01-01")
    ], today=date(2026, 12, 16))
    sponsor = aggregate_by_sponsor(trials)[0]
    ranked = rank_sponsors([sponsor])[0]
    assert ranked["recent_registry_update_score"] == 0.0


def test_commercial_summary_is_evidence_backed(make_study):
    trials, _, _ = process_studies([
        make_study("NCT00000061", sponsor="Small Bio", status="RECRUITING")
    ])
    ranked = rank_industry_sponsors(aggregate_by_sponsor(trials))
    summary = build_commercial_summary(ranked)
    assert "Small Bio" in summary
    assert "NCT00000061" in summary
    assert "does **not** establish purchasing intent" in summary
    assert "Largest qualifying trial portfolios" in summary
    assert "A. Registry facts" in summary
    assert "B. Derived metrics" in summary
    assert "C. Commercial hypotheses" in summary


def test_write_outputs_creates_expected_outputs(tmp_path, make_study):
    raw = [
        make_study("NCT00000071", sponsor="Example Pharma"),
        make_study("NCT00000072", conditions=["Inflammatory Bowel Diseases"], sponsor="Excluded Pharma", title="Ulcerative colitis research study"),
    ]
    trials, excluded, stats = process_studies(raw)
    aggregates = aggregate_by_sponsor(trials)
    overall = rank_sponsors(aggregates)
    industry = rank_industry_sponsors(aggregates)
    paths = write_outputs(
        trials=trials,
        excluded_trials=excluded,
        ranked_sponsors=overall,
        industry_ranked_sponsors=industry,
        run_metadata={"counts": {"qualifying_trials": len(trials)}, "processing": stats},
        output_dir=tmp_path / "output",
    )
    assert set(paths) == {
        "ranked_sponsors", "industry_ranked_sponsors", "qualifying_trials",
        "excluded_trials_audit", "manual_review_candidates", "commercial_summary", "run_metadata",
    }
    for path in paths.values():
        assert (tmp_path / "output" / PathLikeName(path)).exists()
    excluded_df = pd.read_csv(paths["excluded_trials_audit"])
    assert excluded_df.loc[0, "nct_id"] == "NCT00000072"
    assert "title_mentions_ulcerative_colitis" in excluded_df.columns
    review_df = pd.read_csv(paths["manual_review_candidates"])
    assert review_df.loc[0, "nct_id"] == "NCT00000072"
    assert "not included in the primary results" in review_df.loc[0, "review_note"]
    summary = (tmp_path / "output" / "commercial_summary.md").read_text()
    assert "NCT00000071" in summary
    metadata = json.loads((tmp_path / "output" / "run_metadata.json").read_text())
    assert metadata["counts"]["qualifying_trials"] == 1


def PathLikeName(path: str) -> str:
    return Path(path).name


def test_research_priority_score_non_overlapping_and_capped():
    one_trial = score_sponsor({
        "sponsor_name": "Small Bio",
        "sponsor_class": "INDUSTRY",
        "trial_count": 1,
        "active_trial_count": 1,
        "recruiting_trial_count": 1,
        "other_active_trial_count": 0,
        "recently_updated_trial_count": 1,
        "latest_update_date": "2026-12-01",
    })
    larger_portfolio = score_sponsor({
        "sponsor_name": "Large Pharma",
        "sponsor_class": "INDUSTRY",
        "trial_count": 10,
        "active_trial_count": 8,
        "recruiting_trial_count": 4,
        "other_active_trial_count": 4,
        "recently_updated_trial_count": 5,
        "latest_update_date": "2026-12-01",
    })
    academic_identical = score_sponsor({
        "sponsor_name": "Academic Center",
        "sponsor_class": "OTHER",
        "trial_count": 1,
        "active_trial_count": 1,
        "recruiting_trial_count": 1,
        "other_active_trial_count": 0,
        "recently_updated_trial_count": 1,
        "latest_update_date": "2026-12-01",
    })
    # 1/10*30 (3.0) + 1/4*35 (8.75) + 0 + 1/5*10 (2.0) = 13.75
    assert one_trial["research_priority_score"] == 13.75
    assert academic_identical["research_priority_score"] == one_trial["research_priority_score"]
    assert larger_portfolio["research_priority_score"] == 100.0
    assert larger_portfolio["trial_volume_score"] == 30.0
    assert larger_portfolio["recruiting_pipeline_score"] == 35.0
    assert larger_portfolio["other_active_pipeline_score"] == 25.0
    assert larger_portfolio["recent_registry_update_score"] == 10.0


def test_score_rejects_inconsistent_pipeline_counts():
    with pytest.raises(ValueError, match="recruiting <= active <= total"):
        score_sponsor({
            "sponsor_name": "Invalid Pharma",
            "sponsor_class": "INDUSTRY",
            "trial_count": 2,
            "active_trial_count": 1,
            "recruiting_trial_count": 2,
            "recently_updated_trial_count": 1,
            "latest_update_date": "2026-12-01",
        })
    with pytest.raises(ValueError, match="other_active_trial_count"):
        score_sponsor({
            "sponsor_name": "Invalid Pharma",
            "sponsor_class": "INDUSTRY",
            "trial_count": 3,
            "active_trial_count": 2,
            "recruiting_trial_count": 1,
            "other_active_trial_count": 2,
            "recently_updated_trial_count": 1,
            "latest_update_date": "2026-12-01",
        })
    with pytest.raises(ValueError, match="upcoming_trial_count"):
        score_sponsor({
            "sponsor_name": "Invalid Pharma",
            "sponsor_class": "INDUSTRY",
            "trial_count": 2,
            "active_trial_count": 2,
            "recruiting_trial_count": 1,
            "other_active_trial_count": 1,
            "upcoming_trial_count": 1,
            "recently_updated_trial_count": 1,
            "latest_update_date": "2026-12-01",
        })


@pytest.mark.parametrize("status,exp_active,exp_recruiting,exp_upcoming", [
    ("RECRUITING", True, True, False),
    ("ENROLLING_BY_INVITATION", True, False, False),
    ("ACTIVE_NOT_RECRUITING", True, False, False),
    ("NOT_YET_RECRUITING", False, False, True),
    ("COMPLETED", False, False, False),
    ("TERMINATED", False, False, False),
    ("WITHDRAWN", False, False, False),
    ("SUSPENDED", False, False, False),
    ("UNKNOWN", False, False, False),
])
def test_status_classification_separates_active_and_upcoming(
    make_study, status, exp_active, exp_recruiting, exp_upcoming
):
    trials, _, _ = process_studies([make_study("NCT00000201", status=status)])
    t = trials[0]
    assert t["is_active"] is exp_active
    assert t["is_recruiting"] is exp_recruiting
    assert t["is_upcoming"] is exp_upcoming
    assert not (t["is_active"] and t["is_upcoming"])


def test_upcoming_trials_excluded_from_active_counts_and_score(make_study):
    today = date.today().isoformat()
    raw = [
        make_study("NCT00000210", sponsor="Mixed Bio", status="RECRUITING", update=today),
        make_study("NCT00000211", sponsor="Mixed Bio", status="ENROLLING_BY_INVITATION", update=today),
        make_study("NCT00000212", sponsor="Mixed Bio", status="ACTIVE_NOT_RECRUITING", update=today),
        make_study("NCT00000213", sponsor="Mixed Bio", status="NOT_YET_RECRUITING", update=today),
        make_study("NCT00000214", sponsor="Mixed Bio", status="COMPLETED", update=today),
    ]
    trials, _, _ = process_studies(raw)
    ranked = rank_sponsors(aggregate_by_sponsor(trials))[0]
    assert ranked["trial_count"] == 5
    assert ranked["active_trial_count"] == 3
    assert ranked["recruiting_trial_count"] == 1
    assert ranked["other_active_trial_count"] == 2
    assert ranked["upcoming_trial_count"] == 1
    # 5/10*30 (15.0) + 1/4*35 (8.75) + 2/4*25 (12.5) + 5/5*10 (10.0) = 46.25 (NOT 3/4*25!)
    assert ranked["other_active_pipeline_score"] == 12.5
    assert ranked["research_priority_score"] == 46.25
    assert "3 active (1 recruiting, 2 other active), 1 upcoming (not yet recruiting)" in ranked["ranking_reason"]


def test_phase_classification_other_combined():
    assert classify_phase(["PHASE2", "PHASE4"]) == "Other combined Phase 2 study (Phase 2 + Phase 4)"
    assert classify_phase(["PHASE1", "PHASE2", "PHASE3"]) == "Other combined Phase 2 study (Phase 1 + Phase 2 + Phase 3)"


def test_snapshot_validator_checks_exported_outputs(tmp_path, make_study):
    raw = [
        make_study("NCT00000081", sponsor="Example Pharma", status="RECRUITING"),
        make_study(
            "NCT00000082",
            conditions=["Inflammatory Bowel Diseases"],
            sponsor="Review Pharma",
            title="Ulcerative colitis study requiring manual review",
        ),
    ]
    trials, excluded, stats = process_studies(raw)
    aggregates = aggregate_by_sponsor(trials)
    overall = rank_sponsors(aggregates)
    industry = rank_industry_sponsors(aggregates)
    write_outputs(
        trials=trials,
        excluded_trials=excluded,
        ranked_sponsors=overall,
        industry_ranked_sponsors=industry,
        run_metadata={
            "scoring_reference_date": date.today().isoformat(),
            "api_data_timestamp": "test-fixture",
            "fetch": {"api_total_count": 2, "records_retrieved": 2},
            "processing": stats,
            "counts": {
                "qualifying_trials": 1,
                "excluded_records_audited": 1,
                "unique_lead_sponsors": 1,
                "industry_sponsors": 1,
            },
        },
        output_dir=tmp_path / "output",
    )
    result = validate_snapshot_files(tmp_path / "output")
    assert result["checks_failed"] == 0
    assert result["manual_review_candidates"] == 1
    assert (tmp_path / "output" / "data_quality_report.md").is_file()
