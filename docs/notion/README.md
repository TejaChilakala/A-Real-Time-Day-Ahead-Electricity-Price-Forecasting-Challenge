# Notion export (Seminar Energiewirtschaft)

Snapshot of the Notion workspace "Seminar Energiewirtschaft"
(https://app.notion.com/p/41b79174e0aa8000af35e9cdf5b7eff0), exported 2026-12-08.
Since 2026-12-08 the documentation lives only in this folder; Notion is no longer maintained (decision Teja,
08.12.). The folder keeps its name because it started as the Notion export. See "Working in the repo" below.

| File | Notion page |
| --- | --- |
| [umsetzung_d3_d2.md](umsetzung_d3_d2.md) | Umsetzung D-3/D-2: Übersicht, https://app.notion.com/p/42a79174e0aa81d1b4a3f6d13ae8a0d0 |
| [input_variablen_je_cutoff.md](input_variablen_je_cutoff.md) | Input-Variablen je Cut-off (Übersicht), https://app.notion.com/p/42579174e0aa813bb310dce874c5b759 |
| [datenquellen.md](datenquellen.md) | Datenquellen, https://app.notion.com/p/42579174e0aa81f2a3e1e351abfabbf6 |
| [regionen.md](regionen.md) | Regionen, https://app.notion.com/p/42879174e0aa8182ba61f4e8fcc7f001 |
| [umsetzung_d1.md](umsetzung_d1.md) | Umsetzung D-1 (cut-offs 07 to 12), written in the repo from 08.12. (no Notion page) |
| [notizen.md](notizen.md) | Notizen, https://app.notion.com/p/42879174e0aa80a5beeeecdfdbba15a4 |
| [zwischenpraesentation_anderer.md](zwischenpraesentation_anderer.md) | Zwischenpräsentation anderer, https://app.notion.com/p/42a79174e0aa80068e1cc79a7fa68906 |
| [papers/README.md](papers/README.md) | Papers (10 summaries), https://app.notion.com/p/42579174e0aa8018ac38fa399b487905 |

Not included:
- 22 images embedded in "Umsetzung D-3/D-2" (Notion file uploads). The originals (PNG/SVG) are
  under `reports/`; the text next to each image names the script that produced it.
- Paper originals and slides (copyright); only the summaries are here.

Format: Notion-flavoured Markdown as returned by the Notion API (HTML tags such as `<b>`, `<callout>`,
`<table>` kept), as exported; new files may use plain Markdown.

## Working in the repo

- Read the matching file here before a task, exactly as the Notion page was read before.
- Record new decisions and results in these files (same thematic structure, no chronological log),
  in the same commit as the code they describe. Numbers only from scripts in the repo.
- New figures: save under `reports/` and link the file path instead of uploading.
- The repo is the only source of truth; the Notion pages are a frozen snapshot of 07.12./08.12. and are not updated.

## Project overview (figures and page)

`scripts/analysis/build_overview.py` (11.12.2026) collects the key numbers from the existing result JSONs under
`reports/`, counts data coverage from `data/training/` and the live submissions from `results/live/`, and writes
`reports/overview/`: `overview.json` (every number with its source), `index.html` (self-contained overview page,
template `scripts/analysis/overview_template.html`), `pipeline.svg` and six figures as PNG + SVG for the thesis:
`information_matrix`, `cutoff_ladder_point`, `cutoff_ladder_quantile`, `hypothesis_a_steps`, `data_coverage`,
`live_status`. It computes no new results; re-run it after new backtests or live days:

    python scripts/analysis/build_overview.py

Caveats as everywhere: backtest numbers have in-sample character; D-1_10 is the order of 09.12. (09 + MaxBex);
D-3 quantile NN in its live configuration (trend + gas, chosen exploratively on the seen test days).
