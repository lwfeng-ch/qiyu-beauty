"""AI-assisted front desk arrival preview and staff preparation facts."""
import re
from datetime import timedelta
from hashlib import sha256

from sqlalchemy import select

from app.db.models import Appointment, Person, Service
from app.db.operations import OperationRecord
from app.services import booking, role_mapping, schedule
from app.services.journey import audit, same_store

ARRIVAL = 'frontdesk.arrival'


def _frontdesk(s, actor):
    p = booking.current_actor(s, actor)
    role_mapping.require_permission(s, p, 'appointment.view')
    if p.role != 'manager' and role_mapping.role_code(p) != 'front_desk':
        booking.fail('FORBIDDEN', '当前岗位不能处理到店登记', 403)
    return p


def _find_text(s, store, text):
    compact = re.sub(r'\s+', '', text or '')
    people = list(s.scalars(select(Person).where(Person.store == store, Person.role == 'customer', Person.active.is_(True))))
    services = list(s.scalars(select(Service).where(Service.store == store)))
    customers = [p for p in people if p.name and p.name in compact]
    selected_services = [v for v in services if v.data.get('active') and v.data.get('name') and v.data['name'] in compact]
    return customers, selected_services


def preview(s, actor, *, text='', customer=None, service=None):
    p = _frontdesk(s, actor)
    customers, services = _find_text(s, p.store, text)
    if customer:
        row = same_store(s, p, Person, customer)
        if row.role != 'customer' or not row.active:
            booking.fail('UNAVAILABLE', '顾客档案不可用', 422)
        customers = [row]
    if service:
        row = same_store(s, p, Service, service)
        if not row.data.get('active'):
            booking.fail('UNAVAILABLE', '项目已下架', 422)
        services = [row]
    today = booking.now().astimezone(schedule.ZONE).date()
    appointments = list(s.scalars(select(Appointment).where(
        Appointment.store == p.store, Appointment.status == 'scheduled',
        Appointment.start >= booking.now(), Appointment.start < booking.now() + timedelta(days=1),
    ).order_by(Appointment.start, Appointment.id)))
    if customers:
        appointments = [a for a in appointments if a.customer == customers[0].id]
    if services:
        appointments = [a for a in appointments if a.data.get('service') == services[0].id]
    rows = []
    for a in appointments:
        rows.append({'appointment': a.id, 'revision': a.revision, 'customer': a.customer,
                     'customerName': a.data.get('customerName'), 'service': a.data.get('service'),
                     'serviceName': a.data.get('serviceName'), 'staff': a.staff,
                     'staffName': a.data.get('staffName'), 'bed': a.bed,
                     'start': a.start.astimezone(schedule.ZONE).isoformat(),
                     'end': a.end.astimezone(schedule.ZONE).isoformat(),
                     'status': a.status})
    return {'day': today.isoformat(), 'query': text, 'customers': [{'id': p.id, 'name': p.name} for p in customers],
            'services': [{'id': v.id, 'name': v.data.get('name'), 'minutes': v.data.get('minutes')} for v in services],
            'matches': rows, 'needsConfirmation': True,
            'message': '请核对顾客、项目、预约号和资源后再登记到店。'}


def arrive(s, actor, *, appointment_id, revision, request_key, confirmed):
    p = _frontdesk(s, actor)
    if not confirmed:
        booking.fail('CONFIRM_REQUIRED', '请明确确认到店登记', 422)
    row = same_store(s, p, Appointment, appointment_id)
    rid = 'FA-' + sha256(f'{p.store}|{request_key}'.encode()).hexdigest()[:30]
    prior = s.get(OperationRecord, rid)
    if prior:
        return {'appointment': appointment_id, 'status': prior.data.get('status', 'arrived'), 'deduped': True, 'receipt': rid}
    if row.status != 'scheduled' or row.revision != revision or row.start > booking.now():
        booking.fail('STALE', '预约状态、版本或时间已变化，请重新核对')
    row.status = 'arrived'
    row.revision += 1
    stamp = booking.now()
    s.add(OperationRecord(id=rid, store=p.store, actor=p.id, kind=ARRIVAL, subject=row.id,
                          status='arrived', version=1, data={'appointmentId': row.id, 'status': 'arrived'},
                          created_at=stamp, updated_at=stamp))
    audit(s, p, 'frontdesk.arrived', appointment=row.id, revision=row.revision)
    return {'appointment': row.id, 'status': row.status, 'revision': row.revision, 'deduped': False, 'receipt': rid}


def prepare(s, actor):
    p = booking.current_actor(s, actor)
    role_mapping.require_permission(s, p, 'schedule.view')
    if p.role != 'staff':
        booking.fail('FORBIDDEN', '仅美容师可以查看下一单准备清单', 403)
    row = s.scalar(select(Appointment).where(
        Appointment.store == p.store, Appointment.staff == p.id,
        Appointment.status.in_(('scheduled', 'arrived', 'in_service')),
        Appointment.end >= booking.now(),
    ).order_by(Appointment.start))
    if not row:
        return {'appointment': None, 'checklist': [], 'message': '当前没有待准备的护理。'}
    minutes = int(row.data.get('minutes') or 0)
    service = row.data.get('serviceName') or '本次护理'
    checklist = [f'核对 {service} · {minutes} 分钟', f'准备床位 {row.data.get("bed") or "未指定"}',
                 '确认顾客护理偏好和公开注意事项', '服务结束后保存护理记录草稿']
    return {'appointment': {'id': row.id, 'revision': row.revision, 'customerName': row.data.get('customerName'),
                            'serviceName': service, 'staffName': row.data.get('staffName'),
                            'bed': row.data.get('bed'), 'start': row.start.astimezone(schedule.ZONE).isoformat(),
                            'end': row.end.astimezone(schedule.ZONE).isoformat(), 'status': row.status},
            'checklist': checklist, 'message': '准备清单仅供本单服务核对。'}
