import time


class StepRegistry:
    def __init__(self):
        self._handlers = {}

    def register(self, step_type, handler):
        self._handlers[step_type] = handler

    def execute(self, step_type, **kwargs):
        handler = self._handlers.get(step_type)
        if handler is None:
            return False, None
        return True, handler(**kwargs)


def _parse_daily_time(value):
    try:
        parts = [int(x) for x in str(value).split(":")[:2]]
        if len(parts) != 2:
            return None
        hour, minute = parts
    except (TypeError, ValueError):
        return None
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour, minute


def run_scheduler_tick(macro_order, macros, schedule_state, now_epoch=None, now_struct=None):
    if now_epoch is None:
        now_epoch = time.time()
    if now_struct is None:
        now_struct = time.localtime(now_epoch)
    today = time.strftime("%Y-%m-%d", now_struct)
    due = []

    for macro_id in list(macro_order):
        macro = macros.get(macro_id)
        if not macro:
            continue
        schedule = macro.get("schedule", {"type": "none"})
        schedule_type = schedule.get("type", "none")
        state = schedule_state.setdefault(macro_id, {})

        if schedule_type == "interval":
            try:
                interval = int(schedule.get("interval_minutes", 0))
            except (TypeError, ValueError):
                continue
            if interval <= 0:
                continue
            last_run = float(state.get("last_run", 0))
            if now_epoch - last_run >= interval * 60:
                state["last_run"] = now_epoch
                due.append(macro_id)
        elif schedule_type == "daily":
            parsed = _parse_daily_time(schedule.get("time", "00:00"))
            if not parsed:
                continue
            hour, minute = parsed
            if now_struct.tm_hour == hour and now_struct.tm_min == minute:
                if state.get("last_run_date") != today:
                    state["last_run_date"] = today
                    due.append(macro_id)
    return due

