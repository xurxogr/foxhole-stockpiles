<!-- Generated: 2026-11-03 | Branch: main | Token estimate: ~850 -->

# Dependencies & External Tools

Source of truth: `pyproject.toml`. Python **3.12+**.

## Runtime dependencies

| Package | Min | Role |
|---|---|---|
| numpy | 2.5.5 | arrays / image buffers |
| pillow | 13.0.0 | image I/O + **screen grab** (`ImageGrab`) + drawing of the stockpile images |
| pydantic | 2.14.4 | models / validation |
| pydantic-settings | 2.16.4 | env + file config |
| platformdirs | 4.16.0 | platform config dir |
| pyperclip | 1.11.0 | clipboard reads |
| typer | 0.29.5 | CLI framework (`fs`, `fs-tools`) |
| **pywinctl** | **0.4.1** | **window detection (find the Foxhole window); Windows-only `capture` extra** |
| **pynput** | **1.8.2** | **global capture hotkey; Windows-only `capture` extra** |
| **fs-ocr** | 1.1.1 | external Rust OCR engine (replaces in-repo `fs_ocr`) |
| **fs-sav** | 0.4.2 | Rust `.sav` parser |
| **fs-assets** | 0.5.2 | Rust game-asset tools: catalog + icon-template DB (CLI `fs-assets`; backs the `fs_tools` GUI) |
| google-api-python-client | 2.204.1 | Google Sheets output handler |
| google-auth-httplib2 | 0.4.4 | Google auth transport |
| google-auth-oauthlib | 1.6.0 | Google OAuth installed-app flow |
| httplib2 | 0.32.1 | Google API transport |
| PySide6 | 6.12.1 | desktop GUI (LGPL) |
| httpx | 0.29.0 | async HTTP (webhooks) |

**Removed in the server-removal refactor:** `fastapi`, `uvicorn[standard]`,
`python-multipart`, `jinja2`, `slowapi`.
**Removed since:** `opencv-python-headless` + `pytesseract` (OCR/matching moved
into the `fs-ocr` Rust engine), `discord-webhook` (notifications stack dropped).

## Sibling / external Rust packages

- **fs-ocr** (PyPI `fs-ocr>=1.1.1`) — the OCR engine. `StockpileScanner`,
  `ScanConfig`, `Stockpile`, `StockpileItem`. Backs `services/scanner.py`.
- **fs-sav** (PyPI `fs-sav>=0.4.2`) — backs `services/sav_parser.py`.
- **fs-assets** (PyPI `fs-assets>=0.5.2`) — reads the game `.pak` directly to
  build the catalog (`build_catalog`) and the icon-template DB (`add_mod`,
  `modify_icon`, `read_templates`, `database_statistics`, `pak_coverage`).
  Result shapes are in `fs_assets.types`. Replaced the Python engine in
  `fs_tools` (the `fs-tools` `extract-assets`/`generate-templates`/`build-db`/`add-mod`
  subcommands are gone).
  CLI: `build-catalog`, `add-mod`, `check-paks`, `modify-icon`.

## External binaries

| Tool | Required for | Platform | Integration |
|---|---|---|---|
| **Tesseract OCR** (5.x) | **Chinese OCR only** — `fs-ocr` handles quantities and all other languages itself; install Tesseract + `chi_sim` data to scan Chinese | any | optional (Chinese only) |

No PAK/asset tools are needed: repak, umodel and UAssetGUI are no longer used
(the `external_tools` config section was dropped in v16).

## Capture & platform notes

Screenshot capture (`services/capture.py`) needs `pywinctl` + Pillow's
`ImageGrab` and an active, non-minimized Foxhole window (title `War*`). The libs
are imported lazily and raise `CaptureError` where unavailable (e.g. headless
Linux) — capture is effectively a Windows/desktop feature, and global hotkeys need
Windows plus the `capture` extra, while SAV, clipboard and CLI scan work everywhere.

## Google Sheets integration

`handlers/sheets.py` (`SheetsOutputHandler`) appends rows via the Sheets v4 API.
OAuth installed-app flow; token cached at `~/.fs_token`. Config in
`sections/output/sheets_handler.py`. `row_format` is a comma-list DSL
(`timestamp`, `structure_type`, `region`, `structure_x/y`, `stockpile_name`,
`item_code_name`, `item_display_name`, `item_quantity`, `item_crated`, …).

## Dev dependencies (`[project.optional-dependencies] dev`)

pytest 9.1.1 (+ asyncio 1.4, cov 7.1, xdist 3.8, qt 4.5), mypy 2.1 (strict),
ruff 0.15.19, pre-commit 4.6. Extras: `build` (pyinstaller 6.0), `capture` (Windows).

**Quality gates:** `ruff check` / `ruff format`; `mypy foxhole_stockpiles fs_tools`
(strict, pydantic plugin); `pytest` (≥80% coverage, `--cov=foxhole_stockpiles --cov=fs_tools`).

## Entry points (`pyproject.toml`)

```
[project.scripts]
fs        = foxhole_stockpiles.cli.app:main      # scan/gui/sav/clip
fs-tools  = fs_tools.cli:main
[project.gui-scripts]
fs-gui       = foxhole_stockpiles.gui.app:launch_gui
fs-tools-gui = fs_tools.gui:run_gui
```

Packaging: `tool.setuptools.packages.find` includes `foxhole_stockpiles*` +
`fs_tools*` (excludes `fs_tools.tests*`).

## Build / dev scripts (repo root, not packaged)

- `build_fs.py` — PyInstaller build of `fs.exe` (`--onefile --windowed`,
  `--collect-submodules foxhole_stockpiles`; bundles i18n translations).
- `tools/` — `sync_stockpile_translations.py`, `update_dependencies.py`.

## Config examples

```jsonc
// <platform config dir>/foxhole-stockpiles/ (legacy ~/.fs_config is moved there)
{ "config_version": 19,
  "scanner": { "database_path": "...templates.h5", "capture_key": "F9", "confidence_gap": 0.0 },
  "output": { "handlers": [ /* console/file/webhook/return/sheets */ ] },
  "sav_processing": { /* save dir / map data resolution */ } }
```
```bash
FS_SCANNER__DATABASE_PATH=/path/to/db.h5
FS_SCANNER__CAPTURE_KEY=F9
```

## Licensing

Project MIT. Deps MIT/BSD/Apache; PySide6 LGPLv3.

## Key files
1. `pyproject.toml` — declarations + entry points
2. `services/scanner.py` — external `fs-ocr` binding
3. `services/capture.py` — pywinctl/Pillow window capture
4. `handlers/sheets.py` — Google Sheets integration
