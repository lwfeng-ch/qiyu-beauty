"""Assistant plans are read-only. Verify that each confirmed result reaches its existing domain."""
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.db import Session
from app.db.brief_demo import SECOND, seed_brief_demo
from app.db.demo import STORE, seed_demo
from app.db.models import FollowUpTask, Person, Service
from app.db.operations import OperationRecord
from app.db.people_demo import seed_people_demo
from app.services import copilot_manager as manager, promo_studio, retention, team_ops


@pytest.fixture
def salon():
    seed_demo()
    seed_brief_demo()
    seed_people_demo()
    with Session.begin() as s:
        yield s, s.get(Person, 'DEMO_M1')


def apply(s, actor, action, **changes):
    original = {f['key']: f['value'] for f in action['fields']}
    return manager.confirm(s, actor, action['kind'], action['payload'], {**original, **changes}, 'control-1')


def test_aggregate_context_and_real_staff_receipt(salon):
    s, owner = salon
    facts = manager.context(s, owner)
    serialized = json.dumps(facts, ensure_ascii=False)
    for value in (STORE, SECOND, 'DEMO_', '湖滨', '城西', '林店长', '许静', '方语桐', '工作日午后'):
        assert value not in serialized
    assert [r['netFen'] for r in facts['yesterday']] == [500000, 400000]
    assert facts['eligibleFollowups'] == 1
    assert 2 <= len(manager.opportunities(s, owner)) <= 4
    plan = manager.plan(s, owner, '看昨天两店业绩，找出最需要我处理的，把任务交给合适的人',
                        {'taskNote': '请在交班前说明进展。', 'analysis': '因为员工迟到导致业绩下降。'}, {})
    assert '9,000.00 元' in plan['answer'] and '1,250.00 元' in plan['answer']
    assert '迟到' not in plan['answer'] and '600.00 元' in plan['answer']
    assert not s.scalar(select(OperationRecord.id).where(OperationRecord.kind == 'team.assignment'))
    action, = plan['actions']
    assert action['payload']['staff'] == 'DEMO_E2' and '交班前' in action['fields'][0]['value']
    result = apply(s, owner, action, taskNote='请核对交接资料')
    assert result['target'] == '团队协作'
    again = manager.plan(s, owner, manager.REVIEW_PROMPT, {}, {})['actions'][0]
    assert again['payload']['appointment'] != action['payload']['appointment']
    staff = s.get(Person, 'DEMO_E2')
    row, = team_ops.board(s, staff, None)['items']
    assert row['note'] == '请核对交接资料' and row['actions'] == ['complete']
    assert not team_ops.board(s, s.get(Person, 'DEMO_E1'), None)['items']
    team_ops.resolve(s, staff, row['id'], SimpleNamespace(version=1, action='complete', receipt='已复核'))
    assert team_ops.board(s, owner, None)['items'][0]['receipt'] == '已复核'


def test_branch_dispatch_rechecks_scope(salon):
    s, owner = salon
    action, = manager.plan(s, owner, '昨天两家店情况，派给分店店长核对', {}, {})['actions']
    assert action['payload']['store'] == SECOND
    apply(s, owner, action)
    recipient = s.get(Person, 'DEMO_M3')
    row, = team_ops.board(s, recipient, None)['items']
    assert row['kind'] == 'dispatch' and row['actions'] == ['complete']
    team_ops.scope(s, recipient, SimpleNamespace(managerId=owner.id, allow=False, version=1, reason='撤回'))
    with pytest.raises(HTTPException) as error:
        apply(s, owner, action)
    assert error.value.status_code == 403
    assert len(manager.context(s, owner)['yesterday']) == 1


def test_deactivated_employee_and_wrong_role_cannot_receive_or_issue(salon):
    s, owner = salon
    action, = manager.plan(s, owner, manager.REVIEW_PROMPT, {}, {})['actions']
    s.get(Person, action['payload']['staff']).active = False
    s.flush()
    with pytest.raises(HTTPException) as stale:
        apply(s, owner, action)
    assert stale.value.status_code == 409
    for identity in ('DEMO_F1', 'DEMO_M2'):
        p = s.get(Person, identity)
        facts = manager.context(s, p)
        assert len(facts['yesterday']) == 1 and 'tomorrow' not in facts
        assert not manager.plan(s, p, manager.REVIEW_PROMPT, {}, {})['actions']
        assert not manager.plan(s, p, manager.PROMO_PROMPT, {}, {})['actions']
        with pytest.raises(HTTPException) as forbidden:
            apply(s, p, action)
        assert forbidden.value.status_code == 403
    with pytest.raises(HTTPException) as denied:
        manager.context(s, s.get(Person, 'DEMO_E1'))
    assert denied.value.status_code == 403


def test_promo_slot_recheck_and_local_media(salon, monkeypatch):
    s, owner = salon
    renders = []

    def render(actor, service_id, theme, *, heading):
        renders.append((actor.id, service_id, heading))
        return {'poster': 'poster', 'video': 'video', 'offer': action['payload']['offer']}

    monkeypatch.setattr(promo_studio, 'generate', render)
    plan = manager.plan(s, owner, '给明天下午有空档的眼周项目做个推广',
                        {'caption': '为忙碌的日子留一点空白。', 'headline': '限时一折'}, {})
    action, = plan['actions']
    assert not renders and '限时一折' not in str(action)
    assert action['payload']['start'] >= '13:00' and action['payload']['offer']['id'] == 'DEMO_S2'
    with pytest.raises(HTTPException) as invalid:
        apply(s, owner, action, caption='最低只要 1 元')
    assert invalid.value.status_code == 422 and not renders
    output = apply(s, owner, action, headline='午后小憩')
    assert renders == [('DEMO_M1', 'DEMO_S2', '午后小憩')]
    assert output['media']['poster'] == 'poster' and output['media']['video'] == 'video'
    assert '午后小憩' in output['media']['caption'] and '为忙碌的日子' in output['media']['caption']
    assert '298 元' in output['media']['caption']
    service = s.get(Service, 'DEMO_S2')
    service.data = {**service.data, 'priceFen': 100}
    s.flush()
    with pytest.raises(HTTPException) as stale:
        apply(s, owner, action)
    assert stale.value.status_code == 409 and len(renders) == 1
    assert not manager.plan(s, owner, '明天 20:50 到 21:00 做个推广', {}, {})['actions']


def test_distinct_review_and_promo_dates_in_one_turn(salon):
    s, owner = salon
    text = '先看看昨天两家店业绩，再给明天下午的补水护理做个推广'
    review = manager.plan(s, owner, text, {'intent': 'manager.review', 'day': '2027-03-02'}, {})
    promo = manager.plan(s, owner, text, {'intent': 'manager.promo', 'day': '2027-02-28'}, {})
    assert review['actions'][0]['kind'] == 'manager.assign'
    assert review['memory']['day'] == '2027-02-28'
    choice = promo['actions'][0]['payload']
    assert choice['day'] == '2027-03-02' and choice['offer']['id'] == 'DEMO_S1'
    revised = manager.plan(s, owner, '换一个更简洁的语气',
                           {'intent': 'manager.promo', 'caption': '留一刻给自己。'}, promo['memory'])
    assert revised['actions'][0]['payload'] == choice
    assert revised['actions'][0]['fields'][1]['value'] == '留一刻给自己。'


@pytest.mark.parametrize('prefs', [{'denied': True}, {'allowMarketing': False}, {'manualTakeover': True}])
def test_followup_eligibility_rechecked_after_preview(salon, prefs):
    s, owner = salon
    plan = manager.plan(s, owner, manager.RECALL_PROMPT, {'followup': '最近还好吗？'}, {})
    action, = plan['actions']
    assert action['payload']['customer'] == 'DEMO_P03'
    assert action['fields'][0]['value'] == '最近还好吗？'
    retention.update_prefs(s, owner, 'DEMO_P03', prefs)
    with pytest.raises(HTTPException) as stale:
        apply(s, owner, action)
    assert stale.value.status_code == 409
    assert not manager.plan(s, owner, manager.RECALL_PROMPT, {}, {})['actions']


def test_front_desk_followup_draft_only(salon):
    s, _ = salon
    clerk, viewer = (s.get(Person, pid) for pid in ('DEMO_F1', 'DEMO_M2'))
    assert not manager.plan(s, viewer, manager.RECALL_PROMPT, {}, {})['actions']
    action, = manager.plan(s, clerk, manager.RECALL_PROMPT, {}, {})['actions']
    with pytest.raises(HTTPException) as forbidden:
        apply(s, viewer, action)
    assert forbidden.value.status_code == 403
    receipt = apply(s, clerk, action, followup='您上次护理后的感受如何？')
    assert '未发送' in receipt['message']
    follow = s.scalar(select(FollowUpTask).where(FollowUpTask.customer == 'DEMO_P03'))
    assert follow.status == 'draft' and follow.data['summary'] == '您上次护理后的感受如何？'
    assert not manager.plan(s, clerk, manager.RECALL_PROMPT, {}, {})['actions']

