# Release Validation v0.7.0

Date: 2026-02-09

## Automated Validation

- Unit tests: `python -m unittest discover -s tests -v`
  - Result: `40 passed`
- Python compile check:
  - `python -m py_compile macro_recorder.py`
  - Result: passed

## Build Validation

- Build command:
  - `python -m PyInstaller .\macro_recorder.spec --noconfirm --clean`
  - Result: passed
- Executable:
  - `dist/MacroStudio.exe`
  - Size: ~`19.24 MB`
- Launch smoke:
  - Executable starts successfully (process observed running).

## Packaging Artifacts

- Release zip and checksum files should be attached to GitHub Releases.
- Generated binaries and release archives are intentionally excluded from the git
  repository.

