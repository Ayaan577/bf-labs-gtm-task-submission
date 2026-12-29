# Clinical Trial Sponsor Intelligence

A Python pipeline that retrieves Phase 2 ulcerative colitis trials from the official ClinicalTrials.gov API, processes and validates trial records, ranks sponsors, and produces structured research outputs.

The project demonstrates how public clinical-trial data can support target-company research and go-to-market prioritisation.

## 1. Business problem

Researching pharmaceutical and biotech sponsors manually across hundreds of clinical-trial records is time-consuming.

This project automates that process by:

- Retrieving Phase 2 ulcerative colitis studies from ClinicalTrials.gov.
- Qualifying and validating trial records.
- Grouping studies by lead sponsor.
- Ranking sponsors using a transparent scoring methodology.
- Separating industry sponsors from academic and other organisations.
- Exporting structured datasets and commercial research findings.

The rankings are intended for research prioritisation. They do not establish purchasing intent, budgets or product fit.

## 2. Data source and scope

**Source:** [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api)

**Endpoint:** `https://clinicaltrials.gov/api/v2/studies`

No API key is required.

The pipeline uses the following search parameters:

```text
query.cond=ulcerative colitis
filter.advanced=AREA[Phase]PHASE2
pageSize=1000
countTotal=true
format=json
```

### Qualification rules

A record must have:

- A valid NCT identifier.
- At least one listed condition matching ulcerative colitis or colitis ulcerative.
- Phase 2 in its registered study phases.

Combined Phase 1/2 and Phase 2/3 studies are included and identified separately.

Trial titles and descriptions do not override the structured condition-matching rule. Ambiguous records are retained in a separate manual-review dataset rather than automatically included.

The API client follows pagination tokens, detects repeated tokens and validates the retrieved record count against the API's reported total.

Duplicate qualifying records are resolved using the latest valid registry update date.

## 3. Snapshot results

The committed dataset represents a retrieval performed on **29 December 2026**.

| Metric | Result |
|---|---:|
| API records retrieved | 385 |
| API-reported total | 385 |
| Pages retrieved | 1 |
| Qualifying trials | 360 |
| Phase 2 only | 281 |
| Combined Phase 1/2 | 44 |
| Combined Phase 2/3 | 35 |
| Excluded records audited | 25 |
| Unique lead sponsors | 234 |
| Industry sponsors | 129 |

These are results from the committed snapshot, not continuously updated figures.

Running the pipeline again retrieves fresh registry data and regenerates the outputs.

## 4. Sponsor ranking methodology

Each sponsor receives a research-priority score between 0 and 100.

The same scoring formula is applied to the overall sponsor ranking and the industry-only ranking.

| Component | Weight | Formula |
|---|---:|---|
| Trial portfolio size | 30 | `min(trial_count / 10, 1) × 30` |
| Recruiting pipeline | 35 | `min(recruiting_trial_count / 4, 1) × 35` |
| Other active pipeline | 25 | `min(other_active_trial_count / 4, 1) × 25` |
| Recent registry updates | 10 | `min(recently_updated_trial_count / 5, 1) × 10` |

### Ranking considerations

- **Portfolio size:** Reflects a sponsor's overall experience with Phase 2 ulcerative colitis studies.
- **Recruiting pipeline:** Gives additional weight to trials currently recruiting participants.
- **Other active pipeline:** Captures active trials that are not recruiting, without double-counting recruiting studies.
- **Recent updates:** Uses registry updates within the previous 730 days as an indicator of data recency.

Portfolio size and current pipeline activity are deliberately considered separately. A sponsor with a larger portfolio and more active studies can therefore receive credit for both.

Sponsor classification is used to create the industry-only shortlist rather than as an automatic scoring bonus.

Ties are resolved deterministically using trial volume, recruiting activity, active activity, latest update date and sponsor name.

The score is a research-prioritisation heuristic. It is not a measure of purchasing probability, budget or buying intent.

## 5. Key findings

The industry-only ranking identifies sponsors with substantial Phase 2 ulcerative colitis portfolios and ongoing trial activity.

The highest-ranked industry sponsors in the committed snapshot include:

| Rank | Sponsor | Score | Trials |
|---:|---|---:|---:|
| 1 | Eli Lilly and Company | 58.50 | 6 |
| 2 | Pfizer | 53.50 | 10 |
| 3 | Takeda | 47.25 | 6 |
| 4 | Janssen Research & Development, LLC | 47.00 | 8 |
| 5 | Sanofi | 46.50 | 8 |
| 6 | AbbVie | 46.00 | 7 |
| 7 | Boehringer Ingelheim | 33.75 | 5 |
| 8 | Genentech, Inc. | 30.75 | 6 |
| 9 | Abivax S.A. | 29.25 | 5 |
| 10 | Bristol-Myers Squibb | 28.75 | 6 |

These rankings provide a starting point for further account research, not evidence that any particular company is actively seeking a new vendor.

## 6. Data quality and manual review

The project includes automated validation and independent checks against individual ClinicalTrials.gov registry records.

- 15 automated snapshot validation checks passed.
- 12 qualifying NCT records were independently checked against the API, with no mismatches.
- 14 title-matching exclusions were individually reviewed.

Of the 14 manual-review candidates:

- 7 were confirmed as clinically relevant ulcerative colitis studies based on registry evidence.
- 6 require further manual verification.
- 1 was determined not to qualify because it concerns pouchitis.

The seven confirmed studies are retained in a separate CSV and excluded from the strict automated rankings because their structured condition fields do not explicitly identify ulcerative colitis.

This preserves the consistency of the automated qualification rules while retaining useful research evidence.

## 7. Generated outputs

| File | Description |
|---|---|
| `ranked_sponsors.csv` | Overall sponsor ranking |
| `industry_ranked_sponsors.csv` | Industry-only sponsor ranking |
| `qualifying_trials.csv` | Qualified Phase 2 trial records |
| `excluded_trials_audit.csv` | Excluded records and reasons |
| `manual_review_candidates.csv` | Records flagged for manual review |
| `manually_confirmed_uc_trials.csv` | Seven manually confirmed studies |
| `commercial_summary.md` | Commercial research findings and hypotheses |
| `registry_validation_report.md` | Independent registry verification |
| `data_quality_report.md` | Data-quality and reconciliation checks |
| `run_metadata.json` | API metadata, retrieval timestamp and run configuration |

## 8. Installation and usage

Python 3.10 or later is recommended.

Clone the repository:

```bash
git clone https://github.com/Ayaan577/bf-labs-gtm-task-submission.git
cd bf-labs-gtm-task-submission
```

Create and activate a virtual environment:

**Windows PowerShell**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS/Linux**

```bash
python -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Run the pipeline:

```bash
python main.py
```

This retrieves the latest matching records from ClinicalTrials.gov and regenerates the output files.

## 9. Running tests

Run the automated test suite:

```bash
python -m pytest -v
```

Validate the saved dataset:

```bash
python scripts/validate_snapshot.py
```

The automated tests use synthetic fixtures and mocked API responses, so they do not require live network access.

The snapshot validator checks the existing generated outputs without making another API request.

## 10. Jupyter notebook

The repository also includes `clinical_trial_sponsor_intelligence.ipynb`.

The notebook uses the project's Python modules rather than maintaining a separate implementation of the ranking logic.

It can be opened directly in [Google Colab](https://colab.research.google.com/) or executed locally using JupyterLab.

For local execution:

```bash
python -m pip install jupyterlab ipykernel nbconvert
python -m jupyter lab clinical_trial_sponsor_intelligence.ipynb
```

## 11. Limitations

- ClinicalTrials.gov relies on registry information submitted by study sponsors and may not reflect the latest real-world status.
- Strict condition matching can exclude clinically relevant studies whose registry conditions use broader terminology.
- Subsidiaries are treated as separate sponsors rather than consolidated under parent companies.
- Multi-condition trials listing ulcerative colitis are included.
- The scoring methodology is heuristic and has not been calibrated against commercial conversion data.
- ClinicalTrials.gov does not provide sponsor budgets, purchasing intent, vendor usage or internal technology requirements.

The outputs should therefore be treated as a starting point for further research rather than a definitive assessment of commercial opportunity.
