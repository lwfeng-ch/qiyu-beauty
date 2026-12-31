"""Store, people, service, room and skill master data; store-scoped, validated, idempotent."""
import re
from sqlalchemy import select
from app.db.models import Store, Person, Service, Event
from app.services import booking, role_mapping

SKILL_CODE = re.compile(r'^[a-z0-9_-]{1,32}$')
SERVICE_CODE = re.compile(r'^[A-Za-z0-9_-]{1,32}$')
SERVICE_ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
ROOM_ID = re.compile(r'^[A-Za-z0-9_-]{1,32}$')


def store_row(s, store_id, lock=False):
    query = select(Store).where(Store.id == store_id)
    if lock:
        query = query.with_for_update()
    row = s.scalar(query)
    if not row:
        booking.fail('NOT_FOUND', '门店不存在', 404)
    return row


def store_view(store):
    data = store.data or {}
    return {'id': store.id, 'name': data.get('name'), 'opens': data.get('opens'), 'closes': data.get('closes'),
            'step': data.get('step'), 'phone': data.get('phone'), 'address': data.get('address'),
            'status': data.get('status', 'active'), 'beds': list(data.get('beds') or []),
            'rooms': [dict(x) for x in (data.get('rooms') or [])],
            'skillTags': [dict(x) for x in (data.get('skillTags') or [])],
            'sampleData': data.get('sampleDataset') == 'workbench-v1'}


def people_view(s, store_id):
    rows = s.scalars(select(Person).where(Person.store == store_id, Person.role.in_(('manager', 'staff'))).order_by(Person.id))
    return [{'id': p.id, 'name': p.name, 'role': p.role, 'roleCode': role_mapping.role_code(p),
             'active': p.active, 'jobTitle': (p.data or {}).get('jobTitle'),
             'skills': list((p.data or {}).get('skills') or []),
             'services': list((p.data or {}).get('services') or []), 'canBook': p.can_book} for p in rows]


def services_view(s, store_id):
    rows = s.scalars(select(Service).where(Service.store == store_id).order_by(Service.id))
    out = []
    for v in rows:
        data = v.data or {}
        out.append({'id': v.id, 'name': data.get('name'), 'priceFen': data.get('priceFen'),
                    'minutes': data.get('minutes'), 'active': bool(data.get('active')),
                    'code': data.get('code'), 'category': data.get('category'),
                    'skillTags': list(data.get('skillTags') or [])})
    return out


def skills_view(store):
    return [dict(x) for x in ((store.data or {}).get('skillTags') or [])]


def rooms_view(store):
    data = store.data or {}
    return {'beds': list(data.get('beds') or []), 'rooms': [dict(x) for x in (data.get('rooms') or [])]}


def _err(errors, field, message):
    errors.append({'field': field, 'message': message})


def _merged(store, bundle):
    data = store.data or {}
    beds = list(data.get('beds') or [])
    skills = {x['code']: dict(x) for x in (data.get('skillTags') or []) if isinstance(x, dict) and x.get('code')}
    rooms = {x['id']: dict(x) for x in (data.get('rooms') or []) if isinstance(x, dict) and x.get('id')}
    st = bundle.get('store') or {}
    for item in st.get('skillTags') or []:
        skills[item['code']] = {'code': item['code'], 'name': item['name']}
    for item in st.get('rooms') or []:
        rooms[item['id']] = {'id': item['id'], 'name': item['name'], 'bedIds': list(item.get('bedIds') or [])}
    return beds, skills, rooms


def _service_ids(s, store_id, bundle):
    ids = set(s.scalars(select(Service.id).where(Service.store == store_id)))
    for item in bundle.get('services') or []:
        ids.add(item['id'])
    return ids


def validate_bundle(s, store, bundle):
    errors, warnings = [], []
    beds, skills, rooms = _merged(store, bundle)
    service_ids = _service_ids(s, store.id, bundle)
    st = bundle.get('store') or {}
    if st.get('phone') is not None and len(st['phone']) > 30:
        _err(errors, 'store.phone', '电话不能超过 30 字符')
    if st.get('address') is not None and len(st['address']) > 200:
        _err(errors, 'store.address', '地址不能超过 200 字符')
    if st.get('status') is not None and st['status'] not in ('active', 'paused'):
        _err(errors, 'store.status', '状态只能是 active 或 paused')
    seen_codes = set()
    for i, item in enumerate(st.get('skillTags') or []):
        code = item['code']
        if not SKILL_CODE.match(code):
            _err(errors, f'store.skillTags[{i}].code', '技能编码需为 1-32 位小写字母、数字、下划线或连字符')
        if code in seen_codes:
            _err(errors, f'store.skillTags[{i}].code', f'技能编码重复：{code}')
        seen_codes.add(code)
        if not item['name'].strip():
            _err(errors, f'store.skillTags[{i}].name', '技能名称不能为空')
    bed_set = set(beds)
    assigned = {}
    for room_id, room in rooms.items():
        for bed in room.get('bedIds') or []:
            if bed not in bed_set:
                _err(errors, f'store.rooms[{room_id}].bedIds', f'床位不存在：{bed}')
            if bed in assigned and assigned[bed] != room_id:
                _err(errors, f'store.rooms[{room_id}].bedIds', f'床位已被其他房间占用：{bed}')
            assigned[bed] = room_id
    seen_rooms, seen_beds_payload = set(), set()
    for i, item in enumerate(st.get('rooms') or []):
        rid = item['id']
        if not ROOM_ID.match(rid):
            _err(errors, f'store.rooms[{i}].id', '房间编号需为 1-32 位字母、数字、下划线或连字符')
        if rid in seen_rooms:
            _err(errors, f'store.rooms[{i}].id', f'房间编号重复：{rid}')
        seen_rooms.add(rid)
        if not item['name'].strip():
            _err(errors, f'store.rooms[{i}].name', '房间名称不能为空')
        for bed in item.get('bedIds') or []:
            if bed in seen_beds_payload:
                _err(errors, f'store.rooms[{i}].bedIds', f'同一请求中床位重复：{bed}')
            seen_beds_payload.add(bed)

    skill_codes = set(skills)
    existing_codes = {}
    for row in s.scalars(select(Service).where(Service.store == store.id)):
        code = (row.data or {}).get('code')
        if code:
            existing_codes[code] = row.id
    seen_services, seen_service_codes = set(), {}
    for i, item in enumerate(bundle.get('services') or []):
        sid = item['id']
        if not SERVICE_ID.match(sid):
            _err(errors, f'services[{i}].id', '项目编号需为 1-40 位字母、数字、下划线或连字符')
        if sid in seen_services:
            _err(errors, f'services[{i}].id', f'项目编号重复：{sid}')
        seen_services.add(sid)
        row = s.get(Service, sid)
        if row and row.store != store.id:
            _err(errors, f'services[{i}].id', f'项目编号属于其他门店：{sid}')
            continue
        if row is None:
            for key, label in (('name', '名称'), ('priceFen', '价格'), ('minutes', '时长'), ('active', '启用状态')):
                if item.get(key) is None:
                    _err(errors, f'services[{i}].{key}', f'新增项目必须填写{label}')
        if item.get('name') is not None and not item['name'].strip():
            _err(errors, f'services[{i}].name', '项目名称不能为空')
        code = item.get('code')
        if code is not None:
            if not SERVICE_CODE.match(code):
                _err(errors, f'services[{i}].code', '项目编码需为 1-32 位字母、数字、下划线或连字符')
            owner = existing_codes.get(code) or seen_service_codes.get(code)
            if code in seen_service_codes and seen_service_codes[code] != sid:
                _err(errors, f'services[{i}].code', f'项目编码重复：{code}')
            elif owner and owner != sid:
                _err(errors, f'services[{i}].code', f'项目编码已被其他项目占用：{code}')
            seen_service_codes[code] = sid
        for tag in item.get('skillTags') or []:
            if tag not in skill_codes:
                _err(errors, f'services[{i}].skillTags', f'技能标签未在本店技能清单中：{tag}')

    seen_people = set()
    for i, item in enumerate(bundle.get('people') or []):
        pid = item['id']
        if pid in seen_people:
            _err(errors, f'people[{i}].id', f'人员重复：{pid}')
        seen_people.add(pid)
        person = s.get(Person, pid)
        if not person or person.store != store.id or person.role not in ('manager', 'staff'):
            _err(errors, f'people[{i}].id', f'本店没有该员工：{pid}')
            continue
        role_code = item.get('roleCode')
        if role_code is not None:
            spec = role_mapping.mapping(s, role_code)
            if not spec or not spec.get('active'):
                _err(errors, f'people[{i}].roleCode', f'角色映射不存在或已停用：{role_code}')
            elif spec['targetRole'] != person.role:
                _err(errors, f'people[{i}].roleCode', f'角色映射 {role_code} 的目标角色与人员角色不一致')
        for tag in item.get('skills') or []:
            if tag not in skill_codes:
                _err(errors, f'people[{i}].skills', f'技能标签未在本店技能清单中：{tag}')
        for sid in item.get('services') or []:
            if sid not in service_ids:
                _err(errors, f'people[{i}].services', f'可服务项目不存在：{sid}')
    if not (bundle.get('store') or bundle.get('people') or bundle.get('services')):
        warnings.append('主数据包为空，未做任何修改')
    return errors, warnings


def apply_bundle(s, actor, bundle):
    store = store_row(s, actor.store, lock=True)
    role_mapping.require_permission(s, booking.current_actor(s,actor), 'masterdata.manage')
    role_mapping.seed_defaults(s)
    errors, warnings = validate_bundle(s, store, bundle)
    if errors:
        booking.fail('MASTER_DATA_INVALID', '主数据校验未通过：' + '；'.join(e['message'] for e in errors[:5]), 422)
    counts = {'created': 0, 'updated': 0, 'unchanged': 0}
    original = dict(store.data or {})
    data = dict(original)
    st = bundle.get('store') or {}
    for key in ('phone', 'address', 'status'):
        value = st.get(key)
        if value is not None and data.get(key) != value:
            data[key] = value
    skill_items = [dict(x) for x in (data.get('skillTags') or [])]
    by_code = {x['code']: i for i, x in enumerate(skill_items) if isinstance(x, dict) and x.get('code')}
    for item in st.get('skillTags') or []:
        new = {'code': item['code'], 'name': item['name']}
        idx = by_code.get(item['code'])
        if idx is None:
            skill_items.append(new); by_code[item['code']] = len(skill_items) - 1; counts['created'] += 1
        elif skill_items[idx] != new:
            skill_items[idx] = new; counts['updated'] += 1
        else:
            counts['unchanged'] += 1
    if skill_items != list(original.get('skillTags') or []):
        data['skillTags'] = skill_items
    room_items = [dict(x) for x in (data.get('rooms') or [])]
    by_room = {x['id']: i for i, x in enumerate(room_items) if isinstance(x, dict) and x.get('id')}
    for item in st.get('rooms') or []:
        new = {'id': item['id'], 'name': item['name'], 'bedIds': list(item.get('bedIds') or [])}
        idx = by_room.get(item['id'])
        if idx is None:
            room_items.append(new); by_room[item['id']] = len(room_items) - 1; counts['created'] += 1
        elif room_items[idx] != new:
            room_items[idx] = new; counts['updated'] += 1
        else:
            counts['unchanged'] += 1
    if room_items != list(original.get('rooms') or []):
        data['rooms'] = room_items
    if data != original:
        store.data = data

    for item in bundle.get('services') or []:
        row = s.get(Service, item['id'])
        if row is None:
            payload = {'name': item['name'], 'priceFen': item['priceFen'], 'minutes': item['minutes'], 'active': bool(item['active'])}
            for key in ('code', 'category', 'skillTags'):
                if item.get(key) is not None:
                    payload[key] = item[key]
            s.add(Service(id=item['id'], store=store.id, data=payload))
            counts['created'] += 1
            continue
        merged = dict(row.data or {})
        before = dict(merged)
        for key in ('name', 'priceFen', 'minutes', 'active', 'code', 'category', 'skillTags'):
            if item.get(key) is not None:
                merged[key] = item[key]
        if merged != before:
            row.data = merged; counts['updated'] += 1
        else:
            counts['unchanged'] += 1

    for item in bundle.get('people') or []:
        person = s.get(Person, item['id'],with_for_update=True,populate_existing=True)
        merged = dict(person.data or {})
        before = dict(merged)
        for key in ('jobTitle', 'skills', 'services'):
            if item.get(key) is not None:
                merged[key] = item[key]
        touched = False
        if merged != before:
            person.data = merged; touched = True
        if item.get('roleCode') is not None and person.role_code != item['roleCode']:
            owner=booking.current_actor(s,actor)
            if person.role == 'manager' and (not owner.can_manage_access or owner.id == person.id or person.can_manage_access):
                booking.fail('FORBIDDEN', '变更管理岗位需授权管理员复核，不能修改本人或其他管理员', 403)
            if person.role == 'manager':
                from . import accounts
                person.data = {**person.data, 'receptionReply':False}
                person.access_revision += 1
                if item['roleCode'] == 'readonly':
                    person.can_book = False
                accounts.revoke(s,person)
            person.role_code = item['roleCode']; touched = True
        counts['updated' if touched else 'unchanged'] += 1

    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='masterdata.imported', store=store.id,
                data={'created': counts['created'], 'updated': counts['updated'], 'unchanged': counts['unchanged']}))
    return {'valid': True, 'errors': [], 'warnings': warnings, 'counts': counts}
