# Clinical Trial Sponsor Intelligence

A Python project for the BF Labs GTM Engineering Associate application task. It retrieves Phase 2 ulcerative-colitis trial records from the official ClinicalTrials.gov API v2, validates the records, aggregates by lead sponsor, and creates transparent sponsor-priority rankings.

## What it does

1. Searches the ClinicalTrials.gov v2 `/studies` endpoint using `query.cond=ulcerative colitis` and the ClinicalTrials.gov Phase 2 filter.
2. Follows `nextPageToken` until no token remains and checks the retrieved count against the API's `totalCount`.
3. Validates the listed conditions and confirms that the phase array contains `PHASE2`.
4. Creates an audit row for every excluded or superseded record, with the reason and source identifiers.
5. Validates records before deduplication. For duplicate qualifying NCT IDs, it retains the record with the newest valid registry update date; ties retain the first record.
6. Uses the lead sponsor only. Collaborators are not counted as separate sponsors.
7. Aggregates trial counts, active and recruiting statuses, registry-update freshness, and phase mix by lead sponsor.
8. Creates an overall ranking and a separate industry-only ranking using the same score formula.
9. Produces a commercial research summary with NCT IDs so findings can be checked against source records.

## Data source and documentation

- API endpoint: https://clinicaltrials.gov/api/v2/studies
- API documentation: https://clinicaltrials.gov/data-api/learn-about-api
- Study data structure: https://clinicaltrials.gov/data-api/about-api/study-data-structure
- API version/data timestamp endpoint: https://clinicaltrials.gov/api/v2/version
- Last update date: `protocolSection.statusModule.lastUpdatePostDateStruct.date`.

No API key is required. Registry data is supplied and maintained by study sponsors or responsible parties and may be incomplete, delayed, or stale.

## Filtering and phase inclusion

The API condition query is broad. Local qualification requires at least one listed condition to explicitly contain `ulcerative colitis` or the word-order variation `colitis, ulcerative`. Titles and descriptions are not used to qualify a trial.

A study is included when its phase array contains `PHASE2`. The output distinguishes:

- Phase 2 only
- Combined Phase 1/2
- Combined Phase 2/3
- Other combined Phase 2 study

Combined-phase studies are included because their phase array contains `PHASE2`; they are not silently treated as standalone Phase 2 studies.

`excluded_trials_audit.csv` contains the NCT ID (when available), title, a `title_mentions_ulcerative_colitis` audit flag, listed conditions, phase, lead sponsor, status, last update, source URL, and reason for rejection or duplicate supersession. The title flag is a review aid only: it does not override the strict listed-condition rule and does not add a study to the primary analysis. This helps reviewers spot possible false negatives where a title names ulcerative colitis but the registry's listed condition is broader or different. In the included 16 December 2026 snapshot, 14 of the 25 audited exclusions have this title flag set and should be manually reviewed if broader sensitivity is desired.

## Sponsor aggregation

Only `leadSponsor.name` and `leadSponsor.class` are used. Collaborators are excluded. Name matching ignores case and repeated whitespace but does not merge subsidiaries, parent companies, abbreviations, or different legal entities. When one normalised name has inconsistent sponsor classes, it is marked `MIXED` and receives no industry points.

## Ranking methodology

The score is a 100-point commercial-priority heuristic. It is not a prediction of purchase intent, scientific quality, or clinical success.

| Component | Weight | Formula |
|---|---:|---|
| Trial volume | 40 | `min(trial_count / 4, 1) * 40` |
| Active pipeline | 25 | `(active_trial_count / trial_count) * 25` |
| Recent registry update | 20 | `(recently_updated_trial_count / trial_count) * 20` |
| Commercial relevance | 15 | 15 if lead sponsor class is `INDUSTRY`, otherwise 0 |

Active statuses are `RECRUITING`, `NOT_YET_RECRUITING`, `ENROLLING_BY_INVITATION`, and `ACTIVE_NOT_RECRUITING`. Recruiting count is tracked separately and requires status exactly `RECRUITING`.

### Registry update recency is a data-freshness proxy

The 20-point factor measures whether the registry's last-update date falls within the 730 days before the run's reference date. An update may be administrative or substantive. It does **not** prove that a trial progressed, that a sponsor has a new software need, or that it intends to buy BF Labs' product. The output and ranking explanation deliberately call this a *registry update* measure rather than general business activity.

Incomplete dates (`YYYY` or `YYYY-MM`) are interpreted conservatively as the first day of the reported period. Invalid dates do not count as recent. Future dates are not counted as recent and are flagged in the trial output.

Tie-breaking order: score descending, trial count descending, active count descending, latest registry update descending, sponsor name A–Z.

### Overall ranking versus industry-only ranking

`ranked_sponsors.csv` includes all lead sponsor classes, including academic and government institutions. `industry_ranked_sponsors.csv` filters to `INDUSTRY` and restarts rank positions at 1. It uses the **same score formula and component scores**. Industry classification is only a coarse proxy for commercial relevance; it does not establish budget, need, fit, or willingness to buy.

## Outputs

- `output/ranked_sponsors.csv` — overall sponsor ranking, component scores, evidence metrics, phase mix, NCT IDs, and explanation.
- `output/industry_ranked_sponsors.csv` — industry-only subset, re-ranked from 1 using the same scores.
- `output/qualifying_trials.csv` — qualifying study records and direct ClinicalTrials.gov URLs.
- `output/excluded_trials_audit.csv` — locally excluded or superseded records and reasons.
- `output/commercial_summary.md` — a generated research summary covering top industry sponsors by score, sponsors with the largest qualifying trial portfolios, active and recruiting trial counts, and smaller active industry sponsors.
- `output/run_metadata.json` — query, API/data timestamp, retrieval counts, exclusion counts, phase breakdown, scoring methodology, and output paths.

The commercial summary is descriptive. It surfaces records for further desk research; it does not infer contact details, purchasing intent, or product fit.

## Google Colab notebook

The repository includes [`clinical_trial_sponsor_intelligence.ipynb`](clinical_trial_sponsor_intelligence.ipynb), which writes the Python project into a Colab workspace, retrieves live records, runs the tests, checks the outputs, and creates a project ZIP. Open the notebook in Google Colab and select **Runtime → Run all**.

The checked-in `output/` files are a reproducibility snapshot retrieved on **16 December 2026**. The API data timestamp and retrieval time are recorded in `output/run_metadata.json`. These results are time-specific and may differ from a new run as ClinicalTrials.gov records change. Run `python main.py` to refresh the outputs.

## Run in Google Colab

1. Open `clinical_trial_sponsor_intelligence.ipynb` in Google Colab (upload it or open it from GitHub).
2. Select **Runtime → Run all**.
3. The notebook writes the Python project, retrieves live records, runs the tests, and packages the source and generated outputs into a ZIP.
4. Inspect the exclusion audit and sponsor CSVs before using the results.

## Run locally

Python 3.10 or later is recommended.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
python -m pytest -v
```

An internet connection is required for `python main.py`. Tests use synthetic fixtures and do not require API access.

## Limitations

- Registry data may be self-reported, incomplete, or stale.
- The API condition search and local condition check can miss records using unexpected condition labels.
- The strict local condition validator may exclude records whose titles mention ulcerative colitis but whose listed conditions do not.
- The exclusion audit's `title_mentions_ulcerative_colitis` flag helps identify those possible false negatives for manual review; it is not used as an inclusion criterion.
- Sponsor names are not mapped to parent companies or corporate groups.
- Academic institutions can score highly in the overall ranking; use the industry-only file as a commercial research filter.
- Registry update dates do not prove trial progress or buying intent.
- Sponsor class is not a verified indicator of purchasing potential.
- The score is a prioritisation heuristic, not a financial, clinical, or scientific assessment.

## Extending the project

Add local validation rules in `src/data_processor.py`, scoring factors in `src/config.py` and `src/ranking.py`, export columns in `src/exporter.py`, and regression tests in `tests/`. Keep API-side filters and local validation aligned, and document any change to the scoring methodology.
