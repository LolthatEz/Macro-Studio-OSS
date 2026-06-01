import copy
import time


ALLOWED_STEP_TYPES = {
    "delay",
    "move",
    "click",
    "scroll",
    "key",
    "text",
    "hotkey",
    "image_click",
    "image_wait",
    "text_click",
    "window_focus",
    "loop_begin",
    "loop_end",
}
ALLOWED_SCHEDULE_TYPES = {"none", "interval", "daily"}
MAX_MACRO_ID_LENGTH = 80


def _as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_str(value, default=""):
    if value is None:
        return default
    return str(value)


def sanitize_macro_id(value, fallback="macro"):
    raw = _as_str(value, fallback).strip() or fallback
    cleaned = []
    for char in raw:
        if char.isalnum() or char in ("-", "_"):
            cleaned.append(char)
        elif char == " ":
            cleaned.append("_")
        else:
            cleaned.append("_")
    macro_id = "".join(cleaned).strip("._")
    while "__" in macro_id:
        macro_id = macro_id.replace("__", "_")
    macro_id = macro_id[:MAX_MACRO_ID_LENGTH].strip("_-")
    if not macro_id:
        return "macro"
    return macro_id


def sanitize_step(raw_step):
    if not isinstance(raw_step, dict):
        return None
    step = copy.deepcopy(raw_step)
    step_type = _as_str(step.get("type"), "").strip()
    if step_type not in ALLOWED_STEP_TYPES:
        return None
    step["type"] = step_type

    if step_type == "delay":
        step["seconds"] = max(0.0, _as_float(step.get("seconds", 0.2), 0.2))
    elif step_type in {"move", "click", "scroll"}:
        step["x"] = _as_int(step.get("x", 0), 0)
        step["y"] = _as_int(step.get("y", 0), 0)
        if "x_norm" in step:
            step["x_norm"] = _as_float(step.get("x_norm"), 0.0)
        if "y_norm" in step:
            step["y_norm"] = _as_float(step.get("y_norm"), 0.0)
        step["anchor_mode"] = _as_str(step.get("anchor_mode", "screen"), "screen")
        step["window_title"] = _as_str(step.get("window_title", ""), "")
        step["offset_x"] = _as_int(step.get("offset_x", 0), 0)
        step["offset_y"] = _as_int(step.get("offset_y", 0), 0)
    if step_type == "click":
        step["button"] = _as_str(step.get("button", "left"), "left")
        step["action"] = _as_str(step.get("action", "click"), "click")
        step["clicks"] = max(1, _as_int(step.get("clicks", 1), 1))
        step["interval"] = max(0.0, _as_float(step.get("interval", 0.0), 0.0))
    elif step_type == "scroll":
        step["dx"] = _as_int(step.get("dx", 0), 0)
        step["dy"] = _as_int(step.get("dy", -120), -120)
    elif step_type == "key":
        step["key"] = _as_str(step.get("key", ""), "")
        step["action"] = _as_str(step.get("action", "press"), "press")
    elif step_type == "text":
        step["text"] = _as_str(step.get("text", ""), "")
        step["interval"] = max(0.0, _as_float(step.get("interval", 0.0), 0.0))
    elif step_type == "hotkey":
        step["keys"] = _as_str(step.get("keys", ""), "")
    elif step_type in {"image_click", "image_wait"}:
        step["image"] = _as_str(step.get("image", ""), "")
        step["confidence"] = max(0.0, min(1.0, _as_float(step.get("confidence", 0.9), 0.9)))
        step["timeout"] = max(0.0, _as_float(step.get("timeout", 5.0), 5.0))
        step["grayscale"] = bool(step.get("grayscale", False))
        if step_type == "image_click":
            step["button"] = _as_str(step.get("button", "left"), "left")
            step["action"] = _as_str(step.get("action", "click"), "click")
            step["clicks"] = max(1, _as_int(step.get("clicks", 1), 1))
            step["offset_x"] = _as_int(step.get("offset_x", 0), 0)
            step["offset_y"] = _as_int(step.get("offset_y", 0), 0)
            step["on_fail"] = _as_str(step.get("on_fail", "stop"), "stop")
            step["skip"] = max(1, _as_int(step.get("skip", 1), 1))
        else:
            step["on_timeout"] = _as_str(step.get("on_timeout", "stop"), "stop")
            step["skip"] = max(1, _as_int(step.get("skip", 1), 1))
    elif step_type == "text_click":
        step["text"] = _as_str(step.get("text", ""), "")
        step["timeout"] = max(0.0, _as_float(step.get("timeout", 5.0), 5.0))
        step["min_conf"] = max(0, _as_int(step.get("min_conf", 60), 60))
        step["button"] = _as_str(step.get("button", "left"), "left")
        step["offset_x"] = _as_int(step.get("offset_x", 0), 0)
        step["offset_y"] = _as_int(step.get("offset_y", 0), 0)
        step["on_fail"] = _as_str(step.get("on_fail", "stop"), "stop")
        step["skip"] = max(1, _as_int(step.get("skip", 1), 1))
    elif step_type == "window_focus":
        step["title"] = _as_str(step.get("title", ""), "")
        step["timeout"] = max(0.0, _as_float(step.get("timeout", 5.0), 5.0))
        step["on_fail"] = _as_str(step.get("on_fail", "stop"), "stop")
        step["skip"] = max(1, _as_int(step.get("skip", 1), 1))
    elif step_type == "loop_begin":
        step["count"] = max(1, _as_int(step.get("count", 2), 2))
    return step


def sanitize_macro(raw_macro, fallback_id="macro", fallback_name="macro"):
    macro = copy.deepcopy(raw_macro if isinstance(raw_macro, dict) else {})
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    macro_id = sanitize_macro_id(macro.get("id"), fallback=fallback_id)
    name = _as_str(macro.get("name"), fallback_name).strip() or fallback_name
    cleaned = {
        "version": 2,
        "id": macro_id,
        "name": name,
        "created_at": _as_str(macro.get("created_at"), now_str),
        "updated_at": _as_str(macro.get("updated_at"), now_str),
        "hotkey": _as_str(macro.get("hotkey", ""), ""),
        "schedule": {"type": "none"},
        "recording": {
            "screen": {"width": 0, "height": 0},
            "anchor_mode": "screen",
            "window_title": "",
        },
        "steps": [],
    }

    schedule = macro.get("schedule", {})
    if isinstance(schedule, dict):
        schedule_type = _as_str(schedule.get("type", "none"), "none")
        if schedule_type not in ALLOWED_SCHEDULE_TYPES:
            schedule_type = "none"
        cleaned["schedule"]["type"] = schedule_type
        if schedule_type == "interval":
            cleaned["schedule"]["interval_minutes"] = max(1, _as_int(schedule.get("interval_minutes", 15), 15))
        elif schedule_type == "daily":
            cleaned["schedule"]["time"] = _as_str(schedule.get("time", "09:00"), "09:00")

    recording = macro.get("recording", {})
    if isinstance(recording, dict):
        screen = recording.get("screen", {})
        if isinstance(screen, dict):
            cleaned["recording"]["screen"]["width"] = max(0, _as_int(screen.get("width", 0), 0))
            cleaned["recording"]["screen"]["height"] = max(0, _as_int(screen.get("height", 0), 0))
        cleaned["recording"]["anchor_mode"] = _as_str(recording.get("anchor_mode", "screen"), "screen")
        cleaned["recording"]["window_title"] = _as_str(recording.get("window_title", ""), "")

    steps = macro.get("steps", [])
    if isinstance(steps, list):
        for raw_step in steps:
            step = sanitize_step(raw_step)
            if step is not None:
                cleaned["steps"].append(step)

    return cleaned


def validate_macro(macro):
    errors = []
    if not isinstance(macro, dict):
        return ["macro must be a dictionary"]
    macro_id = _as_str(macro.get("id"), "").strip()
    if not macro_id:
        errors.append("missing macro id")
    elif sanitize_macro_id(macro_id, fallback="macro") != macro_id:
        errors.append("invalid macro id characters")
    if not isinstance(macro.get("steps", []), list):
        errors.append("steps must be a list")
    else:
        for idx, step in enumerate(macro.get("steps", [])):
            if not isinstance(step, dict):
                errors.append(f"step {idx} must be an object")
                continue
            step_type = _as_str(step.get("type"), "")
            if step_type not in ALLOWED_STEP_TYPES:
                errors.append(f"step {idx} has unknown type: {step_type}")
    schedule = macro.get("schedule", {})
    if isinstance(schedule, dict):
        schedule_type = _as_str(schedule.get("type", "none"), "none")
        if schedule_type not in ALLOWED_SCHEDULE_TYPES:
            errors.append(f"invalid schedule type: {schedule_type}")
    return errors
