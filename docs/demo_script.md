# Three-Minute Demo Script & Recording Plan

> **Note:** This is a ready-to-record script using the actual **29 December 2026** pipeline results (API data timestamp `2026-12-28T10:00:05`). No video has been recorded yet.

- **Target length:** ~2:55–3:05 (~430 spoken words at a calm, conversational pace)
- **Screen setup:** VS Code / editor open to `bf-labs-gtm-task/`, terminal ready, browser tab optional on `https://clinicaltrials.gov/study/NCT08010392`

---

## Shot-by-shot recording plan

| Time | Section | On-screen visual | Spoken script |
|---|---|---|---|
| **0:00–0:25** | 1. Intro & business problem | `README.md` top section ("Business problem and purpose") | "Hi, I'm Ayaan. This is my take-home submission for the BF Labs GTM Engineering Associate role. The problem is straightforward: if a commercial team wants to research biopharma companies running Phase 2 ulcerative colitis trials, manually scraping ClinicalTrials.gov is slow, mixes academic hospitals with industry sponsors, and leaves no audit trail. I built a reproducible Python pipeline that pulls live registry data, audits every exclusion, and outputs a transparent sponsor-research shortlist." |
| **0:25–0:55** | 2. Live API retrieval | `src/api_client.py` (pagination loop + `totalCount` check), then `output/run_metadata.json` lines showing `2026-12-28T10:00:05`, `385`, `pages_retrieved: 1` | "The pipeline hits the official ClinicalTrials.gov API v2 `/studies` endpoint with `query.cond=ulcerative colitis` and `filter.advanced=AREA[Phase]PHASE2`. The client follows every pagination token, rejects repeated tokens or malformed JSON, and fails loudly if the record count doesn't reconcile with the API's `totalCount`. In the run I executed on 29 December 2026—against ClinicalTrials.gov data timestamped 28 December—it retrieved all 385 matching records." |
| **0:55–1:30** | 3. Qualification & data quality | `src/data_processor.py` (`is_ulcerative_colitis`, `startDateStruct`), then quick cut to terminal showing `21 passed` and `15/15` validator checks | "Every record goes through strict qualification before deduplication: valid NCT ID, explicit ulcerative colitis in the listed conditions—never auto-qualifying from titles alone—and `PHASE2` in the phase array, while keeping Phase 1/2 and Phase 2/3 tagged separately. That leaves 360 qualifying trials across 234 unique lead sponsors, with 25 exclusions audited. Auditing real records also caught a subtle schema bug: API v2 uses `startDateStruct`, not `studyStartDateStruct`, which took start-date coverage from zero to 359 out of 360 trials. All 21 offline pytest tests and 15 snapshot checks pass." |
| **1:30–2:10** | 4. Sponsor ranking methodology | `src/config.py` (weights 30/35/25/10), then `output/industry_ranked_sponsors.csv` top 10 | "I also revisited the original 100-point ranking heuristic. It had two flaws: it double-counted recruiting trials inside active trials, and it added a flat 20-point bonus just for being an `INDUSTRY` sponsor. My updated heuristic removes both. It uses 30 points for total portfolio size capped at 10 trials, 35 for currently recruiting capped at 4, 25 for other active statuses excluding recruiting capped at 4, and 10 for recent updates within 730 days as a capped freshness count. The exact same formula scores both overall and industry-only views. At the top of the 129 industry sponsors: Eli Lilly at 58.50, Pfizer at 53.50, Takeda at 47.25—boosted by `NCT08010392`, a brand-new Phase 2 UC study posted just the day before retrieval—followed by Janssen at 47.00 and Sanofi at 46.50." |
| **2:10–2:38** | 5. Commercial value | `output/commercial_summary.md` (Sections A, B, C) | "To make the output immediately useful for GTM research, `commercial_summary.md` separates registry facts, derived metrics, and commercial hypotheses—like Tier-1 active portfolios, smaller recruiting biotechs such as Spyre Therapeutics, and missing signals such as budgets, CRO usage, and parent-company consolidation. Every claim links back to real NCT IDs so a reviewer can verify it in seconds." |
| **2:38–3:00** | 6. Limitation & handling | `output/registry_validation_report.md` (12 verified records + 14 manual-review candidates table) | "The biggest limitation is strict condition matching: 14 excluded records mention ulcerative colitis in their title without listing it in `conditions`. Rather than loosening the rule or hiding them, the pipeline exports all 14 for review. I checked each one against the official API: 7 clinically target UC, 6 need further verification, and 1 is actually pouchitis—and none are industry sponsors. I also independently matched 12 qualifying trials byte-for-byte against ClinicalTrials.gov with zero discrepancies. Thanks for watching." |

---

## Pre-recording checklist

- Increase editor font size to 15–16 pt and collapse unused sidebars.
- Confirm `output/industry_ranked_sponsors.csv`, `output/commercial_summary.md`, `output/registry_validation_report.md`, and `output/run_metadata.json` are open in tabs in the exact order shown above.
- Keep the tone direct: say clearly that scores are a **desk-research heuristic**, not proof of buying intent.
- Optional: open `https://clinicaltrials.gov/study/NCT08010392` in a browser tab if you want to flash the live Takeda record at 2:00.
