"""Local privacy and data-governance previews for synthetic QIYU data.

This module never deletes business facts. It exposes a bounded export preview,
deletion impact preview, consent updates with explicit confirmation, and a
manager-only privacy summary. Financial and service records are always marked
as preserved business facts.
"""
from sqlalchemy import func, select

from app.db.models import Event, Person
from app.services import booking, customer_profile, role_mapping


def _resolve(s, actor, customer_id):
    current, target = customer_profile.resolve(s, actor, customer_id)
    return current, target


def _manager(s, actor):
    current = booking.current_actor(s, actor)
    if current.role != 'manager':
        booking.fail('FORBIDDEN', '只有经营端可以查看隐私汇总', 403)
    role_mapping.require_permission(s, actor, 'customer.read')
    return current


def consent(s, actor, customer_id, *, allow_marketing, confirmed, note=None, request_key=None):
    if not confirmed:
        booking.fail('CONFIRM_REQUIRED', '更新营销许可前需要明确确认', 422)
    current, target = _resolve(s, actor, customer_id)
    if current.role != 'customer':
        role_mapping.require_permission(s, actor, 'customer.manage')
    prefs = dict((target.data or {}).get('contactPrefs') or {})
    if prefs.get('denied') and allow_marketing:
        booking.fail('INVALID_PREFS', '顾客已登记拒联，不能开启营销许可', 409)
    before = customer_profile.prefs_view(target)
    prefs['allowMarketing'] = bool(allow_marketing)
    after_data = {**(target.data or {}), 'contactPrefs': prefs}
    target.data = after_data
    s.flush()
    after = customer_profile.prefs_view(target)
    s.add(Event(id=booking.uid(), actor=current.id, store=current.store,
                kind='privacy.consent.updated',
                data={'customer': target.id, 'before': before, 'after': after,
                      'requestKey': request_key, 'confirmed': True}))
    return {'customer': target.id, 'contactPrefs': after, 'confirmed': True,
            'externalWrites': False}


def export_preview(s, actor, customer_id):
    _, target = _resolve(s, actor, customer_id)
    profile = customer_profile.profile(s, target)
    history = customer_profile.history(s, target)
    return {
        'customer': target.id,
        'previewOnly': True,
        'dataMode': 'synthetic',
        'fields': ['profile', 'contactPrefs', 'appointments', 'publishedCareRecords', 'ledgerSummary'],
        'payload': profile | {
            'history': history,
        },
        'preservedFacts': ['预约事实', '已发布护理摘要', '财务凭证'],
        'externalWrites': False,
    }


def deletion_preview(s, actor, customer_id, *, confirmed):
    if not confirmed:
        booking.fail('CONFIRM_REQUIRED', '生成删除影响预览前需要明确确认', 422)
    _, target = _resolve(s, actor, customer_id)
    history = customer_profile.history(s, target)
    return {
        'customer': target.id,
        'previewOnly': True,
        'confirmed': True,
        'dataMode': 'synthetic',
        'wouldRemove': ['顾客资料草稿', '营销许可偏好', '未确认的站内复购草稿'],
        'preservedFacts': [
            '已确认预约和预约变更记录',
            '已发布护理摘要',
            '账本、收款、退款和对账凭证',
        ],
        'counts': {
            'appointments': len(history.get('appointments') or []),
            'careRecords': len(history.get('careRecords') or []),
            'orders': int((history.get('money') or {}).get('ordersCount') or 0),
        },
        'message': '本机仅生成影响预览，不执行删除，不触碰财务和服务事实。',
        'externalWrites': False,
    }


def summary(s, actor, customer_id=None):
    if customer_id:
        current, target = _resolve(s, actor, customer_id)
        return {
            'store': current.store,
            'customer': target.id,
            'dataMode': 'synthetic',
            'contactPrefs': customer_profile.prefs_view(target),
            'externalWrites': False,
        }
    current = _manager(s, actor)
    rows = list(s.scalars(select(Person).where(
        Person.store == current.store, Person.role == 'customer', Person.active.is_(True))))
    allowed = sum(bool(((row.data or {}).get('contactPrefs') or {}).get('allowMarketing')) for row in rows)
    denied = sum(bool(((row.data or {}).get('contactPrefs') or {}).get('denied')) for row in rows)
    privacy_events = s.scalar(select(func.count()).select_from(Event).where(
        Event.store == current.store, Event.kind.like('privacy.%'))) or 0
    return {
        'store': current.store,
        'dataMode': 'synthetic',
        'customers': len(rows),
        'marketingAllowed': allowed,
        'marketingDenied': denied,
        'privacyEvents': int(privacy_events),
        'preservedFacts': ['appointments', 'publishedCareRecords', 'ledgerFacts'],
        'externalWrites': False,
    }
