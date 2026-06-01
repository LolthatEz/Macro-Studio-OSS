def normalize_hotkey_string(text):
    if not text:
        return ""
    raw = text.strip().lower()
    if "<" in raw and ">" in raw:
        return raw
    parts = [p.strip() for p in raw.split("+") if p.strip()]
    formatted = []
    for part in parts:
        if part in ("ctrl", "control"):
            formatted.append("<ctrl>")
        elif part in ("alt", "option"):
            formatted.append("<alt>")
        elif part in ("shift",):
            formatted.append("<shift>")
        elif part in ("cmd", "win", "super", "meta", "windows"):
            formatted.append("<cmd>")
        else:
            formatted.append(part)
    return "+".join(formatted)


def hotkey_to_keys(text):
    normalized = normalize_hotkey_string(text)
    if not normalized:
        return []
    parts = [p.strip() for p in normalized.split("+") if p.strip()]
    keys = []
    for part in parts:
        if part.startswith("<") and part.endswith(">"):
            keys.append(part[1:-1])
        else:
            keys.append(part)
    return keys

