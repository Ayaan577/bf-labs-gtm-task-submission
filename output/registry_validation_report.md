# Registry Validation Report

- **Verification date:** 2026-12-29
- **API endpoint:** `https://clinicaltrials.gov/api/v2/studies/{nctId}`
- **API version:** `2.0.5`
- **ClinicalTrials.gov data timestamp:** `2026-12-28T10:00:05`
- **Qualifying records independently verified:** 12 (0 mismatches)
- **Manual-review candidates individually verified:** 14 (0 `INDUSTRY` sponsors)

This report records direct, per-study verification against the official ClinicalTrials.gov API v2 single-study endpoint. Automated unit tests and snapshot reconciliation checks do not replace verifying real registry records.

## 1. Independent verification of qualifying trials (12 records)

The sample covers the top 5 industry sponsors, all 6 observed `lead_sponsor_class` values (`INDUSTRY`, `OTHER`, `NIH`, `OTHER_GOV`, `FED`, `NETWORK`), all 3 observed Phase 2 classifications (`PHASE2`, `PHASE1/PHASE2`, `PHASE2/PHASE3`), active/recruiting/not-yet-recruiting/completed/unknown statuses, and a multi-condition basket trial.

**Fields checked on every record:** `nct_id`, `brief_title`, `conditions`, `phases`, `lead_sponsor_name`, `lead_sponsor_class`, `overall_status`, `last_update_posted_date`, `study_start_date`, `primary_completion_date`.

| NCT ID | Selection rationale | Lead sponsor (class) | Phases | Status | Last update | Start date | Result |
|---|---|---|---|---|---|---|---|
| NCT07415044 | Top #1 industry, recruiting | Eli Lilly and Company (INDUSTRY) | PHASE2 | RECRUITING | 2026-12-04 | 2026-03-26 | Exact match |
| NCT07470879 | Top #2 industry, recruiting | Pfizer (INDUSTRY) | PHASE2 | RECRUITING | 2026-12-04 | 2026-05-28 | Exact match |
| NCT08010392 | Industry (#6), upcoming (`NOT_YET_RECRUITING`) | Takeda (INDUSTRY) | PHASE2 | NOT_YET_RECRUITING | 2026-12-28 | 2027-03-22 | Exact match |
| NCT04033445 | Industry (#3), Phase 2/3 | Janssen Research & Development, LLC (INDUSTRY) | PHASE2, PHASE3 | ACTIVE_NOT_RECRUITING | 2026-11-04 | 2019-09-26 | Exact match |
| NCT06975722 | Industry (#4), active non-recruiting | Sanofi (INDUSTRY) | PHASE2 | ACTIVE_NOT_RECRUITING | 2026-12-21 | 2025-07-07 | Exact match |
| NCT07333716 | Academic, recruiting | Tanta University (OTHER) | PHASE2 | RECRUITING | 2026-01-29 | 2026-01-26 | Exact match |
| NCT00004810 | NIH class | National Center for Research Resources (NCRR) (NIH) | PHASE2 | COMPLETED | 2005-06-24 | 1996-06 | Exact match |
| NCT03104036 | OTHER_GOV class | Institute for Clinical and Experimental Medicine (OTHER_GOV) | PHASE2 | COMPLETED | 2021-10-01 | 2017-06-19 | Exact match |
| NCT01296841 | FED class | VA Palo Alto Health Care System (FED) | PHASE2 | COMPLETED | 2017-03-03 | 2009-10 | Exact match |
| NCT03944447 | NETWORK class | OMNI Medical Services, LLC (NETWORK) | PHASE2 | UNKNOWN | 2022-06-02 | 2018-12-01 | Exact match |
| NCT04353791 | Industry, Combined Phase 1/2 | Oncostellae S.L (INDUSTRY) | PHASE1, PHASE2 | COMPLETED | 2023-01-13 | 2020-09-16 | Exact match |
| NCT07223424 | Multi-condition basket study | Diwakar Davar (OTHER) | PHASE2 | RECRUITING | 2026-04-16 | 2025-11-04 | Exact match |

**Summary:** 12/12 records matched ClinicalTrials.gov API v2 exactly across all 10 checked fields (0 discrepancies).

## 2. Discrepancy discovered and resolved during audit

- **Issue:** In the previous 16 December 2026 snapshot, `study_start_date` was blank for **0/359** qualifying trials. Inspection of the live API v2 `statusModule` schema showed the field is named `startDateStruct`, not `studyStartDateStruct`. The unit test fixture (`tests/conftest.py`) used the same incorrect field name, masking the bug.
- **Resolution:** Updated `src/data_processor.py` and `tests/conftest.py` to read `statusModule.startDateStruct.date`. On the 29 December 2026 snapshot, `study_start_date` is populated for **359/360** trials (the single blank record, `NCT00259571`, has no start date in ClinicalTrials.gov).

## 3. Manual-review candidates (all 14 records verified)

These 14 records were excluded by the strict automated condition rule because their `conditions` field does not explicitly name ulcerative colitis, while their titles do mention it. All 14 match the count from the 16 December 2026 audit (no missing or added candidates). Every record was retrieved directly from `https://clinicaltrials.gov/api/v2/studies/{nctId}` on 2026-12-29.

**Disposition summary:**
- **Qualifies** (clinically UC; excluded from automated dataset only because `conditions` lists broader `Inflammatory Bowel Diseases`): **7**
- **Requires further manual verification** (UC strongly implied by title, arms, outcome, or exclusion text, or acute subset unclear from registry entry): **6**
- **Does not qualify** (primary condition is post-surgical pouchitis, not active UC): **1**
- **Industry sponsors affected:** **0 of 14** (all 14 have `lead_sponsor_class == OTHER`). `industry_ranked_sponsors.csv` is unaffected.

| NCT ID | Title | Listed conditions | Phase | Lead sponsor (class) | Status | Registry evidence | Disposition | Reason |
|---|---|---|---|---|---|---|---|---|
| NCT07349472 | Pentoxifylline in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Ihab Elsayed Hassan (OTHER) | RECRUITING | Summary defines UC; inclusion criteria require "Mild and moderate UC patients". | Qualifies | Clinically UC; excluded by strict condition rule because sponsor tagged only broader IBD. |
| NCT06201793 | Minocyclin in Ulcerative Colitis as Added on Therapy | Inflammatory Bowel Diseases | PHASE2 | Mostafa Bahaa (OTHER) | COMPLETED | Summary discusses UC; inclusion requires "Mild and moderate UC patients diagnosed and confirmed by endoscope". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05988528 | Clinical Study to Evaluate the Possible Efficacy of Nifuroxazide in Patient With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2, PHASE3 | Mostafa Bahaa (OTHER) | COMPLETED | Summary discusses UC; inclusion requires "Mild and moderate UC patients diagnosed and confirmed by endoscope". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05986136 | Dapagliflozin in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2, PHASE3 | Mostafa Bahaa (OTHER) | COMPLETED | Summary discusses IBD/UC; inclusion requires "Mild and moderate UC patients diagnosed and confirmed by endoscope". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05753267 | Fenofibrate in Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2, PHASE3 | Tanta University (OTHER) | COMPLETED | Inclusion requires "Mild and moderate UC patients diagnosed and confirmed by an end[oscope]". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05781698 | Repurposing Fenofibrate in Modulating AMPK/NLRP3 Inflammasome in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Inclusion requires "Mild and moderate UC patients diagnosed and confirmed by endoscope". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05574387 | Metformin as Added on Therapy in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | RECRUITING | Summary discusses UC; inclusion requires "Mild and moderate UC patients diagnosed and confirmed by the endoscop[e]". | Qualifies | Clinically UC; omitted explicit UC tag in `conditions`. |
| NCT05567068 | Atorvastatin Efficacy and Safety in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Arms test mesalamine +/- atorvastatin; exclusion mentions "severe UC", but inclusion omits explicit UC diagnosis. | Requires further manual verification | Likely mild-to-moderate UC, but inclusion criteria do not explicitly name UC. |
| NCT05575505 | Phosphodiesterase Inhibitors, Pentoxifylline, as Adjunctive Therapy in Patients With Ulcerative Colitis. | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Summary describes UC; primary outcome is Mayo Score Index; exclusion mentions "severe UC"; inclusion omits explicit UC. | Requires further manual verification | Mayo Score and mesalamine strongly imply UC, but inclusion text does not explicitly require it. |
| NCT05561062 | Atorvastatin in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Summary describes UC; mesalamine arms; exclusion mentions "severe UC"; inclusion omits explicit UC. | Requires further manual verification | Likely mild-to-moderate UC, but inclusion text does not explicitly require it. |
| NCT05558761 | Pentoxifylline as Adjunctive Therapy in Patients With Ulcerative Colitis | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Summary describes UC; mesalamine arms; exclusion mentions "severe UC"; inclusion omits explicit UC. | Requires further manual verification | Likely mild-to-moderate UC, but inclusion text does not explicitly require it. |
| NCT05553704 | Metformin in Patients With Ulcerative Colitis Treated With Mesalamine | Inflammatory Bowel Diseases | PHASE2 | Tanta University (OTHER) | COMPLETED | Summary describes UC; primary outcome is partial Mayo Score Index; exclusion mentions "severe UC"; inclusion omits explicit UC. | Requires further manual verification | Partial Mayo Score and mesalamine strongly imply UC, but inclusion text does not explicitly require it. |
| NCT04979832 | GM-CSF, Fosfomycin and Metronidazole for Pouchitis in Ulcerative Colitis Patients After Restorative IPAA Surgery | Pouchitis | PHASE1, PHASE2 | Zealand University Hospital (OTHER) | UNKNOWN | Condition is `Pouchitis`; inclusion requires previous UC diagnosis, IPAA surgery, and current pouchitis. | Does not qualify | Primary treated condition is post-surgical pouchitis, not active ulcerative colitis. |
| NCT02922374 | Ulcerative Colitis Endoscopic Index of Severity and Fecal Calprotectin to Predict the Reaction to Corticosteroids of Acute Severe Ulcerative Colitis | Acute Severe Colitis (ASC) | PHASE1, PHASE2 | Jinling Hospital, China (OTHER) | UNKNOWN | Condition is `Acute Severe Colitis (ASC)`; keywords list `acute severe colitis`; inclusion requires ASC by Truelove and Witt's criteria without explicitly excluding non-UC etiologies. | Requires further manual verification | Likely ASUC subset, stale `UNKNOWN` record last updated 2016-10-24. |

These candidates remain **excluded** from the primary automated CSV outputs (`qualifying_trials.csv`, `ranked_sponsors.csv`, `industry_ranked_sponsors.csv`) so the automated pipeline stays strictly rule-based and reproducible without ad-hoc title overrides. The 7 individually confirmed qualifying records (`OTHER` class) are also exported separately to `output/manually_confirmed_uc_trials.csv` for reference.

## 4. Live delta since the 16 December 2026 snapshot

- Total API records increased from **384** to **385** (qualifying trials **359** to **360**).
- Notable new record: **`NCT08010392`** (*A Study of Mezagitamab in Adults With Ulcerative Colitis (UC) in China*, sponsor: **Takeda**, `INDUSTRY`, `PHASE2`, `NOT_YET_RECRUITING`, first posted and last updated **2026-12-28**, estimated start **2027-03-22**).
- Trials updated within the rolling 730-day window shifted from **138** to **137** as older records aged past the 2026-12-29 cutoff.
