"""Store operations for the assistant. Model text never selects a write target or supplies money."""
from dataclasses import asdict
from datetime import date, timedelta
import re
from types import SimpleNamespace

from sqlalchemy import and_, func, or_, select

from app.db.models import Appointment, FollowUpTask, LedgerOrder, Person, Service, Store
from app.db.operations import OperationRecord
from app.services import (
    booking, business_brief as brief, concierge, customer_profile, marketing_content,
    promo_studio, publishing, retention, role_mapping, scheduling_rules, team_ops,
)
from app.services.schedule import ZONE

DAY = timedelta(days=1)
REPORT = {'analytics.view', 'appointment.view', 'ledger.view'}
RECALL = {'customer.read', 'retention.view'}
STUDIO = {'schedule.view', 'appointment.view', 'content.manage', 'publish.manage'}
TEAM = {'schedule.view', 'appointment.view', 'masterdata.manage'}
REVIEW_PROMPT = '看昨天的业绩，找出最需要我处理的事，把任务交给合适的人'
PROMO_PROMPT = '给明天有空档的项目做个推广'
RECALL_PROMPT = '找出可以回访的顾客，写回访草稿'


def _access(s, actor):
    p = booking.current_actor(s, actor)
    if p.role != 'manager':
        booking.fail('FORBIDDEN', '只有经营人员可以使用此工具', 403)
    return p, set(role_mapping.permissions_for(p, s))


def _studio(s, p, perms):
    return STUDIO <= perms and role_mapping.role_code(p) == 'store_manager' and publishing.can_publish(s, p)


def _date(text, slots, default):
    today = booking.now().astimezone(ZONE).date()
    aliases = {'昨天': -1, '昨日': -1, '今天': 0, '今日': 0, '明天': 1,
               '明日': 1, '后天': 2, '前天': -2}
    matches = re.findall(r'\d{4}-\d{2}-\d{2}|' + '|'.join(aliases), text)
    # Separate past results from future campaigns when the same turn asks for both.
    value = (matches[-1 if default == '明天' else 0] if matches else slots.get('day') or default)
    if len(matches) > 1:
        value = next((v for v in matches if aliases.get(v) == aliases[default]), value)
    if value in aliases:
        return today + aliases[value] * DAY
    try:
        day = date.fromisoformat(value)
        if 2 <= day.year <= 9998:
            return day
    except (ValueError, TypeError):
        pass
    booking.fail('INVALID_DATE', '请指定一个有效的营业日期', 422)


def _result(answer, intent, evidence=(), actions=(), tools=(), suggestions=(), **memory):
    return {'answer': answer, 'evidence': list(evidence), 'actions': list(actions),
            'tools': list(tools), 'suggestions': list(suggestions), 'memory': {'intent': intent, **memory}}


def _copy(value, default, limit):
    # All figures, dates, comparisons, eligibility and appointment details are attached by the server.
    text = value.strip() if isinstance(value, str) else ''
    if (not text or len(text) > limit or not marketing_content.precheck('栖屿', text)['ok']
            or re.search(r'\d|[￥¥%折赠]|优惠|特价|免费|限时|名额|仅剩|治愈|疗效|保证|承诺|永久|'
                         r'半价|免单|减免|打折|[一二三四五六七八九十百千两零〇]+(?:元|块|折|成|分钟|小时|次|天)|'
                         r'增长|减少|下滑|下降|增加|因为|由于|导致|造成|归因|原因|已发送|已发布|已联系|已派|'
                         r'http|微信号|电话|姓名|先生|女士|[<>]', text, re.I)):
        return default
    return text


def _field(fields, name, limit):
    text = fields.get(name)
    if not isinstance(text, str) or not text.strip() or len(text.strip()) > limit:
        booking.fail('INVALID_CONTENT', f'请填写 1 至 {limit} 字的内容', 422)
    return text.strip()


def _pending(stores):
    # Same join as settlements.items. A pass redemption or waiver is also a settlement.
    return select(Appointment).outerjoin(LedgerOrder, and_(
        LedgerOrder.store == Appointment.store, LedgerOrder.customer == Appointment.customer,
        LedgerOrder.data['appointmentId'].as_string() == Appointment.id,
    )).where(Appointment.store.in_(stores), Appointment.status == 'completed', LedgerOrder.id.is_(None))


def _report(s, p, day, home=False):
    stores, _, complete = brief._scope(s, p, 'home' if home else 'all')
    if not complete:
        stores = stores[:1]
    rows = brief._metrics(s, stores, day, booking.now())
    query = _pending([x.id for x in stores]).with_only_columns(
        Appointment.store, func.count()).group_by(Appointment.store)
    pending = dict(s.execute(query).all())
    for r in rows:
        r['pendingNow'] = pending.get(r['id'], 0)
    return rows, complete


def _candidates(s, p):
    """Apply the profile thresholds to one grouped visit query, respecting explicit opt-in."""
    today = booking.now().astimezone(ZONE).date()
    last = select(Appointment.customer, func.max(Appointment.start).label('stamp')).where(
        Appointment.store == p.store, Appointment.status.in_(('arrived', 'in_service', 'completed')),
    ).group_by(Appointment.customer).subquery()
    booked = select(Appointment.customer).where(
        Appointment.store == p.store, Appointment.status == 'scheduled', Appointment.end > booking.now())
    # Do not immediately select the same person again after a result, including a refusal.
    covered = select(FollowUpTask.id).where(
        FollowUpTask.store == p.store, FollowUpTask.customer == Person.id,
        FollowUpTask.status.in_(('draft', 'confirmed')),
        or_(FollowUpTask.data['outcome'].as_string().is_(None),
            FollowUpTask.created_at >= last.c.stamp)).exists()
    query = select(Person, last.c.stamp).join(last, Person.id == last.c.customer).where(
        Person.store == p.store, Person.role == 'customer', Person.active.is_(True),
        Person.id.not_in(booked), ~covered
    ).order_by(last.c.stamp, Person.id).execution_options(populate_existing=True)
    out = []
    for customer, stamp in s.execute(query):
        visited = stamp.astimezone(ZONE).date()
        level, days = customer_profile.risk_of(visited, today)
        prefs = (customer.data or {}).get('contactPrefs') or {}
        if (level in retention.SUGGESTIONS and prefs.get('allowMarketing') is True
                and not prefs.get('denied') and not prefs.get('manualTakeover')):
            out.append({'customer': customer.id, 'name': customer.name, 'last': visited.isoformat(),
                        'days': days, 'level': level})
    return out


def _offers(s, p, day, name='', earliest='00:00', latest='23:59'):
    store = s.get(Store, p.store)
    store_name = (store.data.get('name') or '').strip()
    if not store_name or store.data.get('status', 'active') != 'active' or earliest >= latest:
        return []
    choices = []
    for service in s.scalars(select(Service).where(Service.store == p.store).order_by(
            Service.id).execution_options(populate_existing=True)):
        offer = promo_studio._offer(store_name, service)
        if not offer or (name and name not in offer.name):
            continue
        times, _ = concierge.available_times(s, store, service, None, day, earliest, latest)
        if times:
            first = times[0]
            choices.append({'offer': asdict(offer), 'day': day.isoformat(),
                            'start': first['start'].strftime('%H:%M'), 'end': first['end'].strftime('%H:%M')})
    return sorted(choices, key=lambda x: (x['start'], x['end']))


def context(s, actor):
    """Explicit allowlist for model input. No row identifiers, people, notes or store names."""
    p, perms = _access(s, actor)
    today = booking.now().astimezone(ZONE).date()
    facts = {'today': today.isoformat()}
    if REPORT <= perms:
        rows, complete = _report(s, p, today - DAY)
        facts.update(complete=complete, yesterday=[
            {'store': f'分店{i}' if i else '本店',
             **{k: r[k] for k in (*brief.METRICS, 'pendingNow')}} for i, r in enumerate(rows)])
    if RECALL <= perms:
        facts['eligibleFollowups'] = len(_candidates(s, p))
    if _studio(s, p, perms):
        facts['tomorrow'] = [{'service': item['offer']['name'], 'start': item['start'], 'end': item['end']}
                             for item in _offers(s, p, today + DAY)[:6]]
    return facts


def opportunities(s, actor):
    facts = context(s, actor)
    items = []
    if rows := facts.get('yesterday'):
        net = sum(x['netFen'] for x in rows)
        refunded = sum(x['refundedFen'] for x in rows)
        arrivals = sum(x['arrivals'] for x in rows)
        scope = f"{len(rows)} 家店" if len(rows) > 1 else '本店'
        items.append({'title': f'昨天 {scope}净收 {brief._money(net)}',
                      'detail': f'退款 {brief._money(refunded)}，到店 {arrivals} 单。查看明细和优先事项。',
                      'prompt': REVIEW_PROMPT if 'tomorrow' in facts else '分析昨天本店业绩和待处理事项'})
        if pending := rows[0]['pendingNow']:
            items.append({'title': f'本店有 {pending} 单完工待结算',
                          'detail': '按完工时间查找最早一笔，核对服务交接。',
                          'prompt': '本店目前还有哪些完工未结算的服务？请安排原服务员工复核'})
    if offers := facts.get('tomorrow'):
        item = offers[0]
        items.append({'title': f"明天 {item['start']} 可约{item['service']}",
                      'detail': '按现有班次和床位拟文案，核对后制作海报和短片。', 'prompt': PROMO_PROMPT})
    if 'eligibleFollowups' in facts:
        count = facts['eligibleFollowups']
        items.append({'title': f'本店有 {count} 位顾客可回访' if count else '查看本店回访筛选结果',
                      'detail': f'已核查 {customer_profile.WATCH_DAYS} 天未到店、联系许可和现有待办。',
                      'prompt': RECALL_PROMPT})
    return items[:4]


def _priority(row):
    return (row['pendingNow'], -row['deltaFen'], row['refundedFen'], row['cancelled'])


def _receiver(s, p, row, day, perms):
    if not TEAM <= perms or not team_ops._manager(s, p):
        return None
    common = {'store': row['id'], 'name': row['name'], 'day': day.isoformat(),
              'facts': {k: row[k] for k in ('paidFen', 'refundedFen', 'deltaFen', 'arrivals', 'pendingNow')}}
    if row['id'] != p.store:
        if row['id'] in team_ops._branches(s, p):
            return {**common, 'recipient': row['name'] + '店长', 'reason': '该店店长可在本店核对账本及服务交接',
                    'title': f'{day:%m月%d日}经营复核',
                    'note': f'请复核 {day} 的收退款、到店及完工结算记录，回填核对结果。'}
        return None
    if 'workflow.manage' not in perms:
        return None
    now = booking.now().astimezone(ZONE)
    today = now.date().isoformat()
    roster = s.scalars(select(Person).where(
        Person.store == p.store, Person.role == 'staff', Person.active.is_(True)
    ).order_by(Person.id).execution_options(populate_existing=True))
    available = {person.id: person for person in roster
                 if not scheduling_rules.on_leave(person, today)
                 and any(x.get('date') == today and x['end'][:5] > now.strftime('%H:%M')
                         for x in person.data.get('shifts', []))
                 and {'schedule.view', 'appointment.view'} <= set(role_mapping.permissions_for(person, s))}
    if not available:
        return None
    if row['pendingNow']:
        finished = func.coalesce(Appointment.service_completed_at, Appointment.end)
        assigned = select(OperationRecord.id).where(
            OperationRecord.store == p.store, OperationRecord.kind == 'team.assignment',
            OperationRecord.status == 'pending',
            OperationRecord.data['appointment'].as_string() == Appointment.id).exists()
        visit = s.scalar(_pending([p.store]).where(Appointment.staff.in_(available), ~assigned)
                         .order_by(finished, Appointment.id).limit(1))
        if not visit:
            return None
        stamp = (visit.service_completed_at or visit.end).astimezone(ZONE)
        service = visit.data.get('serviceName', '护理服务')
        return {**common, 'staff': visit.staff, 'recipient': available[visit.staff].name,
                'appointment': visit.id, 'revision': visit.revision,
                'reason': f'原服务员工今天有班，可核对 {stamp:%m月%d日 %H:%M} 完工的{service}',
                'title': f'{stamp:%m月%d日 %H:%M} {service} · 交接复核',
                'note': '请核对本人这次完工记录和交接情况，回填结果。收款、扣次由店长另行核实。'}
    start, end = team_ops._window(now.date())
    counts = dict(s.execute(select(Appointment.staff, func.count()).where(
        Appointment.store == p.store, Appointment.staff.in_(available), Appointment.start >= start,
        Appointment.start < end, Appointment.status.in_(team_ops.ACTIVE)
    ).group_by(Appointment.staff)).all())
    person = min(available.values(), key=lambda emp: counts.get(emp.id, 0))
    return {**common, 'staff': person.id, 'recipient': person.name,
            'reason': f'今天有班，待服务及进行中的预约较少（{counts.get(person.id, 0)} 单）',
            'title': f'{day:%m月%d日}服务交接复核',
            'note': '请复核本人服务交接，回填有无遗漏和需要店长协助的事项。'}


def _review(s, p, perms, text, slots):
    intent = 'manager.review'
    if not REPORT <= perms:
        return _result('当前岗位缺少账本或预约查看权限，无法生成经营分析。', intent)
    day = _date(text, slots, '昨天')
    today = booking.now().astimezone(ZONE).date()
    rows, complete = _report(s, p, day, '本店' in text and not re.search('两店|分店|跨店', text))
    tools = ['门店授权', '交易账本', '预约日历', '完工结算']
    if day > today:
        return _result(f'{day} 尚未结束，暂时没有可比较的当日实收。', intent,
                       [f"{r['name']} · 待服务 {r['scheduled']} 单，候补 {r['waiting']} 条" for r in rows],
                       tools=tools, suggestions=[PROMO_PROMPT], day=day.isoformat())

    evidence = [f"{r['name']} · 实收 {brief._money(r['paidFen'])}，退款 {brief._money(r['refundedFen'])}，"
                f"净收 {brief._money(r['netFen'])}，{brief._change(r)}。到店 {r['arrivals']} 单，"
                f"取消 {r['cancelled']} 单，当前累计待结算 {r['pendingNow']} 单。" for r in rows]
    evidence.append('账本按上海入账日，预约按开始日。待结算包含往日已完工但还未关联订单的服务。')
    partial = not complete or (len(rows) == 1 and re.search('两店|分店|跨店|连锁|两家店', text))
    if partial:
        evidence.append('本次只列本店，未取得完整的分店汇总授权。')
    total = {k: sum(r[k] for r in rows) for k in brief.METRICS}
    scope = f'{len(rows)} 家授权门店' if len(rows) > 1 else '本店'
    answer = (f"{day} {scope}净收 {brief._money(total['netFen'])}，{brief._change(total)}。"
              f"实收 {brief._money(total['paidFen'])}，退款 {brief._money(total['refundedFen'])}。")
    if day == today:
        answer += '今天只算到现在，对比的是昨天全天。'
    branch_only = bool(re.search(r'派给分店|发给分店|分店店长|跨店派单|给分店|让分店', text))
    focus = max(rows[1:] if branch_only and len(rows) > 1 else rows, key=_priority)
    if focus['pendingNow']:
        answer += f"先核对{focus['name']}累计 {focus['pendingNow']} 单完工未结算。缺少结算记录，尚不能认定漏收。"
    elif focus['deltaFen'] < 0 or focus['refundedFen']:
        answer += f"建议先核对{focus['name']}的收退款凭证和服务交接。账本不能直接说明变动原因。"
    else:
        answer += '未发现完工待结算事项。可先复核到店和取消记录。'
    advice = _copy(slots.get('analysis'), '', 120)
    if advice and advice.startswith(('建议', '请', '可先', '优先核对', '先核对')):
        answer += '\n' + advice
    actions = []
    if not partial and not re.search('只看|只查|不要派|不派|先别派|不用派', text):
        receiver = _receiver(s, p, focus, day, perms)
        if receiver:
            title = f"交给{receiver['recipient']} · {receiver['title']}"
            note = _copy(slots.get('taskNote'), '', 90)
            # Never delegate a financial operation or share figures with a service provider.
            if note and not re.search(r'收|退|账|款|业绩|营收|扣|联系|客户|顾客|金额|订单|派单|门店|分店', note):
                note = (receiver['note'] + note)[:160]
            else:
                note = receiver['note']
            actions.append({'kind': 'manager.assign', 'title': title, 'detail': receiver['reason'],
                            'button': '确认派发站内任务',
                            'fields': [{'key': 'taskNote', 'label': '任务说明', 'value': note, 'multiline': True}],
                            'payload': receiver})
            tools.append('团队排班与分工')
        elif re.search('交给|派单|指派|安排|分派', text):
            answer += '暂时没有符合分工条件的新任务，请检查已有任务或员工班次。'
    suggestions = []
    if _studio(s, p, perms):
        offers = _offers(s, p, today + DAY)
        if offers:
            offer = offers[0]
            evidence.append(f"本店明天 {offer['start']}–{offer['end']} 可约{offer['offer']['name']}，尚未占位。")
            tools.append('本店预约查档')
            suggestions.append(PROMO_PROMPT)
    if RECALL <= perms:
        count = len(_candidates(s, p))
        evidence.append(f'本店当前有 {count} 位符合联系许可、未到店天数和回访排重条件的顾客。')
        tools.append('联系许可与回访')
        if count:
            suggestions.append(RECALL_PROMPT)
    return _result(answer, intent, evidence, actions, tools, suggestions, day=day.isoformat())


def _promo_facts(choice):
    offer = promo_studio.Offer(**choice['offer'])
    return (f"{offer.storeName} · {offer.name}，约 {offer.minutes} 分钟，门店价 {offer.price} 元。"
            f"{choice['day']} {choice['start']}–{choice['end']} 目前可约，实际以预约确认为准。")


def _promo(s, p, perms, text, slots, previous):
    intent = 'manager.promo'
    if not _studio(s, p, perms):
        return _result('当前岗位没有本店排班及推广制作权限，不能生成推广素材。', intent)
    today = booking.now().astimezone(ZONE).date()
    revise = previous.get('intent') == intent and re.search('换|改|这个|刚才|重写|语气|风格|再来|短一点', text)
    if revise:
        slots = {**previous, **slots}
        if re.search('上午|下午|晚上|明晚|全天', text):
            slots.pop('earliest', None)
            slots.pop('latest', None)
    day = _date(text, slots, '明天')
    store = s.get(Store, p.store)
    _, early, late = concierge._window(text, store, today)
    if '下午' in text and '晚上' not in text:
        late = min(late, '18:00')
    if not re.search(r'\d[:：]\d', text):
        early, late = slots.get('earliest') or early, slots.get('latest') or late
    if not all(isinstance(x, str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', x) for x in (early, late)):
        return _result('请指定开始和结束时间，例如明天下午 14:00 到 16:00。', intent)
    name = next((word for word in ('眼周', '面部', '补水', '水光', '修护', '舒缓')
                 if word in text.replace('眼部', '眼周')), '') or slots.get('serviceName') or ''
    if day < today:
        return _result('推广需要未来可约时段，请换一个日期。', intent, suggestions=[PROMO_PROMPT])
    tools = ['在售项目', '班次与技能', '预约占用和可用床位']
    choices = _offers(s, p, day, name, early, late)
    if not choices:
        return _result(f'{day} {early}–{late} 没有找到符合条件的在售项目和完整空档。未制作素材。',
                       intent, tools=tools, suggestions=['给后天有空档的项目做个推广'])
    choice = choices[0]
    service = choice['offer']['name']
    heading = ' '.join(_copy(slots.get('headline'), '把一段时间留给自己', 20).split())
    caption = _copy(slots.get('caption'), '想安排一次护理吗？告诉我们方便到店的时间，先了解服务步骤再决定。', 300)
    facts = _promo_facts(choice)
    action = {'kind': intent, 'title': f'{service} · 推广草稿', 'detail': facts,
              'button': '确认制作海报和短片', 'payload': choice,
              'fields': [{'key': 'headline', 'label': '海报和短片标题', 'value': heading},
                         {'key': 'caption', 'label': '推广文案（将附上项目、价格和空档）',
                          'value': caption, 'multiline': True}]}
    evidence = [f'已检查 {day} {early}–{late} 的排班、项目资质、预约和床位。']
    if len(choices) > 1:
        evidence.append('还可以选择' + '、'.join(
            f"{item['offer']['name']}（{item['start']} 起）" for item in choices[1:4]))
    return _result(f"推荐{service}，可从 {choice['start']} 开始。"
                   '按最早能安排、同一时间优先短项目挑选。核对后只在本地制作，不占位、不发布。',
                   intent, evidence, [action], tools,
                   [f"改成推广{item['offer']['name']}" for item in choices[1:3]],
                   day=day.isoformat(), serviceName=service, earliest=early, latest=late)


def _followup(s, p, perms, slots):
    intent = 'manager.followup'
    if not RECALL <= perms:
        return _result('当前岗位没有本店客户回访查看权限。', intent)
    candidates = _candidates(s, p)
    evidence = [f'距上次到店至少 {customer_profile.WATCH_DAYS} 天，按间隔从长到短排列。',
                '只纳入明确允许营销的顾客。已排除拒联、人工接管、已预约、有待办或上次到店后已跟进的顾客。']
    answer = f'本店有 {len(candidates)} 位顾客符合回访条件。'
    actions = []
    if 'customer.manage' not in perms:
        answer += '当前岗位仅能查看统计，不能新建回访。'
    elif candidates:
        today = booking.now().astimezone(ZONE).date().isoformat()
        answer += f'已拟好 {min(3, len(candidates))} 份，逐位核对后存入站内，不发送给顾客。'
        for item in candidates[:3]:
            value = _copy(slots.get('followup'), '您好，最近还好吗？想听听您上次护理后的感受。'
                          '如果有新的到店计划，可以告诉我们方便的时间。', 500)
            actions.append({'kind': intent, 'title': f"{item['name']} · 回访草稿",
                            'detail': f"上次到店 {item['last']}，已间隔 {item['days']} 天。计划 {today} 跟进。",
                            'button': '确认保存站内草稿', 'payload': {**item, 'dueDate': today},
                            'fields': [{'key': 'followup', 'label': '回访话术', 'value': value, 'multiline': True}]})
    return _result(answer, intent, evidence, actions, ['顾客到店记录', '联系许可', '回访和复约排重'])


def plan(s, actor, text: str, slots: dict, previous: dict) -> dict:
    p, perms = _access(s, actor)
    intent = slots.get('intent')
    if intent not in ('manager.review', 'manager.promo', 'manager.followup'):
        if re.search('推广|海报|短片|短视频|宣传|文案|空档', text):
            intent = 'manager.promo'
        elif re.search('回访|随访|流失|召回|留存', text):
            intent = 'manager.followup'
        elif re.search('刚才|换成|改成|换到|改到', text):
            intent = previous.get('intent')
    if intent == 'manager.promo':
        return _promo(s, p, perms, text, slots, previous)
    if intent == 'manager.followup':
        return _followup(s, p, perms, slots)
    return _review(s, p, perms, text, slots)


def _assign(s, p, perms, data, fields, key):
    if not (REPORT | TEAM) <= perms or not team_ops._manager(s, p):
        booking.fail('FORBIDDEN', '当前岗位无权派单', 403)
    day = date.fromisoformat(data['day'])
    rows, complete = _report(s, p, day, data['store'] == p.store)
    selected = next((r for r in rows if r['id'] == data['store']), None)
    if not selected or not complete:
        booking.fail('FORBIDDEN', '门店授权已变化，不能派单', 403)
    if _receiver(s, p, selected, day, perms) != data:
        booking.fail('STALE_TASK', '经营数据、权限或接收人有变化，请重新核对')
    note = _field(fields, 'taskNote', 160)
    if data['store'] != p.store:
        req = SimpleNamespace(store=data['store'], requestKey=key, note=note, template=None)
        result = team_ops.dispatch(s, p, req)
    else:
        team_ops._staff(s, p.store, data['staff'])
        details = {'day': data['day'], 'title': f"{data['recipient']} · {data['title']}", 'note': note}
        if 'appointment' in data:
            details['appointment'] = data['appointment']
        result = team_ops._new(s, p, 'team.assignment', data['staff'], details)
    return {'message': f"已交给{data['recipient']}，站内任务 {result['id'][:8]} 等待回执。", 'target': '团队协作'}


def _media(s, p, perms, data, fields):
    if not _studio(s, p, perms):
        booking.fail('FORBIDDEN', '当前身份不能制作推广素材', 403)
    title, text = _field(fields, 'headline', 20), _field(fields, 'caption', 300)
    caption = title + '\n' + text + '\n' + _promo_facts(data)
    checked = marketing_content.precheck(title, caption, 'moment')
    if not checked['ok']:
        booking.fail('CONTENT_PRECHECK', marketing_content.error_text(checked['errors']), 422)
    if not _copy(title, '', 20) or not _copy(text, '', 300):
        booking.fail('CONTENT_PRECHECK', '文案请勿添加数字、促销或疗效承诺。价格和可约时段会按门店记录附上。', 422)
    slot = (date.fromisoformat(data['day']), data['offer']['name'], data['start'], data['end'])
    if data not in _offers(s, p, *slot):
        booking.fail('STALE_PROMO', '价格、时长或可约时段已变化，请重新查档')
    output = promo_studio.generate(p, data['offer']['id'], 'relax', heading=title)
    if output['offer'] != data['offer'] or data not in _offers(s, p, *slot):
        booking.fail('STALE_PROMO', '项目或空档已变化，请重新制作')
    warning = output.get('warning')
    message = warning or '已生成文案、海报和 15 秒静音短片。'
    return {'message': message + '仅供本地核对，未发布或占位。', 'target': '营销中心',
            'media': {'poster': output['poster'], 'video': output['video'], 'caption': caption}}


def confirm(s, actor, kind, payload, fields: dict, key: str) -> dict:
    booking.lock_store(s, actor)
    p, perms = _access(s, actor)
    if kind == 'manager.assign':
        return _assign(s, p, perms, payload, fields, key)
    if kind == 'manager.promo':
        return _media(s, p, perms, payload, fields)
    if kind == 'manager.followup':
        if not (RECALL | {'customer.manage'}) <= perms:
            booking.fail('FORBIDDEN', '当前身份不能保存回访', 403)
        due = booking.now().astimezone(ZONE).date().isoformat()
        if not any({**item, 'dueDate': due} == payload for item in _candidates(s, p)):
            booking.fail('STALE_FOLLOWUP', '联系许可、到店记录或现有待办已变化，请重新筛选')
        draft = retention.create_followup(s, p, {
            'customer': payload['customer'], 'kind': 'recall', 'summary': _field(fields, 'followup', 500),
            'dueDate': due, 'requestKey': key})
        return {'message': f"已保存{payload['name']}的回访草稿 {draft['id']}，未发送。", 'target': '客户经营'}
    booking.fail('INVALID_ACTION', '不支持此经营操作', 422)

