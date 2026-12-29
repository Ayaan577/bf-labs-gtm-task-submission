# Snapshot Data-Quality Report

- **Registry snapshot date:** 2026-12-29
- **ClinicalTrials.gov data timestamp:** 2026-12-28T10:00:05
- **API records retrieved:** 385
- **Qualifying trials:** 360
- **Unique lead sponsors:** 234
- **Industry lead sponsors:** 129
- **Excluded or superseded records audited:** 25
- **Manual-review candidates:** 14

## Automated checks: 15/15 passed

- **PASS — API retrieval completeness:** API totalCount=385; records retrieved=385.
- **PASS — Raw-record reconciliation:** Retrieved=385; qualifying=360; audited exclusions/superseded=25.
- **PASS — Qualifying trial IDs are unique:** 360 rows; 360 unique NCT IDs.
- **PASS — Every included record contains PHASE2:** Checked the phase array in qualifying_trials.csv.
- **PASS — Every included record meets the condition rule:** Checked listed conditions against the strict ulcerative-colitis matcher.
- **PASS — Qualifying trial URLs match NCT IDs:** Checked each ClinicalTrials.gov URL against its NCT ID.
- **PASS — Active and recruiting flags match registry status:** Checked active/recruiting booleans against each study's overall status.
- **PASS — Sponsor aggregation count reconciles:** Ranking rows=234; unique normalized lead sponsors=234; sum of sponsor trial_count=360.
- **PASS — Overall ranking positions are consecutive:** Checked 234 overall ranking positions.
- **PASS — Industry ranking is an exact INDUSTRY subset:** Industry sponsors in overall ranking=129; industry output rows=129; identical scores and consecutive ranks.
- **PASS — Sponsor score calculations reconcile:** All sponsor score components, bounds, mutually exclusive counts, and totals reconcile.
- **PASS — Overall ranking tie-breaking is deterministic:** Verified sort order by score, trial count, recruiting count, active count, latest update, and sponsor name.
- **PASS — Run metadata matches exported files:** Metadata counts: qualifying=360, audited=25, sponsors=234, industry=129.
- **PASS — Manual-review candidate file reconciles with exclusion audit:** 14 excluded records have titles mentioning ulcerative colitis; 14 candidate rows exported.
- **PASS — Registry-update flags match scoring reference date:** Recency flags checked against reference date 2026-12-29.

## Manual review and independent registry verification

All **14** title-matching excluded records in `output/manual_review_candidates.csv` have been reviewed individually against ClinicalTrials.gov API v2 (documented in `output/registry_validation_report.md`):

- **7 candidates qualify** based on explicit mild-to-moderate ulcerative colitis inclusion criteria in their official registry records (saved separately in `output/manually_confirmed_uc_trials.csv`; all are `OTHER` class, 0 `INDUSTRY`).
- **6 candidates require further manual verification** (5 Tanta University studies where UC is implied by title/mesalamine/Mayo Score/severe-UC exclusion but omitted from inclusion criteria, plus 1 stale `UNKNOWN` acute severe colitis study, `NCT02922374`).
- **1 candidate does not qualify** (`NCT04979832`, primary condition is post-surgical pouchitis after IPAA surgery, not active ulcerative colitis).
- **All 14 candidates remain excluded** from the strict automated dataset (`qualifying_trials.csv`, `ranked_sponsors.csv`, and `industry_ranked_sponsors.csv`) so automated results stay strictly rule-based and reproducible.

Separately, a **12-record independent registry sample** (covering the top 5 industry sponsors, all 6 sponsor classes, all 3 Phase 2 classifications, diverse statuses, and a multi-condition basket study) was verified field-by-field against `https://clinicaltrials.gov/api/v2/studies/{nctId}` with 0 discrepancies. See `output/registry_validation_report.md`.

Jupyter notebook execution evidence is stored separately in `output/jupyter_execution_report.md` so rerunning the pipeline does not overwrite it.

The automated checks validate file structure, filtering consistency, counts, score arithmetic, and exported-file reconciliation. They do not prove clinical relevance, source-record accuracy, sponsor identity consolidation, or commercial buying intent.
