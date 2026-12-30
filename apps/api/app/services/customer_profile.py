"""Read-only customer profile and history aggregation (P3).

Aggregates existing appointments, published care records and ledger facts;
never writes and never exposes internal notes or other stores' data.
"""
from datetime import timedelta, timezone
from sqlalchemy import select, func
from app.db.models import Appointment, CareRecord, LedgerOrder, LedgerPayment, LedgerRefund, Person
from app.services import booking, role_mapping

ZONE = timezone(timedelta(hours=8))
WATCH_DAYS = 45
RISK_DAYS = 60
CHURN_DAYS = 90


def _actor(s, actor):
    person = s.get(Person, actor.id)
    if not person or not person.active or person.store != actor.store:
        booking.fail('FORBIDDEN', '当前身份无权执行此操作', 403)
    return person


def resolve(s, actor, cid):
    current = _actor(s, actor)
    target = s.get(Person, cid)
    if not target or target.store != actor.store or target.role != 'customer':
        booking.fail('NOT_FOUND', '顾客不存在', 404)
    if current.role == 'customer':
        if current.id != target.id:
            booking.fail('FORBIDDEN', '仅可查看本人资料', 403)
        return current, target
    if current.role == 'staff':
        booking.fail('FORBIDDEN', '当前身份无权查看客户资料', 403)
    role_mapping.require_permission(s, actor, 'customer.read')
    return current, target


def money(s, customer_id):
    order_ids = list(s.scalars(select(LedgerOrder.id).where(LedgerOrder.customer == customer_id)))
    paid = refunded = 0
    if order_ids:
        paid = s.scalar(select(func.coalesce(func.sum(LedgerPayment.amount_fen), 0)).where(LedgerPayment.order_id.in_(order_ids)))
        refunded = s.scalar(select(func.coalesce(func.sum(LedgerRefund.amount_fen), 0)).where(LedgerRefund.order_id.in_(order_ids)))
    paid = int(paid or 0)
    refunded = int(refunded or 0)
    return {'ordersCount': len(order_ids), 'paidFen': paid, 'refundedFen': refunded, 'netFen': paid - refunded}


def last_visit(s, person):
    latest = s.scalar(select(func.max(Appointment.start)).where(
        Appointment.store == person.store, Appointment.customer == person.id,
        Appointment.status.in_(('arrived', 'in_service', 'completed'))))
    if not latest:
        return None
    return latest.astimezone(ZONE).date()


def risk_of(last, today):
    if not last:
        return 'none', None
    days = (today - last).days
    if days >= CHURN_DAYS:
        return 'churn', days
    if days >= RISK_DAYS:
        return 'risk', days
    if days >= WATCH_DAYS:
        return 'watch', days
    return 'ok', days


def prefs_view(person):
    prefs = (person.data or {}).get('contactPrefs') or {}
    return {'allowMarketing': bool(prefs.get('allowMarketing', False)),
            'denied': bool(prefs.get('denied', False)),
            'deniedAt': prefs.get('deniedAt'),
            'manualTakeover': bool(prefs.get('manualTakeover', False)),
            'note': prefs.get('note')}


def profile(s, person):
    data = person.data or {}
    last = last_visit(s, person)
    level, days = risk_of(last, booking.now().astimezone(ZONE).date())
    return {'id': person.id, 'name': person.name, 'store': person.store, 'role': person.role,
            'roleCode': role_mapping.role_code(person), 'active': person.active,
            'balanceFen': data.get('balanceFen'), 'cards': list(data.get('cards') or []),
            'profile': dict(data.get('customerProfile') or {}),
            'contactPrefs': prefs_view(person), 'money': money(s, person.id),
            'lastVisitDate': last.isoformat() if last else None,
            'daysSinceLastVisit': days, 'riskLevel': level}


def history(s, person):
    rows = list(s.scalars(select(Appointment).where(
        Appointment.store == person.store, Appointment.customer == person.id)
        .order_by(Appointment.start.desc()).limit(50)))
    items = []
    for a in rows:
        d = a.data or {}
        items.append({'id': a.id, 'serviceName': d.get('serviceName'), 'staff': a.staff,
                      'staffName': d.get('staffName'),
                      'start': a.start.isoformat(), 'end': a.end.isoformat(), 'status': a.status,
                      'priceFen': d.get('priceFen'), 'extraFen': d.get('extraFen')})
    care = []
    ids = [a.id for a in rows]
    if ids:
        published = s.scalars(select(CareRecord).where(
            CareRecord.appointment.in_(ids), CareRecord.state == 'published')
            .order_by(CareRecord.created.desc()).limit(50))
        care = [{'appointment': r.appointment, 'revision': r.revision, 'summary': r.summary,
                 'aftercare': r.aftercare,
                 'createdAt': r.created.isoformat() if r.created else None} for r in published]
    return {'customer': person.id, 'name': person.name, 'appointments': items,
            'careRecords': care, 'money': money(s, person.id)}


def list_customers(s, actor):
    current = _actor(s, actor)
    if current.role != 'manager':
        booking.fail('FORBIDDEN', '当前身份无权查看客户清单', 403)
    role_mapping.require_permission(s, actor, 'customer.read')
    today = booking.now().astimezone(ZONE).date()
    rows = s.scalars(select(Person).where(Person.store == actor.store, Person.role == 'customer',
                                          Person.active.is_(True)).order_by(Person.id))
    out = []
    for person in rows:
        last = last_visit(s, person)
        level, days = risk_of(last, today)
        data = person.data or {}
        out.append({'id': person.id, 'name': person.name, 'roleCode': role_mapping.role_code(person),
                    'balanceFen': data.get('balanceFen'), 'lastVisitDate': last.isoformat() if last else None,
                    'daysSinceLastVisit': days, 'riskLevel': level,
                    'denied': bool(((data.get('contactPrefs') or {}).get('denied', False)))})
    return out
