"""Store-specific customer guidance and waitlist. Never creates or holds a reservation."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import re
import unicodedata

from sqlalchemy import select

from app.db.models import Appointment, AppointmentWaitlist, Event, Person, Service, Store
from app.services import booking, entry, scheduling_rules, waitlist
from app.services.schedule import ZONE

# Only these fictional projects have editorial sample descriptions.
SAMPLES = {
    'DEMO_S1': ('水光沁润补水护理', '沟通护理偏好、面部清洁、补水护理、结束说明'),
    'DEMO_S2': ('眼周舒缓护理', '沟通护理偏好、眼周清洁、舒缓护理、结束说明'),
    'DEMO_S3': ('面部舒润修护', '沟通护理偏好、面部清洁、舒润护理、结束说明'),
}
HUMAN = re.compile('联系店员|人工|真人|投诉|不舒服|不适|疼痛|过敏|红肿|治疗|诊断|疗效|孕期|怀孕|退款|店长处理')


def _customer(s, actor):
    current = booking.current_actor(s, actor)
    if current.role != 'customer':
        booking.fail('FORBIDDEN', '仅顾客本人可使用项目顾问', 403)
    return current


def _sample(store, service):
    return (store.id == 'DEMO_HX' and store.tenant == 'DEMO_TENANT'
            and store.data.get('sampleDataset') == 'workbench-v1'
            and service.id in SAMPLES and service.data.get('sampleDataset') == 'workbench-v1'
            and service.data.get('name') == SAMPLES[service.id][0])


def _window(text, store, today):
    day = today
    if '明天' in text or '明晚' in text:
        day += timedelta(days=1)
    elif '后天' in text:
        day += timedelta(days=2)
    elif weekday := re.search(r'(下)?(?:周|星期)([一二三四五六日天])', text):
        index = '一二三四五六日'.index(weekday[2].replace('天', '日'))
        offset = index - today.weekday()
        day += timedelta(days=offset + 7 if weekday[1] else offset % 7)
    elif not re.search('今天|今晚', text) and booking.now().astimezone(ZONE).strftime('%H:%M') >= store.data['closes']:
        day += timedelta(days=1)

    earliest, latest = store.data['opens'], store.data['closes']
    clocks = list(re.finditer(r'(?<!\d)([01]?\d|2[0-3])[:：]([0-5]\d)', text))
    if clocks:
        for i, match in enumerate(clocks[:2]):
            clock = f'{int(match[1]):02}:{match[2]}'
            if i or (len(clocks) == 1 and ('最晚' in text or text[match.end():].startswith(('前', '之前')))):
                latest = clock
            else:
                earliest = clock
    elif re.search('晚上|今晚|明晚|下班', text):
        earliest = '18:00'
    elif '下午' in text:
        earliest = '13:00'
    elif '上午' in text:
        latest = '12:00'
    return day, earliest, latest


def _limits(text):
    price = re.search(r'(?:预算(?:不超过|最多)?|[¥￥])(\d+(?:\.\d{1,2})?)(?![\d.分钟])', text)
    if not price:
        price = re.search(r'(\d+(?:\.\d{1,2})?)(?:元|块)', text)
    budget = int(Decimal(price[1]) * 100) if price else None
    duration = re.search(r'(\d{1,4})(分钟|小时)', text)
    minutes = None
    if duration:
        minutes = int(duration[1]) * (60 if duration[2] == '小时' else 1)
    elif '半小时' in text:
        minutes = 30
    elif '一小时' in text or '一个小时' in text:
        minutes = 60
    return budget, minutes


def _estimate(actor, service, day, allow_card, budget):
    card = booking.eligible_card(actor, service.id, day) if actor else None
    extra = 0 if card and allow_card else service.data['priceFen']
    return {'extraFen': extra, 'cardEligible': bool(card),
            'overBudget': budget is not None and extra > budget}


def guide(s, question, actor=None, shop='hx'):
    preview = actor is None
    if preview:
        store = entry.public_store(s, shop)
    else:
        actor = _customer(s, actor)
        store = s.get(Store, actor.store)

    text = re.sub(r'\s+', '', unicodedata.normalize('NFKC', question))
    today = booking.now().astimezone(ZONE).date()
    day, earliest, latest = _window(text, store, today)
    budget, minutes = _limits(text)
    window = bool(re.search(r'有空|空档|几点能|可约|\d{1,2}:\d{2}', text))
    if window and earliest < latest:
        start_time = datetime.combine(day, time.fromisoformat(earliest))
        end_time = datetime.combine(day, time.fromisoformat(latest))
        available = int((end_time - start_time).total_seconds() // 60)
        minutes = min(minutes, available) if minutes is not None else available
    result = {'store': store.data['name'], 'today': today, 'day': day, 'earliest': earliest,
              'latest': latest, 'budgetFen': budget, 'minutes': minutes, 'services': [],
              'sample': store.id == 'DEMO_HX', 'human': bool(HUMAN.search(text)),
              'allowExistingCard': not bool(re.search(
                  r'不(?:想|要|愿意|考虑|再)?(?:使用|用|扣|刷)(?:我的|现有|已有|原有|手上|这张|旧|的|次|会员)*卡|不用次数|自费|按原价', text)),
              'noNewCard': bool(re.search(r'不(?:想|要|再)?办(?:新|会员|次)?卡', text))}
    if not preview:
        result['customer'] = actor.id
    if result['human']:
        return {**result, 'answer': '建议由店员为您处理。请联系店员，暂不推荐项目。'}

    rows = list(s.scalars(select(Service).where(Service.store == store.id).order_by(Service.id)))
    profiles = entry.published(s, store.id, rows)
    terms = [t for t in ('眼周', '眼部', '面部', '补水', '水光', '修护', '舒缓') if t in text]
    for service in rows:
        data = service.data
        sample = _sample(store, service)
        profile = profiles[service.id]
        if not data.get('active') or (preview and not sample and not profile):
            continue
        name, price, duration = data['name'], data['priceFen'], data['minutes']
        estimate = _estimate(actor, service, day, result['allowExistingCard'], budget)
        reasons = []
        if estimate['overBudget']:
            reasons.append(f"超预算 {(estimate['extraFen'] - budget) / 100:g} 元")
        if minutes is not None and duration > minutes:
            reasons.append(f'多需 {duration - minutes} 分钟')
        if terms and not any(t.replace('眼部', '眼周') in name for t in terms):
            reasons.append('其他项目')
        result['services'].append({
            'id': service.id, 'name': name, 'priceFen': price, 'minutes': duration,
            'sampleSteps': SAMPLES[service.id][1] if sample and not profile else None,
            'profile': profile, 'reason': '、'.join(reasons), **estimate,
        })
    items = result['services']
    items.sort(key=lambda item: (bool(item['reason']), item['extraFen'], item['priceFen'], item['id']))
    if not items:
        answer = '本店暂未公开项目资料，请联系店员。' if preview else '本店暂无在售项目，请联系店员。'
    elif re.search('几点开|营业|几点关|几点打烊', text):
        answer = f"本店营业时间为 {store.data['opens']}–{store.data['closes']}，可约时间以查档为准。"
    elif items[0]['reason']:
        answer = '暂时没有符合所有条件的项目。您可以调整时间或预算，或请店员协助。'
    elif window and earliest >= latest:
        answer = '结束时间需晚于开始时间，请重新选择到店时段。'
    elif window and not terms and budget is None:
        answer = f'已选 {day.month} 月 {day.day} 日 {earliest}–{latest}。请选一项护理，再查看可约时间。'
    elif terms or budget is not None or minutes is not None:
        item = items[0]
        answer = f"{item['name']}约 {item['minutes']} 分钟，门店标价 {item['priceFen'] / 100:g} 元。"
        if not preview:
            method = '使用已有次卡，' if item['cardEligible'] and result['allowExistingCard'] else ''
            answer += f"{method}预计另付 {item['extraFen'] / 100:g} 元。"
        if '步骤' in text or '流程' in text:
            if item['profile']:
                answer += item['profile']['steps']
            else:
                answer += '体验示例为' + item['sampleSteps'] + '。' if item['sampleSteps'] else '具体步骤请店员确认。'
    elif text and not re.search('项目|了解|推荐|价格|多少钱|预约|时间|空档|护理|看看|咨询', text):
        answer = '暂时无法确认这项信息。可以联系店员，或告诉我您的预算和可用时间。'
    else:
        answer = f'本店有 {len(items)} 项在售护理。可先看项目，再决定是否预约。'
    return {**result, 'answer': answer}


def available_times(s, store, service, customer_id, day, earliest, latest):
    """Apply the same date, shift, bed and overlap checks to waitlist hints and slot searches."""
    now = booking.now().astimezone(ZONE)
    start = datetime.combine(day, time.fromisoformat(max(earliest, store.data['opens'])), ZONE)
    stop = datetime.combine(day, time.fromisoformat(min(latest, store.data['closes'])), ZONE)
    duration = timedelta(minutes=service.data['minutes'])
    employees = [p for p in s.scalars(select(Person).where(
        Person.store == store.id, Person.role == 'staff', Person.active.is_(True)).order_by(Person.id))
        if service.id in p.data.get('services', [])]
    booked = s.execute(select(Appointment.start, Appointment.end, Appointment.staff,
                              Appointment.customer, Appointment.bed).where(
        Appointment.store == store.id, Appointment.status != 'cancelled',
        Appointment.start < stop, Appointment.end > start)).all()
    options = []
    possible = False
    beds = set(store.data['beds'])
    while start + duration <= stop and len(options) < 3:
        end = start + duration
        if start > now and start.minute % store.data['step'] == 0:
            possible = True
            overlaps = [a for a in booked if a.start < end and a.end > start]
            if beds.difference(a.bed for a in overlaps) and all(a.customer != customer_id for a in overlaps):
                staff = next((p for p in employees if all(a.staff != p.id for a in overlaps)
                              and not scheduling_rules.assignment_errors(p, service, start, end)), None)
                if staff:
                    options.append({'start': start, 'end': end, 'staff': staff.id, 'staffName': staff.name})
        start += timedelta(minutes=1)
    return options, possible


def slots(s, actor, body):
    actor = _customer(s, actor)
    store = s.get(Store, actor.store)
    service = s.scalar(select(Service).where(Service.store == store.id, Service.id == body.service))
    if not service or not service.data.get('active'):
        booking.fail('UNAVAILABLE', '项目不在售')
    today = booking.now().astimezone(ZONE).date()
    if not today <= body.day <= today + timedelta(days=90):
        booking.fail('INVALID_DATE', '请选择今天起 90 天内的日期', 422)
    if body.earliest >= body.latest:
        booking.fail('INVALID_TIME', '最晚离店时间应晚于开始时间', 422)
    estimate = _estimate(actor, service, body.day, body.allowExistingCard, body.budgetFen)
    options, possible = available_times(s, store, service, actor.id, body.day, body.earliest, body.latest)
    return {'slots': options if not estimate['overBudget'] else [],
            'canWait': possible and not options and not estimate['overBudget'], **estimate}


def _mine(row):
    # Staff-created notes, operator identity and unrelated preferences are private.
    data = row.data
    return {'id': row.id, 'service': row.service_id, 'name': data.get('serviceName'),
            'day': row.want_date, 'earliest': data.get('earliest') or row.start_time,
            'latest': data.get('latest'), 'status': row.status, 'version': row.revision,
            'allowExistingCard': data.get('allowExistingCard', True), 'budgetFen': data.get('budgetFen')}


def waiting(s, actor):
    actor = _customer(s, actor)
    rows = s.scalars(select(AppointmentWaitlist).where(
        AppointmentWaitlist.store == actor.store, AppointmentWaitlist.customer == actor.id
    ).order_by((AppointmentWaitlist.status == 'waiting').desc(), AppointmentWaitlist.created_at.desc()))
    current = booking.now().astimezone(ZONE)
    store = s.get(Store,actor.store)
    result = []
    for row in rows:
        item = _mine(row)
        if row.status == 'waiting' and row.want_date >= current.date().isoformat():
            service = s.get(Service,row.service_id)
            if (service and service.store == actor.store and service.data.get('active')
                    and item['earliest'] and item['latest']):
                day = date.fromisoformat(row.want_date)
                estimate = _estimate(actor,service,day,item['allowExistingCard'],item['budgetFen'])
                if not estimate['overBudget']:
                    options, _ = available_times(s,store,service,actor.id,day,item['earliest'],item['latest'])
                    if options:
                        item['availableStart'] = options[0]['start'].strftime('%H:%M')
        result.append(item)
    return result


def join(s, actor, body):
    """Serialize with confirmation. A stale empty search cannot register a now-available window."""
    booking.lock_store(s, actor)
    customer = _customer(s, actor)
    wid = waitlist.derived_id(actor.store, f'guest:{actor.id}:{body.requestKey}')
    values = body.model_dump(mode='json', exclude={'requestKey'})
    previous = s.get(AppointmentWaitlist, wid)
    if previous:
        if (previous.store != actor.store or previous.customer != actor.id
                or any(previous.data.get(k) != v for k, v in values.items())):
            booking.fail('KEY_REUSED', '本次登记条件已改变，请重新查档。')
        return _mine(previous)
    same = s.scalars(select(AppointmentWaitlist).where(
        AppointmentWaitlist.store == actor.store, AppointmentWaitlist.customer == actor.id,
        AppointmentWaitlist.service_id == body.service, AppointmentWaitlist.want_date == body.day.isoformat(),
        AppointmentWaitlist.status == 'waiting'))
    for current in same:
        if (current.data.get('earliest'), current.data.get('latest')) == (body.earliest, body.latest):
            if (current.data.get('budgetFen') != body.budgetFen or
                    current.data.get('allowExistingCard', True) != body.allowExistingCard):
                booking.fail('WAITLIST_CHANGED', '该时段已登记其他预算或用卡条件，请取消原候补后重新登记。')
            return _mine(current)
    facts = slots(s, actor, body)
    if facts['slots']:
        booking.fail('SLOT_AVAILABLE', '已有可约时间，请重新查档。')
    if not facts['canWait']:
        booking.fail('INVALID_WAITLIST', '请先核对预算与营业时间，预留足够的护理时间。', 422)
    service = s.get(Service, body.service)
    row = AppointmentWaitlist(id=wid, store=actor.store, customer=actor.id, service_id=service.id,
                              want_date=body.day.isoformat(), status='waiting', revision=1,
                              created_at=booking.now(), data={**values, 'operator': actor.id,
                              'customerName': customer.name, 'serviceName': service.data['name']})
    s.add(row)
    s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind='waitlist.created',
                data={'waitlist': wid, 'customer': actor.id, 'serviceId': service.id, 'wantDate': row.want_date}))
    return _mine(row)


def leave(s, actor, wid, version):
    booking.lock_store(s, actor)
    _customer(s, actor)
    row = s.scalar(select(AppointmentWaitlist).where(
        AppointmentWaitlist.id == wid, AppointmentWaitlist.store == actor.store,
        AppointmentWaitlist.customer == actor.id).with_for_update())
    if not row:
        booking.fail('NOT_FOUND', '候补记录不存在。', 404)
    if row.status == 'cancelled':
        return _mine(row)
    if row.status != 'waiting' or row.revision != version:
        booking.fail('WAITLIST_CHANGED', '候补状态已变化，请刷新查看。')
    waitlist.cancel_row(s, actor, row, {})
    return _mine(row)
