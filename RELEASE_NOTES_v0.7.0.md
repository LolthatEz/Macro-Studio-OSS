# Macro Studio v0.7.0 Release Notes

## Highlights

- Reliability hardening:
  - Atomic JSON writes
  - Backup recovery (`.bak`) for corrupted JSON
  - Stop-aware waits for playback delays/image/window/OCR polling
- Macro schema safety:
  - Macro and step sanitization/validation on load/import/save
- Execution engine improvements:
  - Step handler registry architecture for cleaner extension
- Scheduler refactor:
  - Centralized scheduler tick logic for interval/daily triggers
- Startup diagnostics:
  - Optional dependency checks with in-app diagnostics
  - Automatic Tesseract path resolution on Windows common install locations
- UI upgrades:
  - Full visual refresh
  - Theme switching (Light Productivity / Dark Pro)
  - Better pane sizing behavior on startup
- Test coverage:
  - 40 automated tests across playback, storage recovery, schema, scheduler, startup checks, and hotkeys

## Build Outputs

- Windows executable: `dist/MacroStudio.exe`
- Build spec: `macro_recorder.spec`
- Build script: `build_windows.ps1`
- Lean packaging excludes unrelated heavy ML/data stacks from global environments for smaller artifacts.

## Known Notes

- Build may include extra third-party runtime binaries depending on local Python environment.
- OCR features require `pytesseract` and `tesseract.exe`.
