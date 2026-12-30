"""Schedule and skill rules shared by booking validation and waitlist hints (P2b).

Pure functions, no database access: booking raises the first error unchanged in code
(UNAVAILABLE) and message so legacy behaviour is preserved.
"""


def _hhmm(value):
    return value[:5] if isinstance(value, str) else value


def shift_covers(staff, date_str, start_str, end_str):
    shifts = (staff.data or {}).get('shifts') or []
    for item in shifts:
        if not isinstance(item, dict) or item.get('date') != date_str:
            continue
        if _hhmm(item.get('start', '00:00')) <= start_str and _hhmm(item.get('end', '23:59')) >= end_str:
            return True
    return False


def on_leave(staff, date_str):
    return date_str in set((staff.data or {}).get('leaveDates') or [])


def skill_mismatch(staff, service):
    needed = set((service.data or {}).get('skillTags') or [])
    have = set((staff.data or {}).get('skills') or [])
    if not needed or not have:
        return False
    return not needed <= have


def assignment_errors(staff, service, local, end):
    """Return human messages for the first violated rule; empty list means allowed."""
    data = staff.data or {}
    date_str = local.date().isoformat()
    start_str = local.strftime('%H:%M')
    end_str = end.strftime('%H:%M')
    errors = []
    if on_leave(staff, date_str):
        errors.append('指定美容师当日休假')
    if not shift_covers(staff, date_str, start_str, end_str):
        errors.append('指定美容师不在班')
    if skill_mismatch(staff, service):
        errors.append('美容师技能不符合该项目')
    return errors
