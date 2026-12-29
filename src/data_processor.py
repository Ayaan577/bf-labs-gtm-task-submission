from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from .config import ACTIVE_STATUSES, RECENT_REGISTRY_UPDATE_DAYS, UPCOMING_STATUSES


def parse_registry_date(value: str | None) -> date | None:
    """Parse ClinicalTrials.gov date values (YYYY-MM-DD, YYYY-MM, or YYYY).

    Incomplete dates are interpreted conservatively as the first day of the
    reported month/year. Invalid or unknown dates return None.
    """
    if not value:
        return None
    value = str(value).strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value)
        if re.fullmatch(r"\d{4}-\d{2}", value):
            year, month = map(int, value.split("-"))
            return date(year, month, 1)
        if re.fullmatch(r"\d{4}", value):
            return date(int(value), 1, 1)
    except ValueError:
        return None
    return None


def _normalise_condition(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


_UC_PATTERN = re.compile(r"\b(?:ulcerative colitis|colitis ulcerative)\b")
_NON_UC_PATTERN = re.compile(r"\bnon ulcerative colitis\b")


def _matches_ulcerative_colitis(text: str) -> bool:
    normalised = _normalise_condition(text)
    return bool(_UC_PATTERN.search(normalised)) and not bool(_NON_UC_PATTERN.search(normalised))


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def is_ulcerative_colitis(conditions: list[str] | None) -> bool:
    """Require a listed condition to explicitly name ulcerative colitis.

    The word-order variation 'Colitis, Ulcerative' is supported. Trial titles
    and descriptions are deliberately not used for qualification.
    """
    return any(_matches_ulcerative_colitis(str(condition)) for condition in _as_list(conditions))


def classify_phase(phases: list[str] | None) -> str:
    """Classify the phase combination for records whose phases include PHASE2."""
    phase_set = {str(p).upper().strip() for p in (phases or []) if p}
    if phase_set == {"PHASE2"}:
        return "Phase 2 only"
    if phase_set == {"PHASE1", "PHASE2"}:
        return "Combined Phase 1/2"
    if phase_set == {"PHASE2", "PHASE3"}:
        return "Combined Phase 2/3"

    labels = {
        "EARLY_PHASE1": "Early Phase 1",
        "PHASE1": "Phase 1",
        "PHASE2": "Phase 2",
        "PHASE3": "Phase 3",
        "PHASE4": "Phase 4",
    }
    readable = " + ".join(sorted(labels.get(p, p) for p in phase_set))
    return f"Other combined Phase 2 study ({readable})"


def _study_sections(study: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    if not isinstance(study, dict):
        return {}, {}, {}, {}, {}
    protocol = study.get("protocolSection")
    if not isinstance(protocol, dict):
        protocol = {}
    return tuple(
        protocol.get(key) if isinstance(protocol.get(key), dict) else {}
        for key in (
            "identificationModule",
            "conditionsModule",
            "designModule",
            "sponsorCollaboratorsModule",
            "statusModule",
        )
    )


def _last_update_value(status_module: dict[str, Any]) -> str:
    """Read the API v2 DateStruct field; support no legacy fallback silently."""
    struct = status_module.get("lastUpdatePostDateStruct")
    return str(struct.get("date") or "") if isinstance(struct, dict) else ""


def _date_struct_value(status_module: dict[str, Any], key: str) -> str:
    struct = status_module.get(key)
    return str(struct.get("date") or "") if isinstance(struct, dict) else ""


def title_mentions_ulcerative_colitis(title: str | None) -> bool:
    """Flag titles that mention ulcerative colitis without qualifying the record.

    This is an audit aid only. Titles never override the strict listed-condition
    rule used to include a study in the primary analysis.
    """
    return _matches_ulcerative_colitis(title or "")


def _audit_row(study: Any, reason: str) -> dict[str, Any]:
    identification, conditions_module, design_module, sponsor_module, status_module = _study_sections(study)
    nct_id = str(identification.get("nctId") or "").strip().upper()
    lead_sponsor = sponsor_module.get("leadSponsor") if isinstance(sponsor_module.get("leadSponsor"), dict) else {}
    conditions = _as_list(conditions_module.get("conditions"))
    phases = _as_list(design_module.get("phases"))
    last_update = _last_update_value(status_module)
    title = identification.get("briefTitle") or identification.get("officialTitle") or "Untitled study"
    return {
        "nct_id": nct_id,
        "brief_title": title,
        "title_mentions_ulcerative_colitis": title_mentions_ulcerative_colitis(title),
        "study_url": f"https://clinicaltrials.gov/study/{nct_id}" if nct_id else "",
        "listed_conditions": "; ".join(str(c) for c in conditions),
        "phases": ", ".join(str(p) for p in phases),
        "lead_sponsor_name": str(lead_sponsor.get("name") or "").strip() or "Unknown sponsor",
        "lead_sponsor_class": str(lead_sponsor.get("class") or "").strip().upper() or "UNKNOWN",
        "overall_status": str(status_module.get("overallStatus") or "").strip().upper() or "UNKNOWN",
        "last_update_posted_date": last_update,
        "rejection_reason": reason,
    }


def parse_study(study: dict[str, Any], today: date | None = None) -> dict[str, Any] | None:
    """Flatten a qualifying raw API study into a consistent record."""
    identification, conditions_module, design_module, sponsor_module, status_module = _study_sections(study)
    nct_id = str(identification.get("nctId") or "").strip().upper()
    if not nct_id:
        return None

    conditions = _as_list(conditions_module.get("conditions"))
    if not is_ulcerative_colitis(conditions):
        return None

    phases = _as_list(design_module.get("phases"))
    normalised_phases = [str(phase).upper().strip() for phase in phases if phase]
    if "PHASE2" not in normalised_phases:
        return None

    lead_sponsor = sponsor_module.get("leadSponsor") if isinstance(sponsor_module.get("leadSponsor"), dict) else {}
    sponsor_name = str(lead_sponsor.get("name") or "").strip() or "Unknown sponsor"
    sponsor_class = str(lead_sponsor.get("class") or "").strip().upper() or "UNKNOWN"

    last_update = _last_update_value(status_module)
    last_update_date = parse_registry_date(last_update)
    reference_date = today or date.today()
    cutoff = reference_date - timedelta(days=RECENT_REGISTRY_UPDATE_DAYS)
    recently_updated = bool(
        last_update_date and cutoff <= last_update_date <= reference_date
    )
    is_future_update = bool(last_update_date and last_update_date > reference_date)

    overall_status = str(status_module.get("overallStatus") or "").strip().upper() or "UNKNOWN"
    phase_classification = classify_phase(normalised_phases)

    return {
        "nct_id": nct_id,
        "brief_title": identification.get("briefTitle") or identification.get("officialTitle") or "Untitled study",
        "study_url": f"https://clinicaltrials.gov/study/{nct_id}",
        "conditions": "; ".join(str(c) for c in conditions),
        "phases": ", ".join(normalised_phases),
        "phase_classification": phase_classification,
        "is_combined_phase": phase_classification != "Phase 2 only",
        "lead_sponsor_name": sponsor_name,
        "lead_sponsor_class": sponsor_class,
        "overall_status": overall_status,
        "is_active": overall_status in ACTIVE_STATUSES,
        "is_recruiting": overall_status == "RECRUITING",
        "is_upcoming": overall_status in UPCOMING_STATUSES,
        "last_update_posted_date": last_update,
        "last_update_date": last_update_date.isoformat() if last_update_date else "",
        "has_valid_update_date": last_update_date is not None,
        "recently_updated_within_730_days": recently_updated,
        "future_update_date": is_future_update,
        # API v2 uses startDateStruct (not legacy studyStartDateStruct).
        "study_start_date": _date_struct_value(status_module, "startDateStruct"),
        "primary_completion_date": _date_struct_value(status_module, "primaryCompletionDateStruct"),
    }


def _record_update_date(record: dict[str, Any]) -> date | None:
    return parse_registry_date(record.get("last_update_date") or record.get("last_update_posted_date"))


def process_studies(
    studies: list[dict[str, Any]],
    today: date | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """Validate, audit exclusions, and deduplicate qualifying NCT records.

    Validation occurs before deduplication. If duplicate qualifying NCT records
    are present, retain the record with the newest valid registry update date;
    ties retain the first record. This avoids an early non-qualifying duplicate
    suppressing a later qualifying record.
    """
    audit: list[dict[str, Any]] = []
    candidates: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    stats = {
        "records_received": len(studies),
        "rejected_missing_nct_id": 0,
        "rejected_condition": 0,
        "rejected_phase": 0,
        "duplicates_removed": 0,
        "duplicate_records_replaced_by_newer_update": 0,
        "qualifying_trials": 0,
        "trials_with_valid_update_date": 0,
        "trials_with_missing_or_invalid_update_date": 0,
        "trials_with_future_update_date": 0,
        "recent_registry_updates_within_730_days": 0,
        "audited_titles_mention_ulcerative_colitis": 0,
    }

    for study in studies:
        identification, conditions_module, design_module, _, _ = _study_sections(study)
        nct_id = str(identification.get("nctId") or "").strip().upper()

        if not nct_id:
            stats["rejected_missing_nct_id"] += 1
            audit.append(_audit_row(study, "Missing NCT ID."))
            continue

        conditions = _as_list(conditions_module.get("conditions"))
        if not is_ulcerative_colitis(conditions):
            stats["rejected_condition"] += 1
            audit.append(_audit_row(
                study,
                "Listed conditions do not explicitly identify ulcerative colitis.",
            ))
            continue

        phases = _as_list(design_module.get("phases"))
        phase_set = {str(p).upper().strip() for p in phases if p}
        if "PHASE2" not in phase_set:
            stats["rejected_phase"] += 1
            audit.append(_audit_row(study, "Study phase array does not contain PHASE2."))
            continue

        parsed = parse_study(study, today=today)
        if parsed is None:
            # Defensive fallback; normal validation above should explain any rejection.
            audit.append(_audit_row(study, "Record could not be parsed after validation."))
            continue

        existing_entry = candidates.get(nct_id)
        if existing_entry is None:
            candidates[nct_id] = (parsed, study)
            continue

        stats["duplicates_removed"] += 1
        existing_parsed, existing_raw = existing_entry
        existing_date = _record_update_date(existing_parsed)
        candidate_date = _record_update_date(parsed)
        if candidate_date and (existing_date is None or candidate_date > existing_date):
            audit.append(_audit_row(
                existing_raw,
                "Duplicate NCT ID; this older qualifying record was superseded by a record with a newer registry update date.",
            ))
            candidates[nct_id] = (parsed, study)
            stats["duplicate_records_replaced_by_newer_update"] += 1
        else:
            audit.append(_audit_row(
                study,
                "Duplicate NCT ID; another qualifying record was retained (newer update date or first-record tie-break).",
            ))

    qualifying = [entry[0] for entry in candidates.values()]
    stats["qualifying_trials"] = len(qualifying)
    stats["trials_with_valid_update_date"] = sum(t["has_valid_update_date"] for t in qualifying)
    stats["trials_with_missing_or_invalid_update_date"] = len(qualifying) - stats["trials_with_valid_update_date"]
    stats["trials_with_future_update_date"] = sum(t["future_update_date"] for t in qualifying)
    stats["recent_registry_updates_within_730_days"] = sum(
        t["recently_updated_within_730_days"] for t in qualifying
    )
    stats["audited_titles_mention_ulcerative_colitis"] = sum(
        bool(row["title_mentions_ulcerative_colitis"]) for row in audit
    )
    return qualifying, audit, stats


def aggregate_by_sponsor(trials: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate qualifying trial metrics by conservatively normalised sponsor."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    display_names: dict[str, str] = {}

    for trial in trials:
        sponsor = (trial.get("lead_sponsor_name") or "Unknown sponsor").strip()
        key = " ".join(sponsor.casefold().split())
        groups[key].append(trial)
        display_names.setdefault(key, sponsor)

    aggregates: list[dict[str, Any]] = []
    for key, sponsor_trials in groups.items():
        classes = {str(t.get("lead_sponsor_class") or "UNKNOWN").upper() for t in sponsor_trials}
        sponsor_class = next(iter(classes)) if len(classes) == 1 else "MIXED"
        update_dates = [_record_update_date(t) for t in sponsor_trials]
        valid_dates = [d for d in update_dates if d is not None]
        latest_update = max(valid_dates).isoformat() if valid_dates else ""
        trial_count = len(sponsor_trials)
        active_count = sum(bool(t.get("is_active")) for t in sponsor_trials)
        recent_count = sum(bool(t.get("recently_updated_within_730_days")) for t in sponsor_trials)
        recruiting_count = sum(bool(t.get("is_recruiting")) for t in sponsor_trials)
        other_active_count = active_count - recruiting_count
        upcoming_count = sum(bool(t.get("is_upcoming")) for t in sponsor_trials)
        phase2_only_count = sum(t["phase_classification"] == "Phase 2 only" for t in sponsor_trials)
        phase12_count = sum(t["phase_classification"] == "Combined Phase 1/2" for t in sponsor_trials)
        phase23_count = sum(t["phase_classification"] == "Combined Phase 2/3" for t in sponsor_trials)
        other_combined_count = sum(
            t["phase_classification"].startswith("Other combined Phase 2 study")
            for t in sponsor_trials
        )

        aggregates.append({
            "sponsor_name": display_names[key],
            "sponsor_class": sponsor_class,
            "trial_count": trial_count,
            "active_trial_count": active_count,
            "recruiting_trial_count": recruiting_count,
            "other_active_trial_count": other_active_count,
            "upcoming_trial_count": upcoming_count,
            "recently_updated_trial_count": recent_count,
            "latest_update_date": latest_update,
            "nct_ids": "; ".join(sorted(t["nct_id"] for t in sponsor_trials)),
            "phase_2_only_count": phase2_only_count,
            "combined_phase_1_2_count": phase12_count,
            "combined_phase_2_3_count": phase23_count,
            "other_combined_phase_count": other_combined_count,
        })

    return aggregates
