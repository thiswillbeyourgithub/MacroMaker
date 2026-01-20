# MacroMaker

⚠️ **WORK IN PROGRESS - NOT PRODUCTION READY** ⚠️

This project is in active development and was made available on git for personal accessibility and version control purposes. **It is not yet mature enough for general use.**

## What is MacroMaker?

MacroMaker is a Python package for recording and replaying mouse automation sequences with OCR support. It allows you to:

- Record mouse clicks with timing and coordinates
- Store sequences in human-readable YAML format
- Replay sequences with runtime variable substitution
- Use OCR to identify text locations near clicks

## Current Status

- ✅ Core recording and playback functionality implemented
- ✅ OCR integration with tesseract
- ✅ Cross-platform notification support
- ⚠️ Limited testing across different environments
- ⚠️ API may change without notice
- ⚠️ Documentation incomplete

## Installation (for testing only)

```bash
pip install -e .
```

## Basic Usage

```bash
# Record a sequence
macromaker --record --ocr

# Replay a sequence
macromaker --run sequence_20240120_143022.yaml
```

## Known Limitations

- Not all edge cases have been tested
- OCR accuracy depends on tesseract installation
- May not work reliably across all screen configurations
- No test suite yet

## Contributing

This is a personal project in early stages. If you're interested in contributing or have feedback, please open an issue first to discuss.

## Development

This project was developed using [aider.chat](https://github.com/Aider-AI/aider/).

## License

See LICENSE file for details.
