"""Produce aggregate-only management memos without delegating access or math."""
import re
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db.models import Appointment, AppointmentWaitlist, LedgerPayment, LedgerRefund, Store
from app.services import analytics, booking, role_mapping

METRICS = ('paidFen', 'refundedFen', 'netFen', 'previousFen', 'deltaFen',
           'scheduled', 'arrivals', 'cancelled', 'waiting')
DAY = timedelta(days=1)


def _scope(session, actor, requested):
    person = booking.current_actor(session, actor)
    role_mapping.require_permission(session, person, 'analytics.view')
    home = session.get(Store, person.store)
    if not home or person.role != 'manager':
        booking.fail('FORBIDDEN', '当前身份无法查看经营简报', 403)

    # This private, operator-provisioned field is outside the master-data whitelist.
    extra = (person.data or {}).get('briefReadStores', [])
    if (role_mapping.role_code(person) != 'store_manager'
            or not role_mapping.has_permission(person, 'analytics.manage', session)
            or not isinstance(extra, list)):
        extra = []
    grant = {sid for sid in extra if isinstance(sid, str) and sid} - {home.id}
    include = requested == 'all' and bool(grant)
    rows = [home]
    if include:
        rows.extend(session.scalars(select(Store).where(
            Store.tenant == home.tenant, Store.id.in_(grant)).order_by(Store.id)))
    complete = not include or len(rows) == len(grant) + 1
    return rows, bool(grant), complete


def _intent(question, kind, today):
    if re.search(r'本周|上周|本月|上月|今年|上年|去年|最近|近[一二三四五六七八九十\d]|[年月号]|前天|后天', question):
        booking.fail('INVALID_RANGE', '请按昨天、今天或明天提问。多日走势请看经营分析。', 422)
    if question and not re.search(
        r'收|退|经营|简报|早会|晨报|交接|日报|预约|候补|到店|取消|营收|营业额|下滑|下降|业绩|日程', question
    ):
        booking.fail('UNSUPPORTED_QUESTION', '可问收退款、到店、预约、候补，或直接生成早会简报和交接单。', 422)
    if '交接' in question:
        kind = 'handover'
    elif re.search('早会|晨报', question):
        kind = 'morning'
    if re.search('明天|明日', question):
        if re.search('净收|实收|营收|营业额|实退|退款|业绩', question):
            booking.fail('FUTURE_LEDGER', '明天只能查询预约和候补，账本尚未入账。', 422)
        return 'handover', today + DAY
    if re.search('昨天|昨日', question):
        return kind, today - DAY
    if re.search('今天|今日', question) or kind == 'handover':
        return kind, today
    return kind, today - DAY


def _metrics(session, stores, day, now):
    start, end = analytics._bounds(day, day)
    rows = {
        store.id: {'id': store.id, 'name': (store.data or {}).get('name') or store.id,
                   **dict.fromkeys(METRICS, 0)}
        for store in stores
    }
    ids = list(rows)
    for model, key, sign in ((LedgerPayment, 'paidFen', 1), (LedgerRefund, 'refundedFen', -1)):
        current = model.created_at >= start
        query = select(model.store, current, func.sum(model.amount_fen)).where(
            model.store.in_(ids), model.created_at >= start - DAY,
            model.created_at < end, model.created_at <= now,
        ).group_by(model.store, current)
        for sid, is_current, value in session.execute(query):
            if is_current:
                rows[sid][key] = int(value)
            else:
                rows[sid]['previousFen'] += int(value) * sign

    appointments = select(Appointment.store, Appointment.status, func.count()).where(
        Appointment.store.in_(ids), Appointment.start >= start, Appointment.start < end,
    ).group_by(Appointment.store, Appointment.status)
    for sid, status, count in session.execute(appointments):
        if status in ('arrived', 'in_service', 'completed'):
            rows[sid]['arrivals'] += count
        elif status in ('scheduled', 'cancelled'):
            rows[sid][status] = count

    queues = select(AppointmentWaitlist.store, func.count()).where(
        AppointmentWaitlist.store.in_(ids), AppointmentWaitlist.status == 'waiting',
        AppointmentWaitlist.want_date == day.isoformat(),
    ).group_by(AppointmentWaitlist.store)
    for sid, count in session.execute(queues):
        rows[sid]['waiting'] = count
    for row in rows.values():
        row['netFen'] = row['paidFen'] - row['refundedFen']
        row['deltaFen'] = row['netFen'] - row['previousFen']
    return list(rows.values())


def _money(fen):
    return f'{Decimal(fen) / 100:,.2f} 元'


def _change(metrics):
    delta, base = metrics['deltaFen'], metrics['previousFen']
    if not delta:
        return '与前一日持平'
    rate = f'（{Decimal(abs(delta)) * 100 / base:.1f}%）' if base > 0 else ''
    return f'较前一日{"减少" if delta < 0 else "增加"} {_money(abs(delta))}{rate}'


def _schedule(row):
    return (f'待服务 {row["scheduled"]} 单，已到店 {row["arrivals"]} 单，'
            f'已取消 {row["cancelled"]} 单，仍在候补 {row["waiting"]} 条')


def _answer(question, kind, rows, totals, future):
    if totals is None:
        return '授权范围内有门店数据未能读取，暂不合计或排名。请核查门店配置。'
    if future or re.search('预约|到店|候补|取消|日程', question) or (
        kind == 'handover' and not re.search('收|退|营业额|业绩', question)
    ):
        return f'{_schedule(totals)}。候补需先复查可用时段。'
    if len(rows) > 1 and re.search('最高|最多|第一', question) and not re.search('降|跌|下滑|减少|掉', question):
        for pattern, key, label in (('退', 'refundedFen', '实退'), ('实收|收款|收了', 'paidFen', '实收')):
            if re.search(pattern, question):
                top = max(row[key] for row in rows)
                names = '、'.join(row['name'] for row in rows if row[key] == top)
                return f'{label}最高为{names}，每店 {_money(top)}。授权范围合计 {_money(totals[key])}。'
    if re.search('实退|退款|退了', question):
        return f'实退 {_money(totals["refundedFen"])}，扣除退款后净收 {_money(totals["netFen"])}。'
    if re.search('实收|收款|收了', question):
        return f'实收 {_money(totals["paidFen"])}，实退 {_money(totals["refundedFen"])}。'
    summary = f'净收 {_money(totals["netFen"])}，{_change(totals)}。'
    if len(rows) > 1:
        if re.search('最高|最多|第一', question) and not re.search('降|跌|下滑|减少|掉', question):
            top = max(row['netFen'] for row in rows)
            names = '、'.join(row['name'] for row in rows if row['netFen'] == top)
            return summary + f'净收最高为{names}，共 {_money(top)} / 店。'
        lowest = min(row['deltaFen'] for row in rows)
        if lowest < 0:
            names = '、'.join(row['name'] for row in rows if row['deltaFen'] == lowest)
            summary += f'{names}净收减少最多，少收 {_money(-lowest)}。'
        elif re.search('降|跌|下滑|减少|掉', question):
            summary += '各店净收均未下降。'
    return summary


def _document(brief, future):
    morning = brief['kind'] == 'morning'
    title = '早会简报' if morning else '交接单'
    lines = [f'栖屿美业  /  {title}（草稿）', f'业务日期  {brief["date"]}   上海时间',
             f'生成于  {brief["asOf"]}', '', brief['answer'], '']
    if not future:
        lines.append(f'净收与 {brief["comparedTo"]} 全日比较。')
    for row in brief['rows']:
        lines.append(row['name'])
        if not future:
            lines.extend([f'实收 {_money(row["paidFen"])}，实退 {_money(row["refundedFen"])}',
                          f'净收 {_money(row["netFen"])}，{_change(row)}'])
        lines.extend([_schedule(row), ''])
    lines.append('待核对事项')
    for row in brief['rows']:
        actions = []
        if not future and (row['refundedFen'] or row['deltaFen'] < 0):
            actions.append('请店长核对收退款凭证')
        if row['scheduled']:
            actions.append('请当班同事核对待服务预约')
        if row['waiting']:
            actions.append('请前台复查候补条件，不自动占位')
        if actions:
            lines.append(f'{row["name"]}　{"。".join(actions)}。')
    lines.extend(['交接人 __________  截止时间 __________  复核人 __________', '',
                  '资料来自门店交易账本、预约日历和候补排班。金额按入账日统计，预约按开始日统计。',
                  '已到店包含服务中与已完成。本文仅供核对，未自动派单或联系顾客。'])
    return '\n'.join(lines)


def build_brief(session, actor, question, scope, kind):
    now = booking.now().astimezone(analytics.ZONE)
    if '本店' in question:
        scope = 'home'
    stores, can_compare, complete = _scope(session, actor, scope)
    kind, day = _intent(question, kind, now.date())
    rows = _metrics(session, stores, day, now)
    totals = {k: sum(r[k] for r in rows) for k in METRICS} if complete else None
    future = day > now.date()
    result = {
        'date': day.isoformat(), 'comparedTo': (day - DAY).isoformat(),
        'asOf': now.isoformat(timespec='seconds'), 'scope': scope if can_compare else 'home',
        'kind': kind, 'canCompareStores': can_compare, 'complete': complete,
        'future': future, 'rows': rows, 'totals': totals,
        'answer': _answer(question, kind, rows, totals, future),
    }
    result['document'] = _document(result, future)
    return result

