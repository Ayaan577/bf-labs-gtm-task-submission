from datetime import date, timedelta
import json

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
from src.ranking import rank_industry_sponsors, rank_sponsors


def test_condition_variants_and_reject_unrelated():
    assert is_ulcerative_colitis(["Ulcerative Colitis"])
    assert is_ulcerative_colitis(["Colitis, Ulcerative"])
    assert not is_ulcerative_colitis(["Crohn Disease"])
    assert not is_ulcerative_colitis(["Colitis"])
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
    assert industry[0]["commercial_relevance_score"] == 15.0
    assert industry[0]["combined_phase_1_2_count"] == 1
    assert "1 Phase 2-only" in industry[0]["ranking_reason"]
    assert "1 recruiting" in industry[0]["ranking_reason"]
    assert "record freshness" in industry[0]["ranking_reason"]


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
    assert "does not establish purchasing intent" in summary
    assert "largest qualifying trial portfolios" in summary


def test_write_outputs_creates_all_six_outputs(tmp_path, make_study):
    raw = [
        make_study("NCT00000071", sponsor="Example Pharma"),
        make_study("NCT00000072", conditions=["Crohn Disease"], sponsor="Excluded Pharma"),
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
        "excluded_trials_audit", "commercial_summary", "run_metadata",
    }
    for path in paths.values():
        assert (tmp_path / "output" / PathLikeName(path)).exists()
    excluded_df = pd.read_csv(paths["excluded_trials_audit"])
    assert excluded_df.loc[0, "nct_id"] == "NCT00000072"
    assert "title_mentions_ulcerative_colitis" in excluded_df.columns
    summary = (tmp_path / "output" / "commercial_summary.md").read_text()
    assert "NCT00000071" in summary
    metadata = json.loads((tmp_path / "output" / "run_metadata.json").read_text())
    assert metadata["counts"]["qualifying_trials"] == 1


def PathLikeName(path: str) -> str:
    # Keep this helper deliberately simple for cross-platform tests.
    return str(path).split("/")[-1]
