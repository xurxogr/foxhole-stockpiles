# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.4.1] - 2026-12-24

### Changed
- **Catalog and icon database updated for the game version of December 17**, with its 19 new
  items, vehicles and ammunition.
- **Every time is in UTC.** Screenshots used the time of the computer and `.sav` files UTC, with
  nothing to tell them apart. What receives your webhooks will see the time of the screenshots
  change. Images say it, and the `timestamp_datetime` column of Google Sheets is now a date
  the sheet understands.
- fs-assets 0.5.2, fs-ocr 1.1.1 and fs-sav 0.4.2.
- The rest of the dependencies updated to their latest versions.

### Fixed
- **Crates of every aircraft are recognised.** Only those of the scout planes were: the
  catalog marked the rest as not cratable, so the database had no icon for their crates.
- **Scanning the same screenshot always gives the same items.** One at the start of the list,
  usually Maintenance Supplies, was sometimes read as a tank (fs-ocr 1.1.1).
- **Reserves copied from the game are reserves.** They were taken for public stockpiles: outputs
  without public stockpiles did not receive them, and Google Sheets and images called them
  "Public". The time of a copy was also wrong in Google Sheets outside UTC.
- **A screenshot that waits to be sent is not lost** when another one of the same type and name
  arrives, such as the public seaport of another town.
- A stockpile that a webhook refuses (HTTP 400, 413 or 422) no longer holds back the ones after
  it until the next start.
- **fs and fs-tools no longer undo each other's settings.** Saving in one of them wrote back
  everything it had loaded, also what the other one had changed since then.
- The window of an output warns about a value that is not valid, such as a webhook address
  without `https://`, instead of closing and losing what was typed. Editing a CSV output keeps
  its `include_header`.
- **Changing the settings applies them to what is running.** The old hotkeys, outputs and
  monitors went on until you stopped and started. Closing the settings without changes no longer
  forgets what an output still had to receive, and a database built again at the same path is
  loaded.
- **Hotkeys that looked armed and did nothing.** Page Up, Page Down, Insert, Delete, Return,
  Print and media keys work, and also `+`. A key that cannot be used, such as the digits of the
  keypad, is refused when you choose it. Two methods can share a key, and one bad key no longer
  stops the rest.
- The activity feed shows why a scan could not start and which outputs failed, which only the log
  did.
- **fs-tools: closing or crashing with two processes at once.** An import could be started again
  while it was running, and choosing another screenshot or database while one was loading closed
  the application.
- fs-tools: the screenshot given to the debug command is opened, a cancelled build is reported
  once, a failed one is not called cancelled, the crate filter works without unchecking "All",
  the match controls keep the focus, a replaced icon is no longer shown as it was, windows
  already open use the new settings and closed ones free their memory.
- **`--config` uses only that file.** It was mixed with your own configuration, so a scan could
  end in your outputs, and an old file was not upgraded. Images are now drawn with the icons of
  `--config` and `--database`.
- `fs scan --output-destination webhook` and `sheets` send to those outputs of the configuration
  instead of printing the result.
- Google Sheets: spaces in the row format are accepted, and an unknown column is reported instead
  of moving the rest to the left.
- A new catalog is used without restarting.
- A log level, format or file that is not valid no longer stops the program.
- The languages were missing when installed as a Python package or started from another folder.
- Stopping a monitor, or quitting, does not wait for the next check of the file.
- The interface tab of the settings opens in your language.
- An output is not called when its filter leaves out everything.
- A stockpile whose name was too long for a file name stopped the image output until the
  next start. Long names are cut in paths, and an image that cannot be saved no longer
  holds back the rest.
- Configurations written by a test build that kept the time of the last Discord post are
  migrated instead of rejected.
- `fs-tools` says why the configuration cannot be loaded, instead of **File → Configuration**
  doing nothing.

## [1.4.0] - 2026-11-07

### Added
- **Choose the stockpiles of each output.** Every output, not only images and Discord, can
  leave out public stockpiles (all of them, or only those of seaports, storage depots and
  aircraft depots, where the reserves are what matters) and receive the rest grouped: all of
  them, those of one hex or those of one place. Two outputs can receive the same send
  differently. See [Configuration](docs/configuration.md#choosing-the-stockpiles-of-each-output).
- **Help with placeholders.** A `?` button beside the file and image paths and the Discord
  message lists the placeholders they accept. See [Placeholders](docs/configuration.md#placeholders).

### Changed
- Grouping of the `image` and `discord` outputs moved to the settings shared by every output,
  as `grouping`, and their headline is gone. Existing configurations are migrated.
- Dependencies updated to their latest versions.
- **The same placeholders everywhere.** Paths now also accept `{name}`, `{type}`,
  `{ingame_timestamp}`, `{item_count}` and `{total_items}`, and the Discord message `{coords}`
  and the parts of the date. `{stockpile_name}` and `{stockpile_type}` still work.
- `{hex}` in a path is now the name of the hex, such as `Westgate`, instead of its code.
- **Merges are named after what they share.** By location, a merge is named after its hex and
  town, such as `Westgate - Lord's Mouth`, or after its hex and position, such as
  `Westgate - X: 0.46 Y: 0.66`, when its town is not known, instead of its type.
- **Stockpiles know their town**, as `town` in the data outputs. One copied from the game keeps
  the town the copy names; one from a save file, which has none, takes the nearest named place
  of the map of its hex, as the game does. The places come from the game files, through the new
  `fs-tools import-map-locations`.
- fs-assets 0.5.0.

## [1.3.0] - 2026-11-07

### Added
- **Stockpiles as images.** The new `image` output saves a picture of each stockpile, with
  the icon of each item, and the new `discord` output posts them to a channel through a
  webhook. Each output chooses its language, headline, icon mod and font, and can group the
  stockpiles of a send into one image: all of them, those of one hex or those of one place.
  See [Images and Discord](docs/images-and-discord.md). Based on the work of Gabylot.

### Changed
- `fs.exe` now includes `fs-assets`, which reads the icons, so it is somewhat larger.

### Fixed
- **Tech of every Safe House.** Save files now report it for all of them (fs-sav 0.4.1),
  and it is no longer rejected for the ones that were not recognised as bases.

## [1.2.0] - 2026-11-03

### Added
- **Save files now keep more stockpile data:** base tech, factory orders, and
  refinery orders and storages are included in the output.
- **Busy save files are retried.** A save the game is still writing no longer fails
  the read straight away.

### Changed
- **Catalog and database tooling now runs on `fs-assets`.** `fs-tools` no longer needs
  repak, umodel or UAssetGUI, the `external_tools` setting is gone (config schema v16,
  migrated automatically), and the `fs-tools` `extract-assets`, `generate-templates`,
  `build-db` and `add-mod` commands are replaced by the `fs-assets` CLI.
- **Screen capture and global hotkeys ship only on Windows**, through the `capture`
  extra when installing from source. `fs.exe` includes them.
- **Catalog and icon database updated for Foxhole Update 67.** Some item codes in the
  output change: Rare Materials is now `FacilityMaterials12` (was `RareMaterials`),
  and the Zeal and Bolas emplacements are now `EmplacedAAC` and `EmplacedAAW` (were
  `EmplacedAircraftC` and `EmplacedAircraftW`). Anything reading those codes must
  be updated.
- **`fs-assets` 0.3.2 is now the minimum version.**

### Fixed
- **Configured hotkeys are no longer reported as missing.** Where global hotkeys are
  unavailable, the app now says so instead of asking you to set up a method.
- **Encampment and Safe House no longer have each other's type code.** Screenshots
  and clipboard data reported Encampment as `GarrisonStation` and Safe House as
  `ForwardBase1`. They now use the same codes as the game and save files, so the
  `type` and the stockpile key of these two structures change in the output.
- **More bases accept their tech tree from save files.** `GarrisonStation2`,
  `TownCLargeGarrisonGS1`, `RelicBase2` and `RelicBase3` were rejected.
- **One unreadable stockpile no longer loses the whole save file.** The error is
  logged and every other stockpile is processed as usual. If only its tech,
  refinery or factory orders are invalid, the stockpile is kept without them and
  with the error in its `errors`; if its other data is invalid, it is left out.
- **The clipboard recognizes more stockpile type names.** Aircraft Depot in every
  language besides English, plus the current Chinese Storage Depot, Portuguese
  Keep and German Town Base names.
- **Webhook URLs and tokens no longer reach the logs.** Each request logged its
  full URL, which for Discord is the secret itself, and an invalid configuration
  printed its token in the error. Set the `httpx` logger to `INFO` to see requests.
- **Stockpile names can no longer write files outside the output folder.** A name
  such as `..` moved the file up a level. Characters and device names Windows
  refuses are also replaced, so `{stockpile_name}` can change for those names.
- **Stockpiles with a dot in their name no longer overwrite each other's file.**
  `base.v2` and `base.v3` were both saved as `base.json`.
- **Spreadsheet output no longer lets data run as a formula.** Region and type
  values were written to Google Sheets as they came, and a leading space could
  hide a formula from the check in Sheets and CSV/TSV output.
- **Google Sheets recovers from a revoked token** by asking to authorize again, and
  stops waiting after 5 minutes if the browser window is closed. A broken
  configuration is now reported without opening the browser.
- **Saving the configuration can no longer corrupt it**, even if the disk fills up
  or the app is killed halfway.
- **Monitoring no longer leaks a connection for each webhook batch.**
- **An oversized image is reported as unreadable** instead of ending the scan with
  an error. Scans now read PNG, JPEG, BMP and WebP only.
- **`fs clip` keeps monitoring after a failed clipboard read**, as the GUI already did.
- **Capture only targets the game window.** Another application whose title starts
  with "War", such as Warframe, is ignored.
- **The SAV monitor no longer reports unchanged stockpiles as changed**, nor every
  stockpile as new after failing to read the save file when it starts.
- **The Google Sheets dialog accepts a link without a trailing slash**, saves it
  without surrounding spaces, and focuses the credentials field when that path is
  invalid.
- **A translation with malformed placeholders no longer raises an error**; it is
  shown as written and logged.

### Security
- **Pillow updated to 13.0**, which fixes several image decoding vulnerabilities.
- **Releases are built from locked dependencies**, and CI actions are pinned to
  exact commits.
- **A warning is logged when a webhook token is sent over plain HTTP** to another
  machine.

## [1.1.0] - 2026-07-14

### Added
- **Catalog and template database updated to game Update 65.**
- **Catalog field rules**: the catalog builder can now trim the built catalog
  down to just the fields you need (a "Full" or slimmer "FS" preset, or your
  own custom rules), with an editor dialog in the GUI.
- **Download buttons for the catalog and template database**, so users can
  grab the ones they need straight from the GUI.
- **Activity feed**: the capture panel now shows a friendly, readable feed of
  scan results, capture start/stop, and webhook/return responses, replacing
  the raw log table.
- **Unified capture controls**: one button now starts and stops OCR, SAV, and
  clipboard capture/monitoring together, with a status label per method.

### Changed
- **Webhooks use a `header` auth option** instead of the old `forward` option
  (which no longer made sense once server mode was removed).
- **The config file now lives in the standard per-OS app-data location**
  instead of a hardcoded home-directory file; existing configs migrate
  automatically.
- **Webhook responses are handled as a list of messages**, since a webhook can
  reply with one message or several.
- README refocused on end users, with advanced/developer docs split out into
  `docs/advanced.md`.
- Lots of internal refactoring for readability and maintainability, with no
  user-facing behavior change.

### Fixed
- **Formula injection in CSV/TSV and Google Sheets exports** is now blocked.
- **Webhook URLs are restricted to `http(s)`**, and logged responses are
  truncated.
- **Webhook tokens can be supplied via an environment variable**, so they
  don't need to be exposed on the command line.
- **Hardened file handling against path traversal** during PAK extraction and
  icon/output-path handling.
- **Config and token files are now restricted to owner-only permissions.**
- Silent capture-hotkey failures are now logged instead of ignored.
- A few data-corruption edge cases from unintended in-place mutation were
  fixed.

## [1.0.0] - 2026-06-24

### Added
- **Local screenshot capture**: a configurable global hotkey captures the
  active Foxhole window and scans it in-process, routing the result to the
  configured output handlers.
- **Google Sheets output handler.**
- **Clipboard stockpile scanning**: parses a stockpile list copied from the
  in-game UI into structured stockpiles, available from the GUI and the
  `fs clip` command.
- **Stockpile faction** is now included in the output when the source
  provides it (SAV files, OCR, or inferred for clipboard scans).

### Changed
- **OCR now runs through the external `fs-ocr` engine** instead of an in-repo
  implementation.
- **Stockpile types are no longer limited to a fixed list**: unrecognized
  types from new game updates are now preserved instead of being dropped.
- **SAV processing now sends all stockpiles to the output handlers together**,
  fixing file outputs being overwritten down to a single stockpile.
- **Upgraded the `.sav` parser**, fixing stockpile-type detection and adding
  the controlling faction to its output.
- **Merged the configurable input sections into a single GUI tab.**

### Fixed
- **Clipboard parsing** now uses a stable, language-independent stockpile
  code instead of the localized display name.
- **Faction parsing from `.sav` files** no longer misreads every stockpile as
  neutral.

### Removed
- **The GUI configuration levels** (basic/advanced/developer): all settings
  tabs are now always visible.
- **The `notifications` config section and the Discord notifier**, which was
  never actually wired up. Send scans to Discord via a webhook output handler
  instead.
- **Dead `fs scan` flags and legacy command aliases** that had no effect.
- **The `stockpile_types` config section**: stockpile-type detection now
  happens inside the external OCR engine.
- **Several dead scanner settings** and their corresponding `fs scan` flags.
- **The REST server and everything around it** (API endpoints, web UI, Docker
  deployment): scanning is now local-only.

## [0.4.0] - 2026-01-27

### Added
- **GUI Application**: Full-featured graphical interface with multiple panels
  - Server panel for start/stop control with status monitoring
  - Configuration dialog with tiered settings (Basic/Advanced/Developer)
  - Database builder for importing PAK files with validation and progress tracking
  - Catalog builder option under File menu
  - Database information menu showing mods and templates per resolution
  - Minimize to system tray on close
- **Internationalization (i18n)**: Translation support for the GUI (does not cover logging or CLI)
- **Web Frontend**: Minimalistic web interface to scan stockpiles and view results as a table
  - Save results as JSON and TSV formats
- **Catalog Builder Command**: `fs catalog` command to build catalog from PAK files
- **Mod Import Command**: `fs mod` command to automate importing mod PAK files into a database
- **Multiple Output Handlers**: Configure multiple output handlers, each with its own type
  - CSV and TSV format output support
  - Placeholders in file path for file output handlers
  - First handler that returns data provides the response
- **Stockpile Types**: Added Aircraft Depot and Underground Fortress to valid stockpile types
- **Database Visualizer**: Moved from tools/ to GUI application

### Changed
- GUI and server libs are now part of the default library installation
- Notifier usernames now display as "FS (xxx)" instead of just "xxx"
- Database path is now configurable in the database builder
- Workers option added to database builder (0 = autodetect)

### Fixed
- **Template Builder**: Don't create crate versions for items that can't be crated
- **GUI**: Fixed crash when closing window immediately after opening (Qt signals cleanup)
- **Path Fixes**: Fixed paths for tools when one is WSL and the other is Windows
- **Notification Fixes**:
  - Server stop notification now sent on GUI close by waiting for server thread
  - Notifications sent in correct order
  - Fixed duplicate notification handlers on server stop/start
  - Fixed sending stop server notifications

### Development
- Force wheel version to be >=0.46.2 due to vulnerabilities
- Updated libraries to latest versions
- Improved test coverage
- Mock Discord webhook in tests to prevent sending real messages
- Removed GUI from CI testing (tested locally only)
- Updated dependabot configuration

## [0.3.1] - 2025-12-24

### Fixed
- Windows executable not executing when run from command line (added missing entry point guard to fs.py)

## [0.3.0] - 2025-12-24

### Added
- **HDF5 Database Format**: Migrated from pickle to HDF5 for 20-40% memory reduction and faster loading
- **Memory Monitoring System**: Complete profiling with `/memory/stats` and `/memory/gc` API endpoints, automatic trimming after each scan
- **Git Version Tracking**: Startup logs show commit hash, date, and dirty status (baked into Docker images at build time)
- **Match Quality Statistics**: Scan logs include unique vs alternative matches to assess detection confidence
- **Notification System**: Discord webhooks for scan events with customizable message templates
- **Python 3.13 Support**: Docker images support both Python 3.12 and 3.13
- **jemalloc Integration**: Reduces memory fragmentation by 20-40 MB
- **Configurable Template Cache**: Control resolution database caching (0-16, default: 16 = all)
- **Multi-language OCR**: API and CLI support for specifying language (English, Portuguese, French, German, Russian, Chinese)
- **Confidence Gap Setting**: Configure threshold for returning alternative match candidates
- **Performance Documentation**: Detailed metrics in README (99.99% detection rate, 1-2s scan time)

### Changed
- **BREAKING**: Database format from .pkl to .h5 - existing databases must be regenerated with `fs generate-templates`
- **BREAKING**: Language, faction, and mod are now method parameters instead of global scanner settings
- **Configuration**: Split into logical sections (api, scanner, notifications, output) with separate format/destination settings
- **Architecture**: OCRCoordinator and OutputCoordinator are now stateless singletons for better memory efficiency
- **Early Exit Threshold**: Now defaults to 0.0 (disabled) for maximum accuracy instead of early termination
- **Memory Management**: Webhooks use persistent connections, automatic gc.collect() + malloc_trim() after scans

### Performance
- **Memory**: ~200 MB baseline, ~400 MB peak (27.5% faster scans, 20-40% less memory)
- **Detection**: 99.99% rate (4 undetected / 27,538 items in production)
- **Confidence**: 97.89% average (based on 1,000+ production scans)
- **Speed**: 1-2s per scan on consumer hardware (6+ cores)

### Documentation
- Added performance metrics and system requirements to README
- Added fs_config examples for different deployment scenarios
- Updated Docker documentation with Python 3.13 and jemalloc info
- Added Windows executable build to CI workflow

## [0.2.0] - 2025-10-19

### Added
- **New Command**: `fs add-icon` command for manual icon database management
- Added `extract_icons` option in scanner settings to save extracted icons from screenshots for debugging
- Added `--top` option to inspector command to show confidence of top N items in database (default: 5)
- Added average confidence to scan summary log messages
- Added low-confidence match reporting to error messages
- Added adaptive grey threshold detection based on darkest quantity box grey values
- Added option to save screenshots to a folder before processing (`screenshots_folder` setting)
- Added `exclude_codes` parameter to `get_candidates` method for better icon redetection
- Improved test coverage significantly across multiple modules

### Changed
- Replaced OpenCV with PIL for image loading and resizing in template generation
- Scanner now redetects icons when there is a conflict to improve accuracy
- Corrected image format handling to consistently use BGR format
- Made name detection coordinates larger to avoid cutting names in edge cases
- Adjusted name box detection coordinates to reduce empty gap to left of name
- Moved webhook response logging to debug level
- Reduced scanner verbosity - most logs moved to debug, leaving scan summary at info level
- Item confidence now displays with 3 decimal places for better precision

### Fixed
- Fixed stockpile type and name location detection with empty stockpiles
- Fixed subprocess handling in uasset_extractor to prevent resource leaks
- Fixed individual logger level configuration from settings not being applied
- Removed default value for early exit parameter in CLI to prevent overwriting configured value in `~/.fs_config`
- Fixed uasset tests after template refactoring
- Fixed test image handling by adding via Git LFS for complete CI test coverage
- Standardized CI to Python 3.12 for consistent coverage reporting
- Used `Resampling.LANCZOS` instead of deprecated `Image.LANCZOS` to fix mypy warnings

### Development
- Updated dependencies to latest versions
- Upgraded development tools from PyQt5 to PyQt6
- Added crate overlay calibrator tool for visualizing crate icon positioning
- Updated Codevoc configuration and improved test reporting
- Updated CLI documentation to match current usage

## [0.1.1] - 2025-10-05

### Fixed
- **Critical**: Fixed contour sorting and column tracking for accurate quantity detection in stockpile screenshots
- **Critical**: Fixed UTF-8 encoding when reading JSON config files on Windows (supports Russian/Chinese characters)
- Fixed webhook authentication header forwarding (requires `"webhook_auth_type": "forward"`)
- Fixed reading settings from `.fs_config` file
- Fixed test suite after authentication changes

### Changed
- Changed OCR to use per-call `--tessdata-dir` parameter instead of global `TESSDATA_PREFIX` environment variable
- Renamed custom OCR model from "custom" to "renner_numbers" for clarity
- Custom model now used only for quantity detection; standard Tesseract models used for text

### Added
- Added fuzzy matching for common OCR errors in stockpile type detection ("Seapon" → "Seaport")
- Added case-insensitive matching for stockpile type classification

### Documentation
- Updated configuration documentation with all available options
- Clarified that `renner_numbers` model is bundled and required for quantity detection
- Added platform-specific instructions for installing optional language packs (Russian, Chinese, Portuguese, French, German)
- Documented multilingual OCR support

## [0.1.0] - 2025-10-03

Initial beta release.

### Features
- **Asset Extraction**: Extract icon assets from Foxhole PAK files
- **Template Generation**: Create resolution-specific templates with crate overlays
- **Database Building**: Compile optimized binary template databases
- **Stockpile Scanner**: Analyze screenshots to detect items and quantities
- **API Server**: FastAPI-based HTTP API for screenshot processing
- **Docker Support**: Production-ready containerization
- **OCR Integration**: Custom-trained Tesseract model for quantity detection
- **Authentication**: Bearer token authentication for API endpoints
- **Webhooks**: Push results to external services
- **CLI Tools**: Comprehensive command-line interface

### Documentation
- User guides for all CLI tools
- API usage documentation
- Docker deployment guide
- Architecture documentation
- Configuration guide
- Troubleshooting guide
- Webhook integration guide

### Testing
- Unit tests for core services
- Integration tests for API endpoints
- Test coverage >80%
- CI/CD with GitHub Actions

[Unreleased]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.4.1...HEAD
[1.4.1]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.4.0...v1.0.0
[0.4.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/xurxogr/foxhole-stockpiles/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/xurxogr/foxhole-stockpiles/releases/tag/v0.1.0
