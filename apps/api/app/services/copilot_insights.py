"""Read-only manager reports. Queries receive store IDs from the server's current grants."""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, and_, func, select

from app.db.models import Appointment, LedgerOrder, LedgerPayment, LedgerRefund, Service
from app.db.operations import OperationRecord
from app.services import analytics, booking, business_brief, journey, role_mapping

DAY = timedelta(days=1)
TREND, CHANNEL, POPULAR = 'manager.trend', 'manager.channel', 'manager.popular'
TOP = 5
MULTI = r'多店|两店|各店|所有店|分店|跨店|连锁|[两二三四五\d]家店'
MONEY = business_brief._money


@dataclass(frozen=True)
class _Window:
    period: str
    first: date | None
    last: date
    prior: date | None = None

    @property
    def label(self):
        if self.first is None:
            return f'截至 {self.last} 累计'
        if self.first == self.last:
            return str(self.last)
        return f'{self.first} 至 {self.last}'

    @property
    def days(self):
        return (self.last - self.first).days + 1 if self.first else None


def _window(today, intent, text, slots, previous):
    same = previous.get('intent') == intent
    fallback = previous if same and not (slots.get('period') or slots.get('days') is not None) else {}
    period = slots.get('period') or fallback.get('period')
    days = slots.get('days') if slots.get('days') is not None else fallback.get('days')
    text = re.sub(r'\s+', '', text)
    if re.search('本周|这周|本星期|这个星期', text):
        period = 'week'
    elif re.search('本月|这个月', text):
        period = 'month'
    elif re.search('昨天|昨日|今天|今日', text):
        period, days = ('yesterday' if re.search('昨天|昨日', text) else 'rolling'), 1
    elif match := re.search(r'(\d+|[零一二两三四五六七八九十百]+)[天日]', text):
        value = match[1]
        period = 'rolling'
        if value.isdecimal():
            if len(value) > 3:
                return None
            days = int(value)
        else:
            value=value.replace('两','二')
            if not re.fullmatch(r'(?:[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])',value):
                return None
            from app.services.copilot_visits import _number
            days=_number(value)
    elif re.search(r'近一?周|过去一周|近一个?月|过去一个?月', text):
        period, days = 'rolling', 30 if '月' in text else 7
    elif intent == CHANNEL and re.search('累计|全部时间|历来', text):
        period, days = None, None

    if period == 'week':
        first = today - today.weekday() * DAY
        return _Window(period, first, today, first - 7 * DAY)
    if period == 'month':
        first = today.replace(day=1)
        return _Window(period, first, today, (first - DAY).replace(day=1))
    if period == 'yesterday':
        return _Window(period, today - DAY, today - DAY, today - 2 * DAY)
    if days is None and intent == CHANNEL and period != 'rolling':
        return _Window('all', None, today)
    if days is None:
        days = analytics.DEFAULT_DAYS if intent != TREND else 7
    if type(days) is not int or not 1 <= days <= analytics.MAX_DAYS:
        return None
    first = today - (days - 1) * DAY
    return _Window('rolling', first, today, first - days * DAY)


@dataclass
class _Facts:
    paid: int = 0
    refunded: int = 0
    arrived: int = 0
    dates: set[date] = field(default_factory=set)

    @property
    def net(self):
        return self.paid - self.refunded

    def describe(self):
        return (f'实收 {MONEY(self.paid)}，退款 {MONEY(self.refunded)}，'
                f'净收 {MONEY(self.net)}，到店 {self.arrived} 单')


def _trend_rows(s, stores, window, now):
    # Group once per source, independent of the number of stores and days.
    start, end = analytics._bounds(window.prior, window.last)
    rows = {store.id: (_Facts(), _Facts()) for store in stores}
    totals = (_Facts(), _Facts())
    for model, field_name in ((LedgerPayment, 'paid'), (LedgerRefund, 'refunded'), (Appointment, 'arrived')):
        visits = model is Appointment
        stamp = model.start if visits else model.created_at
        day = func.timezone('Asia/Shanghai', stamp).cast(Date)
        quantity = func.count() if visits else func.sum(model.amount_fen)
        stmt = select(model.store, day, quantity).where(
            model.store.in_(list(rows)), stamp >= start, stamp < end,
            model.status.in_(journey.ARRIVED) if visits else stamp <= now,
        ).group_by(model.store, day)
        for sid, local, amount in s.execute(stmt):
            index = 0 if local >= window.first else 1
            for facts in (rows[sid][index], totals[index]):
                setattr(facts, field_name, getattr(facts, field_name) + int(amount))
                facts.dates.add(local)
    return rows, totals


def _delta(value, money=False):
    if not value:
        return '持平'
    amount = MONEY(abs(value)) if money else f'{abs(value)} 单'
    return ('少 ' if value < 0 else '多 ') + amount


def _priority(rows):
    comparable = [(name, cur, prev) for name, cur, prev in rows if cur.dates and prev.dates]
    if not comparable:
        return '暂无两期都有记录的门店，先核对入账与到店记录。'
    for title, diff, money, target in (
        ('净收', lambda c, p: c.net - p.net, True, '收退款凭证'),
        ('到店', lambda c, p: c.arrived - p.arrived, False, '到店登记'),
        ('退款', lambda c, p: c.refunded - p.refunded, True, '退款凭证'),
    ):
        change, name = min(((diff(cur, prev), name) for name, cur, prev in comparable),
                           key=lambda item: -item[0] if title == '退款' else item[0])
        if (change > 0 if title == '退款' else change < 0):
            return f'先核对{name}的{target}，目前{title}{_delta(change, money)}。'
    return '有两期记录的门店暂未出现净收或到店减少、退款增加。'


def _trend(s, stores, window, now, output):
    rows, (current, previous) = _trend_rows(s, stores, window, now)
    scope = f'{len(rows)} 家授权门店' if len(rows) > 1 else '本店'
    answer = f'{window.label}，{scope}{current.describe()}。'
    if not current.dates:
        answer = f'{window.label}，{scope}没有收退款或到店记录。'
    prior = f'{window.prior} 至 {window.first - DAY}'
    answer += f'上一完整周期（{prior}）'
    answer += previous.describe() + '。' if previous.dates else '没有收退款或到店记录。'
    if current.dates and previous.dates:
        answer += f'净收{_delta(current.net - previous.net, True)}，到店{_delta(current.arrived - previous.arrived)}。'
    if window.last == now.date():
        answer += f'本期统计到今天 {now:%H:%M}，尚未结束，不能据此判断整期涨跌。'
    named = [(store.data.get('name') or '授权门店', *rows[store.id]) for store in stores]
    answer += _priority(named)
    evidence = output['evidence']
    evidence.append('按上海入账日统计收退款，按预约开始日统计到店（含服务中和已完成）。无记录日按零计，不代表停业。')
    for name, cur, prev in named:
        evidence.append(f'{name} · 本期{cur.describe()}（有记录 {len(cur.dates)}/{window.days} 天）。'
                        f'上期{prev.describe()}（有记录 {len(prev.dates)}/{(window.first-window.prior).days} 天）。')
    output['answer'] = answer
    output['tools'].extend(['交易账本', '预约日历', '上期对比'])
    output['suggestions'] = ['本店最近30天哪些项目最受欢迎', '本店哪条推广带来最多到店']


def _valid_visits(store, window):
    _, end = analytics._bounds(window.last, window.last)
    terms = [Appointment.store == store, Appointment.start < end, Appointment.status != 'cancelled']
    if window.first:
        terms.append(Appointment.start >= analytics._bounds(window.first, window.last)[0])
    return terms


def _popular(s, store, window, output):
    service = Appointment.data['service'].as_string()
    name = func.coalesce(func.max(Service.data['name'].as_string()),
                         func.max(Appointment.data['serviceName'].as_string()))
    valid = func.count()
    completed = func.count().filter(Appointment.status == 'completed')
    stmt = select(name, valid, completed).select_from(Appointment).outerjoin(
        Service, and_(Service.store == Appointment.store, Service.id == service)
    ).where(*_valid_visits(store, window)).group_by(service).order_by(
        valid.desc(), completed.desc(), service).limit(TOP)
    rows = list(s.execute(stmt))
    answer = f'{window.label}，本店'
    if rows:
        first, count, done = rows[0]
        lead = '并列最多' if len(rows) > 1 and rows[1][1] == count else '最多'
        answer += f'{first or "未命名项目"}有效预约{lead}，共 {count} 单，其中已完成 {done} 单。项目统计按有效预约量排序。'
        output['evidence'].extend(f'{title or "未命名项目"} · 有效预约 {booked} 单，已完成 {finished} 单。'
                                  for title, booked, finished in rows[:TOP])
    else:
        answer += '没有有效预约，无法判断哪些项目更受欢迎。'
    output['answer'] = answer
    output['evidence'].append(f'按上海预约开始日统计，排除取消，包含当日稍后预约。按有效预约量、完成量排序，最多列 {TOP} 项。')
    output['tools'].append('预约日历')
    output['suggestions'] = ['本店近7天哪些项目最受欢迎', '本店近30天哪些项目最受欢迎']


def _channel_rows(s, store, window, now):
    # Collapse each side before joining so split payments and multiple refunds cannot multiply.
    def by_order(model):
        return select(model.order_id, func.sum(model.amount_fen).label('fen')).where(
            model.store == store, model.created_at <= now
        ).group_by(model.order_id).subquery()

    payments, refunds = by_order(LedgerPayment), by_order(LedgerRefund)
    campaign = OperationRecord
    arrived = Appointment.status.in_(journey.ARRIVED)
    visits = func.count(Appointment.id.distinct())
    arrivals = func.count(Appointment.id.distinct()).filter(arrived)
    missing = func.count(Appointment.id.distinct()).filter(arrived, LedgerOrder.id.is_(None))
    stmt = select(
        campaign.id, campaign.data['name'].as_string(), campaign.data['channel'].as_string(),
        campaign.data['costFen'].as_integer(), campaign.data['versionLabel'].as_string(),
        visits, arrivals, missing, func.coalesce(func.sum(payments.c.fen), 0),
        func.coalesce(func.sum(refunds.c.fen), 0),
    ).select_from(Appointment).outerjoin(campaign, and_(
        campaign.id == Appointment.data['campaignId'].as_string(), campaign.store == Appointment.store,
        campaign.kind == 'growth.campaign',
    )).outerjoin(LedgerOrder, and_(
        arrived, LedgerOrder.store == Appointment.store, LedgerOrder.customer == Appointment.customer,
        LedgerOrder.data['appointmentId'].as_string() == Appointment.id,
    )).outerjoin(payments, payments.c.order_id == LedgerOrder.id).outerjoin(
        refunds, refunds.c.order_id == LedgerOrder.id
    ).where(*_valid_visits(store, window)).group_by(campaign.id).order_by(
        arrivals.desc(), visits.desc(), campaign.id)
    return s.execute(stmt)


def _channel(s, store, window, now, output):
    known = []
    unknown = unknown_arrived = 0
    for cid, name, code, cost, version, valid, arrived, missing, paid, refunded in _channel_rows(s, store, window, now):
        if not cid:
            unknown, unknown_arrived = valid, arrived
            continue
        label = f'{journey.CHANNELS.get(code, "未标明渠道")}「{name}」' + (f'（{version}）' if version else '')
        net = int(paid) - int(refunded)
        info = (f'{label} · 有效预约 {valid} 单，到店 {arrived} 单，未关联订单 {missing} 单。'
                f'实收 {MONEY(paid)}，退款 {MONEY(refunded)}，净收 {MONEY(net)}。')
        if cost and cost > 0:
            info += f'活动总投入 {MONEY(cost)}。'
            if window.first is None and arrived and not missing:
                info += f'净收为投入的 {Decimal(net) / cost:.2f} 倍。'
        else:
            info += '未登记正数投入，无法计算投入产出比。'
        known.append((label, arrived, info))
    answer = f'{window.label}，本店'
    if known and known[0][1]:
        label, arrived, _ = known[0]
        tied = '并列' if len(known) > 1 and known[1][1] == arrived else ''
        answer += f'已知来源中，{label}关联到店{tied}最多，共 {arrived} 单。'
    else:
        answer += '尚无能关联到推广活动的到店记录，无法判断哪条推广更有效。'
    answer += (f'未知来源的有效预约 {unknown} 单，其中到店 {unknown_arrived} 单。'
               '净收只扣除了退款，缺少服务成本，无法据此计算利润或利润口径的 ROI。')
    output['answer'] = answer
    output['evidence'].extend(row[2] for row in known[:TOP])
    output['evidence'].append(f'按上海预约开始日统计，排除取消。仅统计到店关联订单截至目前的收退款。'
                              f'按到店量列出至多 {TOP} 条有预约的活动。未知来源不分摊。')
    if window.first:
        output['evidence'].append('活动投入为全期费用，不能直接与区间净收计算回报率。')
    output['tools'].extend(['推广来源', '预约日历', '交易账本'])
    output['suggestions'] = ['本店累计哪条推广带来最多到店', '本店近30天哪些项目最受欢迎']


def plan(s, actor, text: str, slots: dict, previous: dict) -> dict:
    """Resolve one read-only report, checking current permissions even on follow-ups."""
    person = booking.current_actor(s, actor)
    if person.role != 'manager':
        booking.fail('FORBIDDEN', '只有经营人员可以使用此工具', 403)
    intent = slots.get('intent')
    if intent not in (TREND, POPULAR, CHANNEL):
        if re.search('推广|渠道|来源|活动|ROI', text, re.I):
            intent = CHANNEL
        elif re.search('项目|热门|受欢迎', text):
            intent = POPULAR
        else:
            intent = previous.get('intent') if previous.get('intent') in (CHANNEL, POPULAR) else TREND
    output: dict = {'answer': '', 'tools': [], 'evidence': [], 'actions': [], 'suggestions': [],
              'memory': {'intent': intent}}
    required = {'analytics.view', 'appointment.view'}
    if intent != POPULAR:
        required.add('ledger.view')
    if not required.issubset(role_mapping.permissions_for(person, s)):
        output['answer'] = '当前岗位没有查看这份经营分析所需的权限。'
        return output

    now = booking.now().astimezone(analytics.ZONE)
    window = _window(now.date(), intent, text, slots, previous)
    if not window:
        output['answer'] = f'请指定 1 至 {analytics.MAX_DAYS} 天的查询范围，也可以查本周或本月。'
        return output
    multi = re.search(MULTI, text)
    home = intent != TREND or not multi and (
        '本店' in text or previous.get('intent') == TREND and previous.get('scope') == 'home')
    scope = 'home' if home else 'all'
    stores, _, complete = business_brief._scope(s, person, scope)
    output['tools'].append('门店授权')
    output['memory'].update(period=window.period, days=window.days, scope=scope)
    if intent == TREND:
        if not complete or (multi and len(stores) == 1):
            output['evidence'].append('未取得完整的多店授权，仅显示本店，不做跨店合计或排名。')
            stores = stores[:1]
        _trend(s, stores, window, now, output)
    elif intent == POPULAR:
        _popular(s, person.store, window, output)
    else:
        _channel(s, person.store, window, now, output)
    return output
