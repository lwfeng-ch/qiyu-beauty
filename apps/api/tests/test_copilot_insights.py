"""Check assistant reports with grouped rows only. No live connection or service needed."""
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import dialect

from app.services import copilot_insights as insights

NOW = datetime.fromisoformat('2027-02-28T16:35:00+00:00')  # Shanghai, Monday 1 March.
TODAY = date(2027, 3, 1)
HOME = SimpleNamespace(id='home', data={'name': '湖滨店'})
BRANCH = SimpleNamespace(id='other', data={'name': '城西店'})


class Reports:
    """Only exposes SELECT and compiles it for the application's actual SQL dialect."""

    def __init__(self):
        self.queries = []
        self.responses = []
        self.actor = SimpleNamespace(role='manager', store=HOME.id)
        self.permissions = {'analytics.view', 'appointment.view', 'ledger.view'}
        self.complete = True
        self.stores = [HOME, BRANCH]

    def execute(self, statement):
        assert statement.is_select
        self.queries.append(str(statement.compile(dialect=dialect(), compile_kwargs={'literal_binds': True})))
        return self.responses.pop(0)

    def resolve_scope(self, session, actor, requested):
        assert session is self and actor is self.actor
        return (self.stores, True, self.complete) if requested == 'all' else ([HOME], False, True)

    def ask(self, text, previous=None, **slots):
        result = insights.plan(self, self.actor, text, slots, previous or {})
        assert not result['actions']
        return result


@pytest.fixture
def salon(monkeypatch):
    reports = Reports()
    monkeypatch.setattr(insights.booking, 'now', lambda: NOW)
    monkeypatch.setattr(insights.booking, 'current_actor', lambda s, actor: reports.actor)
    monkeypatch.setattr(insights.role_mapping, 'permissions_for', lambda p, s: reports.permissions)
    monkeypatch.setattr(insights.business_brief, '_scope', reports.resolve_scope)
    return reports


@pytest.mark.parametrize('text,first,prior', [
    ('本周经营', TODAY, date(2027, 2, 22)),
    ('本月', TODAY, date(2027, 2, 1)),
    ('最近七天', date(2027, 2, 23), date(2027, 2, 16)),
    ('过去 30 天', date(2027, 1, 31), date(2027, 1, 1)),
])
def test_window_compares_prior_full_calendar_or_equal_number_of_days(text, first, prior):
    window = insights._window(TODAY, insights.TREND, text, {'days': 5}, {})
    assert (window.first, window.prior, window.last) == (first, prior, TODAY)


def test_trend_groups_authorized_stores_and_flags_largest_net_drop(salon):
    before = date(2027, 2, 17)
    salon.responses = [
        [('home', TODAY, 40300), ('home', before, 40300), ('other', TODAY, 20000), ('other', before, 30000)],
        [('other', TODAY, 1000), ('other', before, 200)],
        [('home', TODAY, 2), ('other', TODAY, 1), ('other', before, 5)],
    ]
    result = salon.ask('最近7天两店经营对比', intent=insights.TREND)
    assert '2027-02-23 至 2027-03-01' in result['answer']
    assert '实收 603.00 元，退款 10.00 元，净收 593.00 元，到店 3 单' in result['answer']
    assert '净收少 108.00 元，到店少 2 单' in result['answer']
    assert '先核对城西店' in result['answer'] and '尚未结束' in result['answer']
    assert '有记录 1/7 天' in str(result['evidence'])
    assert len(salon.queries) == 3
    assert all("'Asia/Shanghai'" in query and "'other'" in query for query in salon.queries)
    assert '2027-02-15 16:00:00+00:00' in salon.queries[0]
    assert '2027-03-01 00:35:00+08:00' in salon.queries[1]
    assert "'in_service'" in salon.queries[2] and "'cancelled'" not in salon.queries[2]


def test_partial_grant_only_reads_home_and_never_ranks_missing_data(salon):
    salon.complete = False
    salon.responses = [[], [], []]
    result = salon.ask('所有店本月趋势', intent=insights.TREND, store='other')
    assert '没有收退款或到店记录' in result['answer']
    assert '仅显示本店' in str(result['evidence'])
    assert '城西店' not in str(result)
    assert all("'other'" not in query for query in salon.queries)


def test_follow_up_keeps_home_but_replaces_the_range(salon):
    salon.responses = [[], [], [], [], [], [], [], [], []]
    result = salon.ask('本店本周趋势', intent=insights.TREND)
    again = salon.ask('换成近30天', previous=result['memory'], intent=insights.TREND)
    assert again['memory'] == {'intent': insights.TREND, 'days': 30, 'period': 'rolling', 'scope': 'home'}
    assert all("'other'" not in query for query in salon.queries)
    final = salon.ask('看看各店', previous=again['memory'])
    assert final['memory']['scope'] == 'all' and final['memory']['days'] == 30


def test_channel_counts_refunds_unattributed_visits_and_no_cost(salon):
    salon.responses = [[
        ('code1', '夏日', 'wx', 4000, '甲', 6, 4, 0, 18000, 2000),
        ('code2', '体验', 'dy', 0, '乙', 4, 1, 1, 0, 0),
        (None, None, None, None, None, 8, 2, 0, 60000, 1000),
    ]]
    result = salon.ask('哪条推广带来到店？活动 ROI 怎么样？')
    assert '视频号「夏日」' in result['answer'] and '共 4 单' in result['answer']
    assert '未知来源的有效预约 8 单，其中到店 2 单' in result['answer']
    assert '利润' in result['answer'] and '无法' in result['answer']
    evidence = str(result['evidence'])
    assert '退款 20.00 元，净收 160.00 元' in evidence and '4.00 倍' in evidence
    assert '无法计算投入产出比' in evidence and '600.00' not in evidence
    assert 'code1' not in str(result)
    query, = salon.queries
    assert 'operation_records.store = appointments.store' in query
    assert 'ledger_orders.customer = appointments.customer' in query
    assert 'GROUP BY ledger_payments.order_id' in query and 'GROUP BY ledger_refunds.order_id' in query


def test_period_campaign_cannot_divide_partial_receipts_by_total_cost(salon):
    salon.responses = [[('campaign', '夏日', 'wx', 4000, '甲', 6, 4, 0, 18000, 2000)]]
    result = salon.ask('本月的推广', intent=insights.CHANNEL)
    assert '全期费用' in str(result['evidence']) and '倍' not in str(result)
    assert '2027-02-28 16:00:00+00:00' in salon.queries[0]


def test_empty_campaign_does_not_credit_unknown_bookings(salon):
    salon.responses = [[(None, None, None, None, None, 2, 2, 0, 300, 0)]]
    result = salon.ask('推广效果')
    assert '无法判断' in result['answer'] and '到店最多' not in result['answer']


def test_popular_projects_show_booking_and_completion_separately(salon):
    salon.permissions.remove('ledger.view')
    salon.responses = [[('补水', 4, 3), ('眼周', 4, 2)], []]
    result = salon.ask('近期哪些项目受欢迎', period='rolling', days=30)
    assert '补水有效预约并列最多' in result['answer'] and '已完成 3 单' in result['answer']
    assert '眼周 · 有效预约 4 单，已完成 2 单' in str(result['evidence'])
    assert '没有有效预约' in salon.ask('那本月呢', previous=result['memory'])['answer']
    assert all("!= 'cancelled'" in query and "'completed'" in query and
               "'other'" not in query and 'ledger_' not in query for query in salon.queries)


@pytest.mark.parametrize('days', [0, 91, True, 3.5, '20'])
def test_invalid_days_stop_before_query(salon, days):
    result = salon.ask('趋势', intent=insights.TREND, days=days)
    assert '90 天' in result['answer'] and not salon.queries


@pytest.mark.parametrize('intent', [insights.TREND, insights.CHANNEL])
def test_money_requires_current_grant(salon, intent):
    salon.permissions.remove('ledger.view')
    assert '权限' in salon.ask('继续', previous={'intent': intent}, intent=intent)['answer']
    assert not salon.queries


def test_non_manager_cannot_use_manager_reports(salon):
    salon.actor.role = 'customer'
    with pytest.raises(HTTPException) as error:
        salon.ask('本月趋势', intent=insights.TREND)
    assert error.value.status_code == 403 and not salon.queries
