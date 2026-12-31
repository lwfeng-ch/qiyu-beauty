"""Only preconfigured access administrators may grant operational manager access."""
from datetime import timedelta
from sqlalchemy import select
from app.db.models import Person, AccessReview, Event
from app.services import booking


def current_manager(s, actor, require_admin=False):
    current=booking.current_actor(s,actor)
    if not current or current.store!=actor.store or current.role!='manager':
        booking.fail('FORBIDDEN','仅本店管理人员可查看权限',403)
    if require_admin and not current.can_manage_access:
        booking.fail('FORBIDDEN','需要预配置的门店授权管理员',403)
    return current


def view(person):
    return {'id':person.id,'name':person.name,'canBook':person.can_book,
            'isAccessAdmin':person.can_manage_access,'version':person.access_revision,'active':person.active}


def read(s, actor):
    current=current_manager(s,actor)
    people=list(s.scalars(select(Person).where(Person.store==current.store,Person.role=='manager').order_by(Person.id))) if current.can_manage_access else [current]
    return {'canManage':current.can_manage_access,'people':[view(p) for p in people]}


def target(s, current, pid):
    person=s.scalar(select(Person).where(Person.id==pid,Person.store==current.store).with_for_update())
    if not person or person.role!='manager':
        booking.fail('NOT_FOUND','本店没有该管理人员',404)
    if person.id==current.id or person.can_manage_access:
        booking.fail('FORBIDDEN','不能通过本页修改自己或授权管理员',403)
    return person


def propose(s, actor, pid, body):
    booking.lock_store(s,actor)
    current=current_manager(s,actor,True);person=target(s,current,pid)
    if body.canBook and person.role_code=='readonly':
        booking.fail('FORBIDDEN','只读岗位不能开通服务处理权，请先调整岗位',403)
    if person.access_revision!=body.version:
        booking.fail('STALE_ACCESS','权限已更新，请重新读取')
    if person.can_book==body.canBook or not body.reason.strip():
        booking.fail('INVALID_ACCESS','请修改权限并填写调整原因',422)
    review=AccessReview(id=booking.uid(),store=current.store,actor=current.id,target=person.id,
        expected_revision=person.access_revision,data={'before':view(person),'canBook':body.canBook,'reason':body.reason.strip()},
        expires=booking.now()+timedelta(minutes=10))
    s.add(review);s.flush()
    return {'id':review.id,'before':view(person),'after':{**view(person),'canBook':body.canBook},
            'reason':review.data['reason'],'expires':review.expires.isoformat()}


def confirm(s, actor, rid, key, inject_failure=False):
    booking.lock_store(s,actor)
    current=current_manager(s,actor,True)
    review=s.get(AccessReview,rid)
    if not review or review.store!=current.store or review.actor!=current.id:
        booking.fail('NOT_FOUND','授权核对单不存在',404)
    person=target(s,current,review.target)
    old=s.scalar(select(AccessReview).where(AccessReview.store==current.store,
        AccessReview.actor==current.id,AccessReview.request_key==key))
    if old and old.id!=review.id:
        booking.fail('KEY_REUSED','请求标识已用于另一张授权核对单')
    if review.result is not None:return review.result
    if review.expires<=booking.now():booking.fail('EXPIRED','授权核对单已过期')
    if review.data['canBook'] and person.role_code=='readonly':
        booking.fail('FORBIDDEN','只读岗位不能开通服务处理权',403)
    if person.access_revision!=review.expected_revision or view(person)!=review.data['before']:
        booking.fail('STALE_ACCESS','目标权限或资料已变化，请重新核对')
    before=view(person)
    person.can_book=review.data['canBook'];person.access_revision+=1
    s.flush()
    if inject_failure:raise RuntimeError('injected access failure')
    review.result={'reviewId':review.id,'person':view(person)};review.request_key=key
    s.add(Event(id=booking.uid(),actor=current.id,kind='access.changed',
        data={'target':person.id,'before':before,'after':view(person),'reason':review.data['reason']}))
    s.flush();return review.result
