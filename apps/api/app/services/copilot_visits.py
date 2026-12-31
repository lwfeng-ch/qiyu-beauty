"""Scoped, local visit tools. Only a reviewed action may commit a business change."""
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import select

from app.api.care_records import CareInput
from app.api.concierge import CLOCK as CLOCK_PATTERN, SlotRequest, WaitRequest
from app.db.models import Appointment, Message, Service, Store, Task
from app.services import booking, care_records, concierge, entry, journey, reception, role_mapping, schedule
from app.services.schedule import ZONE


def _actor(s, actor):
    actor = booking.current_actor(s, actor)
    if actor.role not in ('customer', 'staff'):
        booking.fail('FORBIDDEN', '请使用本人的预约或日程入口', 403)
    return role_mapping.require_permission(s, actor, 'schedule.view' if actor.role == 'staff' else 'appointment.view')


def _catalog(s, actor):
    rows = s.scalars(select(Service).where(Service.store == actor.store).order_by(Service.id))
    return [r for r in rows if r.data.get('active')]


def context(s, actor):
    actor = _actor(s, actor)
    # No customer, card, appointment, staff or record fields belong in the model context.
    return {'today': booking.now().astimezone(ZONE).date().isoformat(),
            'services': [r.data['name'] for r in _catalog(s, actor)][:60]}


def _reply(answer, *, evidence=(), actions=(), tools=(), suggestions=(), memory=None, visits=()):
    return dict(answer=answer, evidence=list(evidence), actions=list(actions),
                tools=list(tools), suggestions=list(suggestions), memory=memory or {}, visits=list(visits))


def _field(key, label, value):
    return dict(key=key, label=label, value=value, multiline=True)


def _money(fen):
    amount = Decimal(fen) / 100
    return f'{amount:f} 元'


def _cost(data, card, allow):
    if card and allow:
        return f"拟用次卡 1 次（余 {card['remaining']} 次），预计另付 0 元"
    method = '本次不用次卡' if not allow else '无适用次卡'
    return f"{method}，预计另付 {_money(data['priceFen'])}"


_DIGITS = '零一二三四五六七八九'
_CLOCK = re.compile(r'(?<!\d)(\d{1,2}|[一二两三四五六七八九十]{1,3})(?:点(半|\d{1,2}|[零一二三四五六七八九十]{1,3})?|:(\d\d))')
_DAY = re.compile(r'今天|今晚|明天|明晚|后天|(?:周|星期)[一二三四五六日天]')
_PERIOD = re.compile('上午|早上|中午|下午|傍晚|晚上|今晚|明晚|下班|全天')
_HUMAN = re.compile('找店长|找前台|转店员|联系门店|真人客服|不满意|退费|刺痛|发炎|用药|不良反应')


def _number(value):
    if not value:
        return 0
    if value.isdecimal():
        return int(value)
    if value == '半':
        return 30
    if '十' in value:
        tens, ones = value.split('十', 1)
        return 10 * _DIGITS.index(tens or '一') + _DIGITS.index(ones or '零')
    value = value.removeprefix('零').replace('两', '二') or '零'
    if len(value) != 1:
        raise ValueError
    return _DIGITS.index(value)


def _local_times(text):
    """Interpret spoken times against local business hours, displaying every interpretation."""
    text = re.sub(r'(?:周|星期)[一二三四五六日天]', ' ', text)
    times = []
    for clock in list(_CLOCK.finditer(text))[:2]:
        hour = _number(clock[1])
        minute = _number(clock[2] or clock[3])
        if hour > 23 or minute >= 60:
            raise ValueError
        if hour < 12 and (re.search('下午|晚上|今晚|明晚|中午', text[:clock.start()])
                          or (not clock[3] and 0 < hour < 9 and not re.search('上午|早上', text))):
            hour += 12
        times.append((f'{hour:02}:{minute:02}', clock.end()))
    return times


def _window(text, store, slots, previous, usual):
    today = booking.now().astimezone(ZONE).date()
    day, opens, closes = concierge._window('', store, today)
    if explicit := re.search(r'(?<![:\d])(?:(\d{4})[-年/])?(\d{1,2})[月/-](\d{1,2})(?![:\d])[日号]?', text):
        day = date(int(explicit[1] or today.year), int(explicit[2]), int(explicit[3]))
        if not explicit[1] and day < today:
            day = day.replace(year=today.year + 1)
    elif _DAY.search(text):
        day = concierge._window(text, store, today)[0]
    elif raw := slots.get('day') or previous.get('day'):
        day = date.fromisoformat(raw)
    if not today <= day <= today + timedelta(days=90):
        raise ValueError
    start = previous.get('earliest', opens)
    stop = previous.get('latest', closes)
    if usual:
        start, stop = usual.start.astimezone(ZONE).strftime('%H:%M'), closes
    if period := _PERIOD.search(text):
        start, stop = {'上午': (opens, '12:00'), '早上': (opens, '12:00'),
                       '中午': ('11:00', '14:00'), '下午': ('13:00', '18:00'),
                       '傍晚': ('17:00', '19:30'), '全天': (opens, closes)}.get(period[0], ('18:00', closes))
    clocks = _local_times(text)
    if len(clocks) == 2:
        start, stop = clocks[0][0], clocks[1][0]
    elif clocks:
        clock, end = clocks[0]
        if '最晚' in text or re.match('之?前|离店|得走|要走|再走|结束|走', text[end:]):
            stop = clock
        else:
            start = clock
            stop = slots.get('latest') or (closes if start >= stop else stop)
    elif not period:
        start, stop = slots.get('earliest') or start, slots.get('latest') or stop
    if not all(isinstance(x, str) and re.fullmatch(CLOCK_PATTERN, x) for x in (start, stop)) or start >= stop:
        raise ValueError
    return day, start, stop


def _preferences(text, slots, previous):
    budget, minutes = concierge._limits(text)
    spoken = re.search(r'(?:预算(?:不超过|最多)?|不超过)([一二两三四五六七八九])百(?:([一二三四五六七八九])十?)?', text)
    if budget is None and spoken:
        budget = (_number(spoken[1]) * 100 + _number(spoken[2]) * 10) * 100
    if minutes is None and (duration := re.search('([一二两三四五六七八九十]{1,3})分钟', text)):
        try:
            minutes = _number(duration[1])
        except ValueError:
            minutes = None
    values = {'budgetFen': budget, 'minutes': minutes}
    for key, value in values.items():
        supplied = slots.get(key)
        if value is None:
            values[key] = supplied if type(supplied) is int and supplied >= 0 else previous.get(key)
    if re.search('不限预算|预算不限|不考虑预算', text):
        values['budgetFen'] = None
    if re.search('时长不限|不限时长|多久都行', text):
        values['minutes'] = None
    if re.search(r'不(?:想|要|愿意|考虑|再)?(?:使用|用|扣|刷)(?:我的|现有|已有|原有|手上|这张|旧|的|次|会员)*卡|不用次数|自费|按原价', text):
        allow = False
    elif re.search(r'(?:用|刷)(?:我的|已有|现有|会员|次)*卡', text):
        allow = True
    elif type(slots.get('allowExistingCard')) is bool and not re.search('不(?:想|要|再)?办(?:新|会员|次)?卡', text):
        allow = slots['allowExistingCard']
    else:
        allow = previous.get('allowExistingCard', True)
    return {**values, 'allowExistingCard': allow}


def _usual(s, actor):
    _, _, query = schedule.scoped(s, actor)
    return s.scalar(query.where(Appointment.status == 'completed').order_by(
        Appointment.service_completed_at.desc().nulls_last(), Appointment.start.desc()).limit(1))


def _match(items, text, slots, previous, usual):
    if usual:
        return [v for v in items if v.id == usual.data.get('service')]
    if named := [v for v in items if v.data['name'] in text]:
        return named
    terms = [t for t in ('眼周', '补水', '水光', '修护', '舒缓', '肩颈', '清洁', '美甲', '美睫')
             if t in text.replace('眼部', '眼周').replace('保湿', '补水')]
    if terms:
        return [v for v in items if any(t in v.data['name'] for t in terms)]
    if re.search('换个项目|其他项目|有什么项目|有哪些项目|所有项目|重新推荐', text):
        return items
    name = slots.get('serviceName') or previous.get('serviceName')
    return [v for v in items if name in v.data['name']] if isinstance(name, str) and name else items


def _handoff(text):
    action = dict(kind='visit.handoff', title='转交本店接待', button='确认转人工',
                  detail='仅把下方留言交给本店接待人员，可先删去不需要分享的内容。',
                  fields=[_field('message', '给门店的留言', text)], payload={})
    return _reply('这件事请店员接手更合适。核对留言并确认后，可在任务记录里查看回复。',
                  actions=[action], tools=['人工接待预览'])


def _review(s, actor, conditions):
    journey.validate_links(s, actor, conditions)
    quote = booking.quote(s, actor, conditions)
    check = booking.review(s, actor, quote['id'], quote['version'])
    cost = _cost(quote, quote['plannedCard'], conditions['allowExistingCard'])
    detail = (f"{quote['start'][:10]} {quote['start'][11:16]}–{quote['end'][11:16]} · "
              f"{quote['staffName']} · {quote['minutes']} 分钟 · 标价 {_money(quote['priceFen'])}。"
              f"{cost}。核对单 5 分钟内有效，预约不扣款、不扣次。")
    return dict(kind='visit.book', title='核对预约 · ' + quote['serviceName'], detail=detail, button='确认预约',
                payload={'quoteId': quote['id'], 'version': quote['version'], 'reviewId': check['reviewId']})


def _choices(s, actor, item, memory, usual, ordinal, previous):
    request = SlotRequest(service=item.id, **{k: memory[k] for k in
                          ('day', 'earliest', 'latest', 'allowExistingCard', 'budgetFen')})
    facts = concierge.slots(s, actor, request)
    if facts['overBudget']:
        return _reply('按当前用卡条件，预计费用超出预算。可调整预算或换个项目。', memory=memory)
    card = booking.eligible_card(actor, item.id, request.day)
    cost = _cost(item.data, card, request.allowExistingCard)
    window = f'{request.day} {request.earliest}–{request.latest}'
    evidence = [f"{item.data['name']} · {item.data['minutes']} 分钟 · 标价 {_money(item.data['priceFen'])}", cost]
    tools = ['在售项目', '本人次卡', '班次与床位']
    if usual:
        evidence.append('沿用本人上次已完成的项目，时间和价格已重新查询')
        tools.append('本人服务历史')
    actions = []
    times = []
    for option in facts['slots']:
        start, end = option['start'], option['end']
        times.append(start.strftime('%H:%M'))
        payload = {'customer': actor.id, 'service': item.id, 'staff': option['staff'],
                   'start': start.isoformat(), 'allowExistingCard': request.allowExistingCard,
                   'budgetFen': request.budgetFen,
                   'latestEnd': datetime.combine(request.day, time.fromisoformat(request.latest), ZONE).isoformat()}
        if usual:
            payload['originAppointment'] = usual.id
        actions.append(dict(kind='visit.select', title=f"{start:%m月%d日 %H:%M}–{end:%H:%M} · {option['staffName']}",
                            detail=f"{item.data['name']} · {cost}", button='选这档并核对', payload=payload))
    memory['times'] = times
    if times:
        answer = f"{window} 有 {len(times)} 个可选时段。选一档查看核对单，目前尚未占位。"
        if ordinal is not None:
            old = previous.get('times', [])
            if ordinal < len(old) and old[ordinal] in times and previous.get('serviceName') == memory['serviceName']:
                selected = actions[times.index(old[ordinal])]
                actions = [_review(s, actor, selected['payload'])]
                tools.extend(['预约报价', '预约核对'])
                answer = '已按你选的时段重新报价。请核对下方项目、时间和费用，点击确认预约才会提交。'
            else:
                answer = '原列表中没有这一档，或可约时间已变化。请从最新时段中重新选择。'
    elif facts['canWait']:
        answer = f'{window} 暂无可约时段。可以登记候补，或换个时间再查。'
        budget = f'预算 {_money(request.budgetFen)}，' if request.budgetFen is not None else ''
        actions = [dict(kind='visit.waitlist', title='候补 · ' + item.data['name'],
                        detail=f'{window} · {budget}{cost}。登记不占位，不会自动预约。',
                        button='确认登记候补', payload=request.model_dump(mode='json'))]
    else:
        answer = f"{window} 不能安排完整的 {item.data['minutes']} 分钟护理。请调整到店和离店时间。"
    return _reply(answer, evidence=evidence, actions=actions, tools=tools, memory=memory,
                  suggestions=['换到明天下午', '改为全天', '转人工'])


def _steps(s, actor, service):
    if not service or service.store != actor.store or not service.data.get('active'):
        return None
    approved = entry.published(s, actor.store, [service])[service.id]
    if approved:
        return approved['steps']
    if concierge._sample(s.get(Store, actor.store), service):
        return '体验示例 · ' + concierge.SAMPLES[service.id][1]
    return None


def _customer(s, actor, text, slots, previous):
    intent = slots.get('intent')
    if re.search('重新开始|清除条件|从头开始', text):
        previous = {}
    ordinal = None
    if pick := re.fullmatch(r'(?:好的?[,，]?|那|我|帮我|就|要|选|约|定|订|第)*([一二三123])(?:个|档|项|条|时段|吧|了|的|[。!])*', text):
        ordinal = '一二三123'.index(pick[1]) % 3
        slots = {}
        if not previous.get('times') and ordinal < len(previous.get('serviceNames', [])):
            slots['serviceName'] = previous['serviceNames'][ordinal]
            ordinal = None
    items = _catalog(s, actor)
    names = [v.data['name'] for v in items[:3]]
    store = s.get(Store, actor.store)
    if re.search('营业时间|几点开门|几点关门|几点打烊', text):
        return _reply(f"门店营业时间为 {store.data['opens']}–{store.data['closes']}。", suggestions=names, tools=['营业时间'])
    usual = None
    if intent == 'usual' or re.search('照旧|老样子|上次.{0,6}(一样|同款|项目|那个|再约)|再约上次', text) or previous.get('usual'):
        usual = _usual(s, actor)
        if not usual:
            return _reply('没有找到你在本店已完成的服务。选一个在售项目，我来查可约时间。',
                          suggestions=names, tools=['本人服务历史'])
        if previous.get('usual') and intent != 'usual':
            current = _match(items, text, slots, {}, None)
            if (len(current) != len(items) and not any(v.id == usual.data['service'] for v in current)
                    or re.search('换个项目|其他项目|重新推荐', text)):
                usual = None
    try:
        day, start, stop = _window(text, store, slots, previous, usual if not previous.get('usual') else None)
    except (TypeError, ValueError):
        return _reply('请提供今天起 90 天内的日期，到店时间需早于离店时间。', suggestions=['明天下午', '后天上午'],
                      memory=previous)
    prefs = _preferences(text, slots, previous)
    memory = dict(day=day.isoformat(), earliest=start, latest=stop, usual=bool(usual), **prefs)
    matches = _match(items, text, slots, previous, usual)
    if not matches:
        return _reply('没有找到对应的在售项目。可以换个项目，或请店员协助。', suggestions=names + ['转人工'],
                      tools=['在售项目'], memory={**memory, 'usual': False})
    offered, reasons = [], []
    for item in matches:
        card = booking.eligible_card(actor, item.id, day)
        cost = _cost(item.data, card, prefs['allowExistingCard'])
        extra = 0 if card and prefs['allowExistingCard'] else item.data['priceFen']
        if prefs['budgetFen'] is not None and extra > prefs['budgetFen']:
            reasons.append(f"{item.data['name']}预计另付 {_money(extra)}，超出预算")
        elif prefs['minutes'] is not None and item.data['minutes'] > prefs['minutes']:
            reasons.append(f"{item.data['name']}需 {item.data['minutes']} 分钟，超过可用时长")
        else:
            offered.append((extra, item, cost))
    if len(matches) == 1:
        memory['serviceName'] = matches[0].data['name']
    if not offered:
        return _reply('没有符合全部条件的项目。可以调整预算或时长。', evidence=reasons[:3], memory=memory,
                      tools=['在售项目', '本人次卡'], suggestions=['预算不限', '时长不限', '转人工'])
    offered.sort(key=lambda entry: entry[0])
    if len(offered) > 1 or re.search('先看看|只看|不预约|了解|先不约|多少钱|价格|流程|步骤|介绍', text):
        evidence = []
        for _, service, cost in offered[:3]:
            data = service.data
            evidence.append(f"{data['name']} · {data['minutes']} 分钟 · 标价 {_money(data['priceFen'])} · {cost}")
            if re.search('步骤|流程|介绍|包含|做什么', text):
                evidence.append(_steps(s, actor, service) or '本店暂未公开具体步骤，可向店员了解。')
        answer = '按预计另付金额从低到高列出。想查哪一项的时间？' if len(offered) > 1 else '这是目前的项目资料，尚未预约。'
        memory['serviceNames'] = [v.data['name'] for _, v, _ in offered[:3]]
        return _reply(answer, evidence=evidence, suggestions=memory['serviceNames'],
                      tools=['在售项目', '本人次卡'], memory=memory)
    item = offered[0][1]
    memory['serviceName'] = item.data['name']
    return _choices(s, actor, item, memory, usual, ordinal, previous)


_PRIVATE = re.compile(r'内部(?:备注|记录|提示|交接|说明)?|仅内部|私密备注|店内备注|别告诉顾客|不对客|交接备注|备注')
_ADVICE = re.compile(r'护理建议|居家建议|回家后?|居家护理|建议|提醒(?:顾客)?|嘱咐(?:顾客)?|之后注意')
_MEDICAL = re.compile(r'确诊|诊断|疗效|治愈|治疗|处方|开药|用药|药膏|湿疹|皮炎|抗生素|激素|药物|消炎药|根治')
_STRIP = ' ，。,.!！:：、；;\n'


def public_dictation(text):
    text = re.sub(r'(?<=[，。；,; ])(?=(?:顾客|客人|她)?(?:希望|想要|偏好|下次|习惯|喜欢|不喜欢))','内部备注',text,count=1)
    return _PRIVATE.split(text,maxsplit=1)[0].strip()


def _sections(text, slots):
    """Separate private material first. Accept public model spans only from the public dictation."""
    text = re.sub(r'(?<=[，。；,; ])(?=(?:顾客|客人|她)?(?:希望|想要|偏好|下次|习惯|喜欢|不喜欢))', '内部备注', text, count=1)
    parts = _PRIVATE.split(text, maxsplit=1)
    private = parts[1].strip(_STRIP) if len(parts) == 2 else str(slots.get('internalNotes') or '').strip()
    if not _PRIVATE.search(text) and private and private not in text:
        private = ''
    public = parts[0].replace(private, '') if private else parts[0]
    public = re.sub(r'^(?:请|帮我|给我|整理|生成|记下|写一下|写|记录|口述|本次|护理记录|服务记录|护理草稿|服务摘要|摘要|[:：，, ])+', '', public)
    phrases = _ADVICE.split(public, maxsplit=1)
    summary = phrases[0].strip(_STRIP)
    advice = phrases[1].strip(_STRIP) if len(phrases) > 1 else ''
    proposed = slots.get('summary')
    suggested = slots.get('aftercare')
    if isinstance(proposed, str) and proposed.strip() and proposed.strip() in summary:
        summary = proposed.strip()
    if isinstance(suggested, str) and suggested.strip() and suggested.strip() in public:
        advice = suggested.strip()
        summary = summary.replace(advice, '').strip(_STRIP)
    return {'summary': summary, 'aftercare': advice, 'internalNotes': private}


def _describe(row):
    start, end = row.start.astimezone(ZONE), row.end.astimezone(ZONE)
    return f"{start:%m月%d日 %H:%M}–{end:%H:%M} · {row.data['serviceName']} · {row.data['customerName']}"


def _staff(s, actor, text, slots, previous):
    _, _, query = schedule.scoped(s, actor)
    query = query.order_by(Appointment.start, Appointment.id)
    continuing = previous.get('awaitingCare') and not re.search('下一|日程|安排|几点|取消|算了', text)
    if not continuing and slots.get('intent') != 'care' and not re.search('口述|记录|草稿|摘要|做了|完成了|内部|护理建议|帮我记', text):
        row = s.scalar(query.where(Appointment.status.in_(('scheduled', 'arrived')),
                                   Appointment.end > booking.now()).limit(1))
        if not row:
            return _reply('你的日程里暂无后续待接待预约。', tools=['本人日程'], suggestions=['整理护理记录'])
        evidence = [f"床位 {row.bed} · {row.data['minutes']} 分钟", '已到店' if row.status == 'arrived' else '待到店']
        tools = ['本人日程']
        if re.search('准备|备品|步骤|流程', text):
            service = s.get(Service, row.data['service'])
            steps = _steps(s, actor, service) if service and service.data['name'] == row.data['serviceName'] else None
            evidence.append('接待前请核对床位、项目和本次护理偏好。')
            evidence.append(steps or '本店尚未公开项目步骤，请按店内流程核对备品。')
            tools.append('项目资料')
        return _reply(f'下一单是 {_describe(row)}。', evidence=evidence, tools=tools, suggestions=['整理护理记录'], visits=[row.id])
    role_mapping.require_permission(s, actor, 'care.read')
    role_mapping.require_permission(s, actor, 'care.write')
    if _MEDICAL.search(text):
        return _reply('请仅记录本次服务事实和已沟通的日常护理事项。这里不生成诊断、治疗或用药建议。')
    values = _sections(text, slots)
    if not values['summary'] or '我会补充实际过程' in text:
        return _reply('请口述本次做了什么。居家建议和内部备注可以分开说，我会分别整理。',
                      memory={'awaitingCare': True})
    active = list(s.scalars(query.where(Appointment.status.in_(('arrived', 'in_service')))))
    named = [a for a in active if a.data['customerName'] in text or a.id in text]
    if named:
        active = named
    if len(active) != 1:
        if active:
            return _reply('有多单可编辑，请在口述时说明顾客或预约号，避免记错人。',
                          evidence=[f'{_describe(a)} · {a.id}' for a in active[:5]], tools=['本人日程'], visits=[a.id for a in active[:5]])
        return _reply('你目前没有已到店或服务中的预约。以下仅是预览，实际到店后再整理保存。',
                      evidence=[f'服务摘要 · {values["summary"]}', f'护理建议 · {values["aftercare"] or "未提及"}',
                                f'内部备注 · {values["internalNotes"] or "未提及"}'], tools=['本人日程', '口述整理'])
    row = active[0]
    prior = care_records.latest(s, row)
    if prior:
        for key, old in (('summary', prior.summary), ('aftercare', prior.aftercare), ('internalNotes', prior.internal_notes)):
            if old and old not in values[key]:
                values[key] = (old + '\n' + values[key]).strip()
    fields = [_field('summary', '服务摘要 · 完工核对发布后顾客可见', values['summary']),
              _field('aftercare', '护理建议 · 完工核对发布后顾客可见', values['aftercare']),
              _field('internalNotes', '内部备注 · 顾客不可见', values['internalNotes'])]
    action = dict(kind='visit.care', title='护理草稿', detail=_describe(row), button='确认保存草稿', fields=fields,
                  payload={'appointment': row.id, 'appointmentVersion': row.revision,
                           'baseVersion': prior.revision if prior else 0})
    return _reply('请核对顾客和三段内容，保存后仍是草稿。完工发布需另行核对。', actions=[action], visits=[row.id],
                  tools=['本人日程', '口述整理'], evidence=[f'已有第 {prior.revision} 版，已保留原文'] if prior else [])


def plan(s, actor, text: str, slots: dict, previous: dict) -> dict:
    actor = _actor(s, actor)
    if actor.role == 'staff':
        return _staff(s, actor, text.strip(), slots, previous or {})
    clean = re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))
    if slots.get('intent') == 'handoff' or concierge.HUMAN.search(clean) or _HUMAN.search(clean):
        return _handoff(text.strip())
    return _customer(s, actor, clean, slots, previous or {})


def _send_handoff(s, actor, message, key, task_id=None):
    if not isinstance(message, str) or not 0 < len(message.strip()) <= 2000:
        booking.fail('INVALID_MESSAGE', '请填写 1 至 2000 字的留言', 422)
    query = select(Task).where(Task.store == actor.store,Task.actor == actor.id,Task.human.is_(True))
    if task_id:
        query=query.where(Task.id==task_id)
    thread=s.scalar(query.order_by(Task.id).limit(1).with_for_update())
    if task_id and not thread:
        booking.fail('CLOSED','原接待会话已结束，请重新发起')
    if not thread:
        thread = Task(id=booking.uid(), store=actor.store, actor=actor.id, version=1)
        reception.request(thread)
        s.add(thread)
        s.flush()
    else:
        thread.version += 1
        if not thread.result.get('waitingSince'):
            thread.result = {**thread.result, 'waitingSince': booking.now().isoformat()}
    s.add(Message(id=booking.uid(), task=thread.id, actor=actor.id, client_id=key,
                  body=message.strip(), result={}))
    journey.audit(s, actor, 'reception.request', task=thread.id)
    return {'message': '已将留言交给本店人工接待。可在任务记录查看回复。', 'target': '任务记录', 'taskId': thread.id}


def confirm(s, actor, kind, payload, fields: dict, key: str) -> dict:
    booking.lock_store(s, actor)
    actor = _actor(s, actor)
    if actor.role == 'staff' and kind == 'visit.care':
        role_mapping.require_permission(s, actor, 'care.write')
        if set(fields) != {'summary', 'aftercare', 'internalNotes'}:
            booking.fail('INVALID_FIELDS', '请核对摘要、护理建议和内部备注', 422)
        try:
            body = CareInput(appointmentVersion=payload['appointmentVersion'], baseVersion=payload['baseVersion'],
                             requestKey=key, **fields)
        except ValidationError:
            booking.fail('INVALID_FIELDS', '摘要不能为空，每一栏最多 2000 字', 422)
        if _MEDICAL.search(body.summary + body.aftercare) or _PRIVATE.search(body.summary + body.aftercare):
            booking.fail('INVALID_FIELDS', '请移除诊疗建议，并把内部信息单独填入内部备注', 422)
        result = care_records.save(s, actor, payload['appointment'], body)
        return {'message': f"已保存第 {result['revision']} 版护理草稿。顾客暂不可见。", 'target': '预约日历'}
    if actor.role != 'customer' or kind == 'visit.care':
        booking.fail('FORBIDDEN', '当前身份无权执行此操作', 403)
    if kind == 'visit.handoff':
        return _send_handoff(s, actor, fields.get('message'), key, payload.get('taskId'))
    if kind == 'visit.select':
        return {'message': '已重新核对档期和费用。点击确认预约后才会提交。', 'actions': [_review(s, actor, payload)]}
    if kind == 'visit.book':
        from app.main import ConfirmInput

        result = booking.confirm(s, actor, ConfirmInput(**payload, key=key))
        return {'message': f"已预约 {result['serviceName']}，{result['start'][:10]} {result['start'][11:16]}。"
                           f"预约号 {result['id']}，未扣款或扣次。", 'target': '预约日历'}
    if kind == 'visit.waitlist':
        result = concierge.join(s, actor, WaitRequest(**payload, requestKey=key))
        return {'message': f"已登记 {result['day']} {result['name']} 候补，尚未占位。", 'target': '门店工作台'}
    booking.fail('INVALID_ACTION', '不支持这项操作', 422)

