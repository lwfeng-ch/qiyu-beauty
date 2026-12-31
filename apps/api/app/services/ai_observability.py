"""Privacy-safe AI call telemetry and role-scoped quality summaries."""
from datetime import timedelta
from math import ceil

from sqlalchemy import select

from app.db.models import Event
from app.services import booking, role_mapping

MODEL_CALL = 'ai.model_call'
_STATUSES = {'success', 'fallback', 'timeout', 'rate_limited', 'http_error', 'invalid_response', 'blocked', 'skipped'}


def _bounded_int(value, minimum=0, maximum=120000):
    try:
        return max(minimum, min(maximum, int(value)))
    except (TypeError, ValueError):
        return minimum


def record(s, actor, observation: dict | None):
    """Append bounded telemetry without allowing it to break a valid turn."""
    if not observation:
        return
    status = str(observation.get('status') or 'fallback')
    if status not in _STATUSES:
        status = 'fallback'
    data = {
        'status': status,
        'mode': 'live' if observation.get('live') else 'local',
        'model': str(observation.get('model') or '')[:120],
        'latencyMs': _bounded_int(observation.get('latencyMs')),
        'fallback': bool(observation.get('fallback', status not in {'success', 'skipped'})),
        'blocked': bool(observation.get('blocked', False)),
        'intent': str(observation.get('intent') or '')[:40],
        'errorClass': str(observation.get('errorClass') or '')[:40],
        'promptVersion': str(observation.get('promptVersion') or 'salon-planner-v1')[:40],
    }
    try:
        s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind=MODEL_CALL, data=data))
    except Exception:
        return


def _manager(s, actor):
    current = booking.current_actor(s, actor)
    if current.role != 'manager' or 'analytics.view' not in role_mapping.permissions_for(current, s):
        booking.fail('FORBIDDEN', '当前岗位不能查看 AI 质量', 403)
    return current


def summary(s, actor, days=30):
    current = _manager(s, actor)
    days = max(1, min(90, int(days)))
    since = booking.now() - timedelta(days=days)
    rows = list(s.scalars(select(Event).where(
        Event.store == current.store,
        Event.kind == MODEL_CALL,
        Event.created_at >= since,
    ).order_by(Event.created_at.desc())))
    latencies = sorted(_bounded_int(row.data.get('latencyMs')) for row in rows)
    counts = {status: 0 for status in sorted(_STATUSES)}
    modes = {'live': 0, 'local': 0}
    blocked = 0
    fallback = 0
    for row in rows:
        data = row.data or {}
        status = data.get('status') if data.get('status') in counts else 'fallback'
        counts[status] += 1
        mode = data.get('mode') if data.get('mode') in modes else 'local'
        modes[mode] += 1
        blocked += int(bool(data.get('blocked')))
        fallback += int(bool(data.get('fallback')))
    p95 = latencies[max(0, ceil(len(latencies) * .95) - 1)] if latencies else 0
    return {
        'store': current.store,
        'days': days,
        'calls': len(rows),
        'statuses': counts,
        'modes': modes,
        'fallback': fallback,
        'blocked': blocked,
        'avgLatencyMs': round(sum(latencies) / len(latencies)) if latencies else 0,
        'p95LatencyMs': p95,
        'lastCallAt': rows[0].created_at.isoformat() if rows else None,
    }
