# Jupyter Notebook Execution Report

This report is stored separately from `output/data_quality_report.md` so rerunning `python main.py` or `scripts/validate_snapshot.py` never overwrites the execution evidence.

- **Notebook:** `clinical_trial_sponsor_intelligence.ipynb`
- **Execution command:** `python -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 --ExecutePreprocessor.kernel_name=python3 clinical_trial_sponsor_intelligence.ipynb`
- **Jupyter & stack versions:** `jupyter_core 5.9.1`, `jupyterlab 4.7.0`, `nbconvert 7.18.0`, `nbclient 0.11.0`, `nbformat 5.11.1`, `ipykernel 7.4.0`, `IPython 9.19.1` (isolated temporary virtual environment; project `requirements.txt` unchanged)
- **Python version & kernel interpreter:** Python `3.11.9` (`...\scratch\jupyter_venv\Scripts\python.exe`, kernelspec `python3`, `PYTHONNOUSERSITE=1`)
- **Execution date and time (UTC):** `2026-12-29T08:23:00Z` (pipeline retrieval recorded `2026-12-29T08:23:00.999191+00:00`)
- **Code cells executed:** **6 / 6** (sequential `execution_count` 1–6 from a fresh kernel)
- **Successful cells:** **6 / 6** (0 error outputs)
- **Live ClinicalTrials.gov API retrieval inside Jupyter:** Yes — retrieved `385/385` records across 1 page (`dataTimestamp: 2026-12-28T10:00:05`), produced `360` qualifying trials, `25` excluded records audited, `234` unique lead sponsors, `129` industry sponsors, `14` manual-review candidates, and `15/15` snapshot checks.
- **Complete end-to-end execution:** Yes — all outputs saved inside `clinical_trial_sponsor_intelligence.ipynb`.

## Errors encountered and resolved during execution

1. **Broken global user site-packages `IPython`:** The first execution against the host Python failed with `ModuleNotFoundError: No module named 'IPython.core.completer'` in `AppData\Roaming\Python\Python311\site-packages`. Resolved without modifying global packages by installing `jupyterlab`, `ipykernel`, `nbconvert`, and `requirements.txt` into a clean isolated temporary virtual environment, registering a `--sys-prefix` `python3` kernelspec, and executing with `PYTHONNOUSERSITE=1`.
2. **Uncaptured subprocess output:** Replacing `!python ...` shell magics with plain `subprocess.run(...)` initially prevented child `stdout` from appearing in notebook cell outputs. Updated Cells 3–5 to pass `capture_output=True, text=True, encoding="utf-8", errors="replace"` and print `stdout`/`stderr` explicitly so the full `pytest`, `main.py`, and validator outputs are preserved inside the notebook.

## Post-execution documentation refresh note

After updating `src/snapshot_validation.py` to reflect the completed manual review (7 confirmed qualifying in `output/manually_confirmed_uc_trials.csv`, 6 requiring further verification, 1 pouchitis non-qualifying) and moving this Jupyter evidence into its own file, `scripts/validate_snapshot.py` was rerun offline (no new live API call). The rendered Markdown output stored in Cell 5 of `clinical_trial_sponsor_intelligence.ipynb` was synced to match the updated `output/data_quality_report.md` byte-for-byte without repeating the 6-cell live API execution.
