# Clinical Trial Sponsor Intelligence

A reproducible Python pipeline that retrieves Phase 2 ulcerative-colitis trials from the official ClinicalTrials.gov API v2, qualifies and deduplicates records, groups them by lead sponsor, calculates transparent research-priority rankings, and exports CSV and Markdown outputs.

This project supports GTM desk research. It does **not** establish budgets, vendor spend, software stacks, or purchasing intent.

## Business problem

Commercial and account-research teams tracking clinical-stage biopharma sponsors need a current, auditable shortlist of organisations running Phase 2 trials in a target indication—without manually reviewing hundreds of registry pages or mixing academic studies with industry accounts.

## Data source and query

- **Studies endpoint:** `https://clinicaltrials.gov/api/v2/studies` (no API key required)
- **Version endpoint:** `https://clinicaltrials.gov/api/v2/version`
- **API documentation:** <https://clinicaltrials.gov/data-api/api>
- **Query parameters (sent on every page):**
  - `query.cond=ulcerative colitis`
  - `filter.advanced=AREA[Phase]PHASE2`
  - `pageSize=1000`
  - `countTotal=true`
  - `format=json`

The API client requires the first response to include a valid non-negative integer `totalCount`, follows every `nextPageToken`, rejects repeated tokens or malformed payloads, and raises an error if the final retrieved count does not match `totalCount`. Dates use the API v2 struct fields: `lastUpdatePostDateStruct.date`, `startDateStruct.date`, and `primaryCompletionDateStruct.date`.

## Qualification rules

1. **Valid NCT ID:** Missing or blank `nctId` values are rejected and audited.
2. **Strict condition rule:** At least one entry in `conditionsModule.conditions` must explicitly match `ulcerative colitis` or `colitis ulcerative` (word-boundary match, excluding `non ulcerative colitis`). Trial titles never override the listed-condition rule.
   - Excluded records whose titles mention ulcerative colitis are exported to `output/manual_review_candidates.csv` and reviewed individually in `output/registry_validation_report.md`.
3. **Phase rule:** `designModule.phases` must include `PHASE2`. Exact phase-set matching distinguishes:
   - `Phase 2 only` (`PHASE2`)
   - `Combined Phase 1/2` (`PHASE1 + PHASE2`)
   - `Combined Phase 2/3` (`PHASE2 + PHASE3`)
   - `Other combined Phase 2 study (...)` (any other combination including `PHASE2`, such as `PHASE1 + PHASE2 + PHASE3`)
4. **Deduplication:** Records are validated before deduplication so an earlier non-qualifying duplicate cannot suppress a later qualifying record. Duplicate qualifying NCT IDs keep the newest valid `last_update_date` (ties keep the first record).

## Ranking methodology

Lead sponsors are aggregated from `sponsorCollaboratorsModule.leadSponsor` (collaborators are not counted separately, and subsidiaries are not merged to parent companies).

Both `output/ranked_sponsors.csv` (all sponsor classes) and `output/industry_ranked_sponsors.csv` (`INDUSTRY` only) use the **exact same** 0–100 research-priority heuristic defined in `src/config.py`:

| Component | Weight | Formula | Cap |
|---|---:|---|---:|
| Trial portfolio size | 30 | `min(trial_count / 10, 1) * 30` | 10 trials |
| Recruiting pipeline | 35 | `min(recruiting_trial_count / 4, 1) * 35` | 4 trials |
| Other active pipeline | 25 | `min(other_active_trial_count / 4, 1) * 25` | 4 trials |
| Recent registry updates (730d) | 10 | `min(recently_updated_trial_count / 5, 1) * 10` | 5 trials |
| **Total** | **100** | Sum of components, rounded to 2 dp | — |

- `other_active_trial_count` covers `ENROLLING_BY_INVITATION` and `ACTIVE_NOT_RECRUITING`, strictly excluding `RECRUITING` (no double-counting) and `NOT_YET_RECRUITING` (not yet started).
- `NOT_YET_RECRUITING` trials are excluded from active, recruiting and other-active pipeline counts and are reported separately through `upcoming_trial_count`. They remain included in total qualifying-trial volume and registry-update recency, but receive no separate upcoming-pipeline score.
- Sponsor class is used only to filter the industry-only shortlist—no flat bonus points are awarded for `INDUSTRY` status.
- Registry-update recency uses a capped count as a **data-freshness proxy** only; updates do not prove trial progress or buying intent.
- Tie-breaking is deterministic: `(-research_priority_score, -trial_count, -recruiting_trial_count, -active_trial_count, -latest_update_ordinal, sponsor_name.casefold())`.

## Current snapshot results

Snapshot retrieved on **29 December 2026** (API version `2.0.5`, ClinicalTrials.gov data timestamp `2026-12-28T10:00:05`). Rerun `python main.py` to refresh.

| Metric | Value |
|---|---:|
| API `totalCount` / records retrieved | 385 / 385 (1 page) |
| Qualifying trials | 360 (281 Phase 2-only, 44 Phase 1/2, 35 Phase 2/3) |
| Active trials (`RECRUITING`, `ENROLLING_BY_INVITATION`, `ACTIVE_NOT_RECRUITING`) | 84 (59 recruiting, 25 other active) |
| Upcoming trials (`NOT_YET_RECRUITING`, reported separately) | 7 (2 `INDUSTRY`, 5 `OTHER`) |
| Excluded records audited | 25 |
| Manual-review candidates (title mentions UC) | 14 (0 `INDUSTRY`) |
| Manually confirmed UC trials (`OTHER` class, kept outside automated rankings) | 7 |
| Unique lead sponsors | 234 |
| Industry lead sponsors | 129 |
| Trials with `study_start_date` populated | 359 / 360 |
| Trials updated within 730 days of 2026-12-29 | 137 |
| Automated snapshot validation checks | 15 / 15 passed |
| Qualifying records independently verified vs API v2 | 12 / 12 exact matches |

### Top 10 industry sponsors

| Rank | Sponsor | Score | Trials | Active | Recruiting | Other active | Upcoming | Updated ≤730d |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Eli Lilly and Company | 58.50 | 6 | 4 | 3 | 1 | 0 | 4 |
| 2 | Pfizer | 53.50 | 10 | 2 | 2 | 0 | 0 | 3 |
| 3 | Janssen Research & Development, LLC | 47.00 | 8 | 2 | 1 | 1 | 0 | 4 |
| 4 | Sanofi | 46.50 | 8 | 2 | 0 | 2 | 0 | 5 |
| 5 | AbbVie | 46.00 | 7 | 2 | 1 | 1 | 0 | 5 |
| 6 | Takeda | 41.00 | 6 | 2 | 1 | 1 | 1 | 4 |
| 7 | Boehringer Ingelheim | 33.75 | 5 | 1 | 1 | 0 | 0 | 5 |
| 8 | Genentech, Inc. | 30.75 | 6 | 1 | 1 | 0 | 0 | 2 |
| 9 | Abivax S.A. | 29.25 | 5 | 1 | 0 | 1 | 0 | 4 |
| 10 | Bristol-Myers Squibb | 28.75 | 6 | 1 | 1 | 0 | 0 | 1 |

## Generated outputs

- `output/industry_ranked_sponsors.csv` — industry-only shortlist (129 sponsors).
- `output/ranked_sponsors.csv` — overall ranking across all sponsor classes (234 sponsors).
- `output/qualifying_trials.csv` — all 360 qualifying trials with NCT IDs, phases, statuses, dates, sponsors, and registry URLs.
- `output/excluded_trials_audit.csv` — all 25 excluded/superseded records with rejection reasons.
- `output/manual_review_candidates.csv` — the 14 title-matching exclusions flagged for review.
- `output/manually_confirmed_uc_trials.csv` — the 7 individually verified `OTHER`-class UC trials kept outside the primary automated rankings.
- `output/commercial_summary.md` — concise summary separating registry facts, derived metrics, and commercial hypotheses.
- `output/registry_validation_report.md` — direct API verification of 12 qualifying NCT records and dispositions for all 14 manual-review candidates.
- `output/data_quality_report.md` — automated reconciliation checks (15/15 passed) and manual-review summary.
- `output/run_metadata.json` — query parameters, API version/timestamp, counts, scoring config, and output paths.

## Installation and execution

Python 3.10+ recommended (verified on Python 3.11.9).

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
# source .venv/bin/activate

python -m pip install -r requirements.txt
python main.py
```

`python main.py` retrieves live data from ClinicalTrials.gov and regenerates the files in `output/`.

## Running tests and validation

```bash
python -m pytest -v
python scripts/validate_snapshot.py
```

Tests use synthetic fixtures and mocked HTTP responses (no live API calls). `scripts/validate_snapshot.py` verifies the saved files in `output/` offline.

## Notebook (Jupyter / Google Colab)

`clinical_trial_sponsor_intelligence.ipynb` invokes the canonical Python modules in `src/` with no duplicated processing or scoring logic.

- **Local Jupyter:** install `jupyterlab`, `ipykernel`, and `nbconvert` alongside `requirements.txt`, then open `clinical_trial_sponsor_intelligence.ipynb` (the setup cell detects the local repo and skips cloning).
- **Google Colab:** open the notebook and run all cells; when `main.py` is absent, the setup cell clones the repository first.

## Known limitations

- **Dated snapshot:** Outputs reflect `2026-12-29` (`dataTimestamp: 2026-12-28T10:00:05`). Sponsors self-report registry entries, which can lag real-world trial status.
- **Strict condition matching:** 7 academic studies confirmed clinically as UC remain outside the automated rankings because `conditions` lists only broader `Inflammatory Bowel Diseases`; they are recorded in `output/manually_confirmed_uc_trials.csv` (0 `INDUSTRY` sponsors affected).
- **No parent-company consolidation:** Subsidiaries (e.g., `Janssen Research & Development, LLC` vs Johnson & Johnson; `Genentech, Inc.` vs Roche) appear separately.
- **Multi-condition basket trials:** Platform studies listing ulcerative colitis alongside other indications qualify under the condition rule (e.g., `NCT07223424`).
- **Heuristic scoring & missing GTM data:** Weights and caps are uncalibrated starting assumptions. ClinicalTrials.gov does not report budgets, CRO usage, software stack, buying intent, or contacts.

## Repository structure

```text
bf-labs-gtm-task-git/
├── README.md
├── main.py
├── requirements.txt
├── .gitignore
├── clinical_trial_sponsor_intelligence.ipynb
├── scripts/
│   └── validate_snapshot.py
├── src/
│   ├── __init__.py
│   ├── api_client.py
│   ├── config.py
│   ├── data_processor.py
│   ├── exporter.py
│   ├── ranking.py
│   └── snapshot_validation.py
├── tests/
│   ├── conftest.py
│   └── test_project.py
└── output/
    ├── ranked_sponsors.csv
    ├── industry_ranked_sponsors.csv
    ├── qualifying_trials.csv
    ├── excluded_trials_audit.csv
    ├── manual_review_candidates.csv
    ├── manually_confirmed_uc_trials.csv
    ├── commercial_summary.md
    ├── registry_validation_report.md
    ├── data_quality_report.md
    └── run_metadata.json
```
