"""In-store SLA and AI-assisted recall drafts.

This module only prepares accountable work inside the salon workspace. It never
sends a message and it respects customer contact preferences before creating a
follow-up draft.
"""
from datetime import timedelta

from sqlalchemy import select

from app.db.models import Appointment, Person, Task
from app.services import booking, customer_profile, reception, retention, role_mapping


def sla_queue(s, actor):
    role_mapping.require_permission(s, actor, 'reception.view')
    rows = s.scalars(select(Task).where(
        Task.store == actor.store,
        Task.human.is_(True),
        Task.status.not_in(('已完成', '已取消', 'closed', 'cancelled')),
    ).order_by(Task.id.desc()).limit(200))
    result = []
    for row in rows:
        status = reception.status(row)
        result.append({
            'id': row.id,
            'customerName': (row.result or {}).get('customerName') or (row.conditions or {}).get('customerName') or '顾客会话',
            'status': row.status,
            'ownerId': status['ownerId'],
            'ownerName': status['ownerName'],
            'overdue': status['overdue'],
            'waitingSince': status['waitingSince'],
            'version': row.version,
            'lastMessage': (row.result or {}).get('message'),
        })
    result.sort(key=lambda item: (not item['overdue'], item['waitingSince'] or '', item['id']))
    return {'items': result, 'overdue': sum(1 for item in result if item['overdue']),
            'open': len(result), 'notice': '人工接待仅在站内处理，超时只提示，不自动外发。'}


def _latest_completed(s, store):
    rows = s.scalars(select(Appointment).where(
        Appointment.store == store, Appointment.status == 'completed',
    ).order_by(Appointment.end.desc(), Appointment.id.desc()))
    latest = {}
    for row in rows:
        latest.setdefault(row.customer, row)
    return latest


def recall_candidates(s, actor):
    role_mapping.require_permission(s, actor, 'retention.view')
    people = {p.id: p for p in s.scalars(select(Person).where(
        Person.store == actor.store, Person.role == 'customer', Person.active.is_(True),
    ))}
    latest = _latest_completed(s, actor.store)
    today = booking.now().astimezone(retention.ZONE).date()
    items = []
    for customer, appointment in latest.items():
        person = people.get(customer)
        if not person:
            continue
        prefs = customer_profile.prefs_view(person)
        if prefs['denied'] or prefs['manualTakeover'] or not prefs['allowMarketing']:
            continue
        existing = s.scalar(select(retention.FollowUpTask).where(
            retention.FollowUpTask.store == actor.store,
            retention.FollowUpTask.customer == customer,
            retention.FollowUpTask.kind == 'recall',
            retention.FollowUpTask.status.in_(('draft', 'confirmed')),
        ))
        if existing:
            continue
        service_name = (appointment.data or {}).get('serviceName', '护理项目')
        due = (appointment.end or appointment.start).astimezone(retention.ZONE).date() + timedelta(days=30)
        items.append({
            'customer': customer,
            'name': person.name,
            'service': (appointment.data or {}).get('service', ''),
            'serviceName': service_name,
            'completedAt': (appointment.end or appointment.start).isoformat(),
            'dueDate': max(today, due).isoformat(),
            'summary': f'基于已完成的「{service_name}」生成站内复约草稿',
            'contactAllowed': prefs['allowMarketing'],
        })
    items.sort(key=lambda row: (row['dueDate'], row['customer']))
    return {'items': items[:100], 'count': len(items),
            'notice': '仅生成站内草稿，创建前会再次核对联系许可，不会自动外发。'}


def draft_recall(s, actor, customer, note=''):
    role_mapping.require_permission(s, actor, 'customer.manage')
    person = s.get(Person, customer)
    if not person or person.store != actor.store or person.role != 'customer':
        booking.fail('INVALID_CUSTOMER', '顾客不存在或不属于本店', 422)
    prefs = customer_profile.prefs_view(person)
    if prefs['denied']:
        booking.fail('CONTACT_DENIED', '顾客已登记拒联，不能生成复约草稿', 409)
    if not prefs['allowMarketing']:
        booking.fail('MARKETING_NOT_ALLOWED', '顾客未授权营销，不能生成复约草稿', 409)
    if prefs['manualTakeover']:
        booking.fail('MANUAL_TAKEOVER', '顾客处于人工接管中，请由人工处理', 409)
    latest = _latest_completed(s, actor.store).get(customer)
    if not latest:
        booking.fail('NO_COMPLETED_SERVICE', '没有找到可复约的已完成服务', 404)
    service_name = (latest.data or {}).get('serviceName', '护理项目')
    due = (latest.end or latest.start).astimezone(retention.ZONE).date() + timedelta(days=30)
    return retention.create_followup(s, actor, {
        'customer': customer, 'kind': 'recall', 'dueDate': due.isoformat(),
        'summary': f'建议顾客复约「{service_name}」',
        'note': note or '请先在站内核对顾客最近服务和联系许可。',
        'requestKey': f'recall:{customer}:{latest.id}',
    })
