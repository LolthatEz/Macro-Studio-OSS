import json
import os
import shutil
import tempfile


def backup_path(path):
    return f"{path}.bak"


def atomic_write_json(path, payload):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise


def save_json(path, payload, create_backup=True):
    if create_backup and os.path.exists(path):
        try:
            shutil.copy2(path, backup_path(path))
        except OSError:
            pass
    atomic_write_json(path, payload)


def _try_load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_json(path, default, recover_backup=True):
    try:
        return _try_load_json(path)
    except OSError:
        return default
    except json.JSONDecodeError:
        if not recover_backup:
            return default
        bak = backup_path(path)
        try:
            recovered = _try_load_json(bak)
        except (OSError, json.JSONDecodeError):
            return default
        try:
            shutil.copy2(bak, path)
        except OSError:
            pass
        return recovered

