"""Unified role mapping and permission points (P1-P6); legacy role_code NULL falls back to A roles."""
from sqlalchemy import select
from app.db.models import Person, RoleMapping
from app.services import booking

PERMISSIONS = ('reception.view', 'reception.reply', 'customer.read', 'appointment.view',
               'schedule.view', 'care.read', 'care.write', 'masterdata.view',
               'masterdata.manage', 'access.manage', 'publish.manage',
               'ledger.view', 'ledger.write', 'waitlist.view', 'waitlist.manage',
               'customer.manage', 'retention.view', 'content.view', 'content.manage',
               'agent.view', 'agent.manage', 'workflow.view', 'workflow.manage',
               'analytics.view', 'analytics.manage')

DEFAULTS = {
    'store_manager': {'name': '店长', 'targetRole': 'manager', 'permissions': [
        'reception.view', 'reception.reply', 'customer.read', 'appointment.view', 'schedule.view',
        'care.read', 'care.write', 'masterdata.view', 'masterdata.manage', 'access.manage',
        'publish.manage', 'ledger.view', 'ledger.write', 'waitlist.view', 'waitlist.manage',
        'customer.manage', 'retention.view', 'content.view', 'content.manage',
        'agent.view', 'agent.manage', 'workflow.view', 'workflow.manage',
        'analytics.view', 'analytics.manage']},
    'front_desk': {'name': '前台', 'targetRole': 'manager', 'permissions': [
        'reception.view', 'customer.read', 'appointment.view', 'care.read', 'masterdata.view',
        'ledger.view', 'waitlist.view', 'waitlist.manage', 'customer.manage', 'retention.view',
        'content.view', 'content.manage', 'agent.view', 'workflow.view', 'analytics.view']},
    'beautician': {'name': '美容师', 'targetRole': 'staff', 'permissions': [
        'schedule.view', 'appointment.view', 'care.read', 'care.write']},
    'customer': {'name': '顾客', 'targetRole': 'customer', 'permissions': ['appointment.view']},
    'readonly': {'name': '只读同事', 'targetRole': 'manager', 'permissions': [
        'reception.view', 'customer.read', 'appointment.view', 'schedule.view', 'care.read',
        'masterdata.view', 'ledger.view', 'waitlist.view', 'retention.view', 'content.view',
        'agent.view', 'workflow.view', 'analytics.view']},
}
LEGACY = {'manager': 'store_manager', 'staff': 'beautician', 'customer': 'customer'}


def seed_defaults(s):
    for key, spec in DEFAULTS.items():
        perms = list(spec['permissions'])
        row = s.get(RoleMapping, key)
        if not row:
            s.add(RoleMapping(id=key, name=spec['name'], target_role=spec['targetRole'],
                              permissions=perms, active=True, data={'default': True}))
        # Do not overwrite a deliberate restriction or re-enable an inactive role.
    s.flush()


def mapping(s, code):
    row = s.get(RoleMapping, code) if s is not None else None
    if row:
        return {'id': row.id, 'name': row.name, 'targetRole': row.target_role,
                'permissions': list(row.permissions or []) if row.active else [], 'active': row.active}
    spec = DEFAULTS.get(code)
    if not spec:
        return None
    return {'id': code, 'name': spec['name'], 'targetRole': spec['targetRole'],
            'permissions': list(spec['permissions']), 'active': True}


def role_code(person):
    if (person.role == 'manager' and not getattr(person,'role_code',None)
            and getattr(person,'can_manage_access',None) is False):
        return 'readonly'
    return getattr(person, 'role_code', None) or LEGACY.get(person.role, 'customer')


def permissions_for(person, s=None):
    spec = mapping(s, role_code(person)) if s is not None else None
    if spec is None:
        spec = DEFAULTS.get(role_code(person)) or DEFAULTS['customer']
    granted = list(spec['permissions'])
    if (role_code(person) == 'front_desk'
            and (getattr(person, 'data', None) or {}).get('receptionReply') is True
            and 'reception.view' in granted and 'reception.reply' not in granted):
        granted.append('reception.reply')
    return granted


def has_permission(person, code, s=None):
    return code in permissions_for(person, s)


def require_permission(s, actor, code):
    person = s.get(Person, actor.id)
    if not person or not person.active or person.store != actor.store:
        booking.fail('FORBIDDEN', '当前身份无权执行此操作', 403)
    if code not in permissions_for(person, s):
        booking.fail('FORBIDDEN', '当前身份无权执行此操作', 403)
    return person


def all_mappings(s):
    rows = {r.id: {'id': r.id, 'name': r.name, 'targetRole': r.target_role,
                   'permissions': list(r.permissions or []), 'active': r.active}
            for r in s.scalars(select(RoleMapping).order_by(RoleMapping.id))}
    for key, spec in DEFAULTS.items():
        rows.setdefault(key, {'id': key, 'name': spec['name'], 'targetRole': spec['targetRole'],
                              'permissions': list(spec['permissions']), 'active': True})
    return [rows[k] for k in sorted(rows)]
