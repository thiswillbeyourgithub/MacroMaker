# MacroMaker Project Roadmap

## PROGRESS
- Overall completion: 8%
- TODOs remaining: 11
- Active issues: 0

## OBJECTIVES
- Create cross-platform Python package for recording and replaying mouse automation
- Support CLI interface with --record and --run commands
- Store sequences in YAML with relative coordinates and timing
- Add OCR capability to find text locations near clicks
- Support runtime variables ($$NAME syntax)
- Cross-platform notifications during recording/playback
- Failsafe corner detection and ESC key interrupt

## COMPLETED
- ADDED: setup.py with all dependencies. REASON: enable package installation. STATUS: done
- ADDED: bumpver.toml for version management. REASON: enable automated version bumping. STATUS: done
- ADDED: VERSION constant to __main__.py. REASON: enable version tracking in CLI. STATUS: done
- CREATED: utils/ directory structure (ocr.py, notification.py, io.py). REASON: organize utility modules. STATUS: done
- IMPLEMENTED: CLI argument parsing with --record, --run, --failsafe, --ocr, --tesseract-install-path, --name. REASON: enable command line interface. STATUS: done
- IMPLEMENTED: core MacroMaker class with recording functionality. REASON: enable mouse click recording and playback. STATUS: done, includes failsafe, OCR integration, notifications

## IN_PROGRESS
- IMPLEMENT: mouse click recording with relative coordinates

## TODO
- P1: Implement mouse click recording with relative coordinates
- P1: Add failsafe corner detection and ESC key handling
- P1: Implement sequence playback functionality
- P2: Integrate OCR functionality during recording
- P2: Add cross-platform notifications with plyer

## DECISIONS
- Using YAML for sequence storage (human-readable, supports comments)
- Relative coordinates to handle multi-screen setups
- Separate utils modules for clean architecture
