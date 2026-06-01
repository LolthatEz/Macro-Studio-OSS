# Macro Studio Build Notes

## Development Setup

```powershell
python -m pip install -r requirements-dev.txt
```

## Run Tests

```powershell
python -m unittest discover -s tests -v
```

## Build Windows Executable

```powershell
.\build_windows.ps1
```

Optional one-file build:

```powershell
.\build_windows.ps1 -OneFile
```

Build outputs are generated under `dist/` and are intentionally not committed.
Attach release archives and checksums to GitHub Releases instead of tracking them
in the repository.

