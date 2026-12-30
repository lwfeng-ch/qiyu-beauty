"""Read-only store analytics, trends and CSV export (P6). Never writes business tables."""
import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy import select, func
from app.db.models import (Appointment, Event, LedgerOrder, LedgerPayment, LedgerRefund,
                           MarketingContent, Person, PublishRecord, WorkflowRun)
from app.services import booking, customer_profile, role_mapping

ZONE = timezone(timedelta(hours=8))
MAX_DAYS = 90
DEFAULT_DAYS = 30

METRIC_LABELS = {
    'ordersCount': '订单数', 'paidFen': '实收（分）', 'refundedFen': '实退（分）', 'netFen': '净额（分）',
    'appointmentsTotal': '预约总数', 'appointmentsScheduled': '待服务预约', 'appointmentsArrived': '已到店',
    'appointmentsInService': '服务中', 'appointmentsCompleted': '已完成预约', 'appointmentsCancelled': '已取消',
    'customersTotal': '顾客总数', 'customersOk': '正常顾客', 'customersWatch': '关注顾客',
    'customersRisk': '风险顾客', 'customersChurn': '流失顾客', 'customersNone': '无到店顾客',
    'contentsTotal': '内容总数', 'contentsDraft': '草稿内容', 'contentsApproved': '已通过内容',
    'contentsArchived': '已归档内容', 'publishRecordsTotal': '发布记录数', 'workflowRunsTotal': '工作流运行数',
}
METRIC_KEYS = tuple(METRIC_LABELS)


def _parse_day(text):
    try:
        return date.fromisoformat(str(text))
    except (TypeError, ValueError):
        booking.fail('INVALID_RANGE', '日期格式应为 YYYY-MM-DD', 422)


def resolve_range(start_text=None, end_text=None):
    today = booking.now().astimezone(ZONE).date()
    to_day = _parse_day(end_text) if end_text else today
    from_day = _parse_day(start_text) if start_text else to_day - timedelta(days=DEFAULT_DAYS - 1)
    if from_day > to_day:
        booking.fail('INVALID_RANGE', '开始日期不能晚于结束日期', 422)
    days = (to_day - from_day).days + 1
    if days > MAX_DAYS:
        booking.fail('TOO_LONG', f'查询区间不能超过 {MAX_DAYS} 天', 422)
    return from_day, to_day


def _bounds(from_day, to_day):
    start = datetime.combine(from_day, time.min, tzinfo=ZONE).astimezone(timezone.utc)
    end = datetime.combine(to_day + timedelta(days=1), time.min, tzinfo=ZONE).astimezone(timezone.utc)
    return start, end


def _ledger_metrics(s, store, start, end):
    in_range = lambda column: (column >= start, column < end)
    orders = s.scalar(select(func.count()).select_from(LedgerOrder).where(
        LedgerOrder.store == store, *in_range(LedgerOrder.created_at))) or 0
    paid = s.scalar(select(func.coalesce(func.sum(LedgerPayment.amount_fen), 0)).where(
        LedgerPayment.store == store, *in_range(LedgerPayment.created_at))) or 0
    refunded = s.scalar(select(func.coalesce(func.sum(LedgerRefund.amount_fen), 0)).where(
        LedgerRefund.store == store, *in_range(LedgerRefund.created_at))) or 0
    paid = int(paid)
    refunded = int(refunded)
    return {'ordersCount': int(orders), 'paidFen': paid, 'refundedFen': refunded, 'netFen': paid - refunded}


def _appointment_counts(s, store, start, end):
    counts = {'scheduled': 0, 'arrived': 0, 'in_service': 0, 'completed': 0, 'cancelled': 0}
    rows = s.execute(select(Appointment.status, func.count()).where(
        Appointment.store == store, Appointment.start >= start, Appointment.start < end).group_by(Appointment.status)).all()
    for status, count in rows:
        if status in counts:
            counts[status] = int(count)
    return {'total': sum(counts.values()), **counts}


def _customer_counts(s, store, today):
    rows = list(s.scalars(select(Person).where(
        Person.store == store, Person.role == 'customer', Person.active.is_(True))))
    risk = {'ok': 0, 'watch': 0, 'risk': 0, 'churn': 0, 'none': 0}
    for person in rows:
        last = customer_profile.last_visit(s, person)
        level, _ = customer_profile.risk_of(last, today)
        risk[level] = risk.get(level, 0) + 1
    return {'total': len(rows), 'riskCounts': risk}


def _marketing_counts(s, store):
    contents = {'draft': 0, 'approved': 0, 'archived': 0}
    rows = s.execute(select(MarketingContent.status, func.count()).where(
        MarketingContent.store == store).group_by(MarketingContent.status)).all()
    for status, count in rows:
        if status in contents:
            contents[status] = int(count)
    total = s.scalar(select(func.count()).select_from(PublishRecord).where(
        PublishRecord.store == store)) or 0
    voided = s.scalar(select(func.count()).select_from(PublishRecord).where(
        PublishRecord.store == store, PublishRecord.status == 'voided')) or 0
    return {'contentsTotal': sum(contents.values()), 'contentStatusCounts': contents,
            'publishRecordsTotal': int(total), 'publishRecordsVoided': int(voided)}


def _workflow_run_count(s, store, start, end):
    return int(s.scalar(select(func.count()).select_from(WorkflowRun).where(
        WorkflowRun.store == store, WorkflowRun.created_at >= start,
        WorkflowRun.created_at < end)) or 0)


def overview(s, actor, start_text=None, end_text=None):
    role_mapping.require_permission(s, actor, 'analytics.view')
    from_day, to_day = resolve_range(start_text, end_text)
    start, end = _bounds(from_day, to_day)
    today = booking.now().astimezone(ZONE).date()
    ledger = _ledger_metrics(s, actor.store, start, end)
    appointments = _appointment_counts(s, actor.store, start, end)
    customers = _customer_counts(s, actor.store, today)
    marketing = _marketing_counts(s, actor.store)
    runs_total = _workflow_run_count(s, actor.store, start, end)
    risk = customers['riskCounts']
    contents = marketing['contentStatusCounts']
    metrics = {
        **ledger,
        'appointmentsTotal': appointments['total'],
        'appointmentsScheduled': appointments['scheduled'],
        'appointmentsArrived': appointments['arrived'],
        'appointmentsInService': appointments['in_service'],
        'appointmentsCompleted': appointments['completed'],
        'appointmentsCancelled': appointments['cancelled'],
        'customersTotal': customers['total'],
        'customersOk': risk.get('ok', 0), 'customersWatch': risk.get('watch', 0),
        'customersRisk': risk.get('risk', 0), 'customersChurn': risk.get('churn', 0),
        'customersNone': risk.get('none', 0),
        'contentsTotal': marketing['contentsTotal'],
        'contentsDraft': contents.get('draft', 0), 'contentsApproved': contents.get('approved', 0),
        'contentsArchived': contents.get('archived', 0),
        'publishRecordsTotal': marketing['publishRecordsTotal'],
        'workflowRunsTotal': runs_total,
    }
    return {'store': actor.store, 'from': from_day.isoformat(), 'to': to_day.isoformat(),
            'metrics': metrics,
            'details': {'ledger': ledger, 'appointments': appointments, 'customers': customers,
                        'marketing': marketing, 'workflow': {'runsTotal': runs_total}}}


def trends(s, actor, start_text=None, end_text=None):
    role_mapping.require_permission(s, actor, 'analytics.view')
    from_day, to_day = resolve_range(start_text, end_text)
    start, end = _bounds(from_day, to_day)
    buckets = {}
    day = from_day
    while day <= to_day:
        buckets[day] = {'date': day.isoformat(), 'ordersCount': 0, 'paidFen': 0,
                        'refundedFen': 0, 'netFen': 0, 'appointmentsTotal': 0,
                        'appointmentsCompleted': 0}
        day += timedelta(days=1)
    for created_at in s.scalars(select(LedgerOrder.created_at).where(
            LedgerOrder.store == actor.store, LedgerOrder.created_at >= start,
            LedgerOrder.created_at < end)):
        local = created_at.astimezone(ZONE).date()
        if local in buckets:
            buckets[local]['ordersCount'] += 1
    for amount, created_at in s.execute(select(LedgerPayment.amount_fen, LedgerPayment.created_at).where(
            LedgerPayment.store == actor.store, LedgerPayment.created_at >= start,
            LedgerPayment.created_at < end)):
        local = created_at.astimezone(ZONE).date()
        if local in buckets:
            buckets[local]['paidFen'] += int(amount)
    for amount, created_at in s.execute(select(LedgerRefund.amount_fen, LedgerRefund.created_at).where(
            LedgerRefund.store == actor.store, LedgerRefund.created_at >= start,
            LedgerRefund.created_at < end)):
        local = created_at.astimezone(ZONE).date()
        if local in buckets:
            buckets[local]['refundedFen'] += int(amount)
    for status, appt_start in s.execute(select(Appointment.status, Appointment.start).where(
            Appointment.store == actor.store, Appointment.start >= start, Appointment.start < end)):
        local = appt_start.astimezone(ZONE).date()
        if local in buckets:
            buckets[local]['appointmentsTotal'] += 1
            if status == 'completed':
                buckets[local]['appointmentsCompleted'] += 1
    daily = []
    totals = {'ordersCount': 0, 'paidFen': 0, 'refundedFen': 0, 'netFen': 0,
              'appointmentsTotal': 0, 'appointmentsCompleted': 0}
    for day in sorted(buckets):
        bucket = buckets[day]
        bucket['netFen'] = bucket['paidFen'] - bucket['refundedFen']
        daily.append(bucket)
        for key in totals:
            totals[key] += bucket[key]
    return {'store': actor.store, 'from': from_day.isoformat(), 'to': to_day.isoformat(),
            'days': len(daily), 'daily': daily, 'totals': totals}


def export_csv(s, actor, start_text=None, end_text=None):
    data = overview(s, actor, start_text, end_text)
    trend = trends(s, actor, start_text, end_text)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(['metric', 'value'])
    for key in METRIC_KEYS:
        writer.writerow([key, data['metrics'][key]])
    writer.writerow([])
    writer.writerow(['date', 'ordersCount', 'paidFen', 'refundedFen', 'netFen',
                     'appointmentsTotal', 'appointmentsCompleted'])
    for item in trend['daily']:
        writer.writerow([item['date'], item['ordersCount'], item['paidFen'], item['refundedFen'],
                         item['netFen'], item['appointmentsTotal'], item['appointmentsCompleted']])
    text = '\ufeff' + out.getvalue()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='analytics.exported', store=actor.store,
                data={'from': data['from'], 'to': data['to'], 'bytes': len(text.encode('utf-8'))}))
    s.flush()
    return text
