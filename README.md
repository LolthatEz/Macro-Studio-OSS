# Macro Studio

Macro Studio is a source-available Windows desktop automation studio for recording,
editing, and replaying local keyboard/mouse workflows.

It is intended for personal productivity, QA smoke checks, and repeatable desktop
tasks where a lightweight local tool is enough.

## Features

- Macro recording and playback for keyboard, mouse, scroll, text, and hotkey steps
- Profile-based macro libraries stored locally as JSON
- Image matching and optional OCR-assisted steps
- Interval and daily scheduling
- Global hotkeys and stop-aware playback controls
- JSON schema validation and backup recovery for macro storage

## Requirements

- Python 3.10+
- Windows
- Runtime packages in `requirements.txt`

Optional OCR support:

- `pytesseract` Python package
- Tesseract OCR executable installed, for example:

```powershell
winget install --id tesseract-ocr.tesseract --exact
```

## Quick Start

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python macro_recorder.py
```

Macros and local settings are written to runtime data folders ignored by git.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## Build (Windows executable)

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

The repository does not track generated executable or release zip artifacts. Build
outputs are written to `dist/`.

## Security

Macros can automate keyboard and mouse actions across your desktop. Do not import
or run macros from untrusted sources, and review every downloaded macro before
playback.

Report security issues using the process in `SECURITY.md`.

## Contributing

Contributions are welcome. Start with `CONTRIBUTING.md` for setup, test, and pull
request expectations.

## License

Apache-2.0. See `LICENSE`.
