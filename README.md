# Clinical Trial Sponsor Intelligence

A reproducible Python pipeline that retrieves Phase 2 ulcerative-colitis studies from the official ClinicalTrials.gov API v2, validates and qualifies records, groups studies by lead sponsor, calculates transparent sponsor research-priority rankings, and exports CSV and Markdown research artifacts.

This project supports GTM desk research. It does **not** identify verified buyers, budgets, software stacks, or purchasing intent.

## Business problem and purpose

Outbound and account-research teams targeting clinical-stage drug developers need a current, auditable view of which sponsors are actively running Phase 2 trials in a specific indication—without manually clicking through hundreds of registry pages or mixing academic studies with commercial accounts. This pipeline turns raw ClinicalTrials.gov API v2 records into:

1. A reproducible, audited dataset of qualifying Phase 2 ulcerative-colitis trials.
2. An overall ranking across all sponsor types and a separate **industry-only** commercial research shortlist using the exact same scoring formula.
3. Full audit trails for excluded records, manual-review candidates, and direct registry verification.

## Live snapshot summary

The current committed snapshot was retrieved on **29 December 2026** (ClinicalTrials.gov data timestamp: `2026-12-28T10:00:05`, API version `2.0.5`).

| Metric | Result |
|---|---:|
| API `totalCount` / records retrieved | 385 / 385 (1 page, `pageSize=1000`) |
| Qualifying Phase 2 ulcerative-colitis trials | 360 (281 Phase 2-only, 44 Phase 1/2, 35 Phase 2/3) |
| Excluded records audited | 25 |
| Manual-review candidates (title mentions UC, condition does not) | 14 (0 `INDUSTRY`) |
| Unique lead sponsors | 234 |
| Industry lead sponsors | 129 |
| Trials with valid `last_update_date` | 360 / 360 |
| Trials updated within 730 days of 2026-12-29 | 137 |
| Trials with `study_start_date` populated | 359 / 360 |
| Automated snapshot validation checks | 15 / 15 passed |
| Qualifying NCT records independently verified vs API v2 | 12 / 12 exact matches |

> **Important:** These figures reflect the **29 December 2026** snapshot (not live future results). An earlier 16 December 2026 snapshot (384 retrieved, 359 qualifying) was replaced by this live retrieval. Rerun `python main.py` to refresh.

## Data source and search criteria

- **Endpoint:** `https://clinicaltrials.gov/api/v2/studies` (no API key required)
- **Version metadata:** `https://clinicaltrials.gov/api/v2/version`
- **Documentation:** <https://clinicaltrials.gov/data-api/api>
- **Parameters sent on every page:**
  - `query.cond=ulcerative colitis`
  - `filter.advanced=AREA[Phase]PHASE2`
  - `pageSize=1000`
  - `countTotal=true`
  - `format=json`

Dates extracted from `protocolSection.statusModule` use the API v2 struct fields: `lastUpdatePostDateStruct.date`, `startDateStruct.date`, and `primaryCompletionDateStruct.date`.

## Qualification rules

1. **NCT ID required:** Records missing or blank on `nctId` are rejected and audited.
2. **Condition rule (strict):** At least one entry in `conditionsModule.conditions` must match the word-boundary phrase `ulcerative colitis` or `colitis ulcerative` (excluding `non ulcerative colitis`). Trial titles and descriptions never override the listed-condition rule.
   - Records excluded by condition whose titles mention ulcerative colitis are exported separately to `output/manual_review_candidates.csv` and reviewed individually in `output/registry_validation_report.md` (14 candidates: 7 confirmed qualifying saved separately in `output/manually_confirmed_uc_trials.csv`, 6 requiring further verification, 1 pouchitis non-qualifying; 0 `INDUSTRY` sponsors affected; all 14 remain excluded from the strict automated rankings).
3. **Phase rule:** `designModule.phases` must contain `PHASE2`. Combined studies containing Phase 2 are **included** and explicitly tagged:
   - `Phase 2 only` (`["PHASE2"]`) — 281 trials
   - `Combined Phase 1/2` (`{"PHASE1", "PHASE2"}`) — 44 trials
   - `Combined Phase 2/3` (`{"PHASE2", "PHASE3"}`) — 35 trials
   - `Other combined Phase 2 study (...)` — 0 trials in this snapshot
4. **Pagination & deduplication:** The API client follows every `nextPageToken`, rejects repeated tokens or malformed payloads, and raises `RuntimeError` if retrieved count does not exactly match `totalCount`. Validation runs before deduplication so an earlier non-qualifying duplicate cannot suppress a later qualifying record; duplicate qualifying NCT IDs keep the newest valid `last_update_date` (ties keep the first record).

## Sponsor classification and ranking methodology

Lead sponsors are aggregated from `sponsorCollaboratorsModule.leadSponsor` (collaborators are not counted as separate sponsors, and subsidiaries are not merged to parent companies).

The `research_priority_score` (0–100) is a **transparent desk-research heuristic** configured in `src/config.py`. It applies the **exact same formula** to both `ranked_sponsors.csv` (all sponsor classes) and `industry_ranked_sponsors.csv` (filtered to `INDUSTRY`).

| Component | Weight | Formula | Cap | Per-trial value |
|---|---:|---|---:|---:|
| Trial portfolio size | 30 | `min(trial_count / 10, 1) * 30` | 10 trials | 3.00 pts |
| Recruiting pipeline | 35 | `min(recruiting_trial_count / 4, 1) * 35` | 4 trials | 8.75 pts |
| Other active pipeline | 25 | `min(other_active_trial_count / 4, 1) * 25` | 4 trials | 6.25 pts |
| Recent registry updates (730d) | 10 | `min(recently_updated_trial_count / 5, 1) * 10` | 5 trials | 2.00 pts |
| **Total** | **100** | Sum of components, rounded to 2 dp | — | — |

Key design decisions (replacing an earlier 30/20/20/10/20 formula):

- **No active/recruiting double-counting:** `other_active_trial_count` covers `NOT_YET_RECRUITING`, `ENROLLING_BY_INVITATION`, and `ACTIVE_NOT_RECRUITING`, strictly excluding `RECRUITING`. (`active_trial_count = recruiting_trial_count + other_active_trial_count`.) `trial_volume` intentionally reflects total indication experience (historical + active).
- **No flat `INDUSTRY` bonus:** Awarding +20 points solely for `sponsor_class == "INDUSTRY"` previously compressed the industry-only ranking and inflated inactive 1-trial companies in the overall ranking. Sponsor class is now used purely to segment commercial targets (`industry_ranked_sponsors.csv`) from academic/government sponsors (`ranked_sponsors.csv`).
- **Capped update count instead of ratio:** A ratio (`recent / total`) previously gave a 1-trial sponsor with 1 updated inactive record a perfect 10/10 score while penalising broader portfolios. A capped count (cap 5) avoids small-sample inflation; registry update recency remains a **data-freshness proxy only**, not proof of trial progress or buying intent.
- **Low saturation:** Across 129 industry sponsors in this snapshot, only 1 hits the volume cap (`Pfizer`, 10), 0 hit the recruiting cap (max industry: `Eli Lilly`, 3), 0 hit the other-active cap (max: 2), and 3 hit the recent-update cap (5).
- **Deterministic tie-breaking:** `(-research_priority_score, -trial_count, -recruiting_trial_count, -active_trial_count, -latest_update_ordinal, sponsor_name.casefold())`.

This score is **not** a purchasing probability, evidence of budget, or proof of product fit.

## Generated files

- `output/industry_ranked_sponsors.csv` — industry-only commercial research shortlist (129 sponsors).
- `output/ranked_sponsors.csv` — overall ranking across all lead-sponsor classes (234 sponsors).
- `output/qualifying_trials.csv` — all 360 qualifying trials with NCT IDs, phases, conditions, statuses, dates, sponsors, and registry URLs.
- `output/excluded_trials_audit.csv` — all 25 excluded/superseded records with rejection reasons.
- `output/manual_review_candidates.csv` — the 14 title-matching exclusions flagged for human review (all remain excluded from the automated dataset).
- `output/manually_confirmed_uc_trials.csv` — the 7 individually reviewed `OTHER`-class studies confirmed clinically as UC from official registry evidence (kept outside the primary automated rankings).
- `output/commercial_summary.md` — structured research brief separating **registry facts**, **derived metrics**, and **commercial hypotheses**.
- `output/registry_validation_report.md` — direct API verification of 12 qualifying NCT records plus dispositions for all 14 manual-review candidates.
- `output/data_quality_report.md` — automated reconciliation checks (15/15 passed) and manual-review disposition summary.
- `output/jupyter_execution_report.md` — separate record of the real Jupyter `python3` kernel execution (6/6 cells passed), preserved across pipeline reruns.
- `output/run_metadata.json` — query parameters, API version/timestamp, retrieval date, counts, scoring configuration, and output paths.
- `docs/demo_script.md` — three-minute demonstration script and shot-by-shot recording plan.

## Run locally

Python 3.10+ recommended (verified on Python 3.11.9).

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
# source .venv/bin/activate

python -m pip install -r requirements.txt
python main.py
python -m pytest -v
python scripts/validate_snapshot.py
```

`python main.py` fetches live data from ClinicalTrials.gov. Tests (`pytest`) use synthetic fixtures and mocked HTTP sessions and require no internet access. `scripts/validate_snapshot.py` verifies the saved files in `output/` offline.

## Run locally in Jupyter or Google Colab

`clinical_trial_sponsor_intelligence.ipynb` runs the canonical Python modules in `src/` (no scoring logic is duplicated inside the notebook) and is committed **with verified executed outputs** from a clean Jupyter kernel (`6/6` code cells passed on `2026-12-29`; evidence recorded separately in `output/jupyter_execution_report.md`).

**Locally in JupyterLab:**

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
# source .venv/bin/activate

python -m pip install -r requirements.txt jupyterlab ipykernel nbconvert
python -m ipykernel install --sys-prefix --name python3 --display-name "Python 3"
python -m jupyter lab clinical_trial_sponsor_intelligence.ipynb
```

Or execute headless end-to-end from a fresh kernel:

```bash
python -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 clinical_trial_sponsor_intelligence.ipynb
```

When run from inside the repository directory, the setup cell detects `main.py` and `src/api_client.py` and skips cloning. All commands inside the notebook use `sys.executable` and capture stdout/stderr into cell outputs so results match the selected kernel interpreter.

**In Google Colab:**

Open `clinical_trial_sponsor_intelligence.ipynb` in Google Colab and run all cells. When `main.py` is not present locally, the setup cell clones the repository, installs `requirements.txt`, runs `pytest`, executes `python main.py` against live ClinicalTrials.gov data, validates outputs, and renders the reports and top-10 industry table.

## Known limitations

- **Data freshness:** The committed files represent a **29 December 2026** snapshot (API data timestamp `2026-12-28T10:00:05`). Sponsors self-report registry updates, which can lag reality.
- **Strict condition matching:** 7 academic studies confirmed clinically as mild-to-moderate UC remain excluded from the strict automated rankings because sponsors tagged only broader `Inflammatory Bowel Diseases`; they are exported separately in `output/manually_confirmed_uc_trials.csv`. All 14 title-matching exclusions are documented in `output/registry_validation_report.md` (0 `INDUSTRY` affected).
- **Entity consolidation:** Subsidiaries are not merged to parent companies (e.g., `Janssen Research & Development, LLC` is separate from Johnson & Johnson; `Genentech, Inc.` is separate from Roche).
- **Basket/multi-condition trials:** Platform studies listing multiple conditions including ulcerative colitis qualify under the condition rule (e.g., `NCT07223424`).
- **Heuristic scoring:** Weights and caps are transparent starting assumptions, not calibrated against sales conversion data.
- **Missing commercial signals:** The registry does not include budgets, CRO usage, vendor stack, buying intent, or contact details.

## Repository structure

```text
bf-labs-gtm-task/
├── README.md
├── main.py
├── requirements.txt
├── .gitignore
├── clinical_trial_sponsor_intelligence.ipynb
├── docs/
│   └── demo_script.md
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
    ├── jupyter_execution_report.md
    └── run_metadata.json
```
