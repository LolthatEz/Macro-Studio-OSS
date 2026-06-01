# Contributing to Macro Studio

Thanks for helping improve Macro Studio. This project is small enough that clear,
focused changes are preferred over broad rewrites.

## Development Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

## Test

```powershell
python -m unittest discover -s tests -v
```

## Pull Request Guidelines

- Keep changes scoped to one behavior or fix.
- Add or update tests when behavior changes.
- Do not commit generated runtime data, macro profiles, build outputs, screenshots,
  executable artifacts, or local environment files.
- Avoid adding automation for proprietary web apps or private company systems to
  the core project. Keep examples generic and reproducible.
- Document new user-facing features in `README.md` or release notes.

## Issue Guidelines

When reporting a bug, include:

- Windows version
- Python version
- Macro Studio version or commit
- Steps to reproduce
- Expected and actual behavior
- A minimal macro example when possible, with sensitive data removed
