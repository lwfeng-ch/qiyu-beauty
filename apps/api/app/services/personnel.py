"""Administrator-reviewed personnel lifecycle; never grants administrator privileges."""
from datetime import timedelta
from sqlalchemy import select
from app.db.models import Account, Person, PersonnelReview, Event
from app.services import booking, accounts, store_access, role_mapping


def permission_preview(s, role, code):
    spec = role_mapping.mapping(s, code)
    if not spec or not spec['active'] or spec['targetRole'] != role:
        booking.fail('INVALID_PERSONNEL', '请选择与岗位匹配的有效权限组', 422)
    return {'roleCode': code, 'roleName': spec['name'], 'permissions': sorted(spec['permissions'])}


def view(s,person):
    account=s.scalar(select(Account).where(Account.actor==person.id))
    return {'id':person.id,'name':person.name,'role':person.role,'active':person.active,
            'version':person.auth_epoch,'username':account.username if account else None,
            'mustChangePassword':bool(account and account.must_change_password),
            'isAccessAdmin':person.can_manage_access, 'roleCode':role_mapping.role_code(person),
            'canBook': person.can_book, 'canReply': role_mapping.has_permission(person, 'reception.reply', s)}


def read(s,actor):
    owner=store_access.current_manager(s,actor,True)
    rows=s.scalars(select(Person).where(Person.store==owner.store,Person.role.in_(('manager','staff'))).order_by(Person.name))
    return {'people':[view(s,p) for p in rows]}


def target(s,owner,pid):
    person=s.scalar(select(Person).where(Person.id==pid,Person.store==owner.store).with_for_update())
    if not person or person.role not in ('manager','staff'):booking.fail('NOT_FOUND','本店没有该工作人员',404)
    if person.id==owner.id or person.can_manage_access:booking.fail('FORBIDDEN','不能通过此入口修改自己或管理员',403)
    return person


def propose(s,actor,pid,body):
    booking.lock_store(s,actor);owner=store_access.current_manager(s,actor,True)
    reason=body.reason.strip()
    if not reason:booking.fail('INVALID_PERSONNEL','请填写操作原因',422)
    if body.kind!='create' and body.roleCode is not None:
        booking.fail('INVALID_PERSONNEL', '已有人员不可通过此入口变更岗位', 422)
    if body.kind=='create':
        if pid or body.version is not None or not body.username or not body.name or not body.role or not body.password:
            booking.fail('INVALID_PERSONNEL','开通账号需姓名、登录账号、角色和临时密码',422)
        username=body.username.strip().lower()
        if s.scalar(select(Account.id).where(Account.username==username)):
            booking.fail('ACCOUNT_EXISTS','登录账号已使用',409)
        data={'username':username,'name':body.name.strip(),'role':body.role,
              'passwordHash':accounts.hash_password(body.password.get_secret_value()),'reason':reason}
        code = body.roleCode or ('beautician' if body.role == 'staff' else 'readonly')
        data.update(permission_preview(s, body.role, code))
        if not data['name']:booking.fail('INVALID_PERSONNEL','姓名不能为空',422)
        expected=None;before=None
    else:
        if not pid or body.name is not None or body.role is not None or (body.username is not None and body.kind!='open'):
            booking.fail('INVALID_PERSONNEL','此操作不接受姓名、登录账号或角色字段',422)
        person=target(s,owner,pid)
        if body.version!=person.auth_epoch:booking.fail('STALE_PERSONNEL','人员状态已更新，请重新读取')
        if body.kind=='open':
            if not body.username or not body.password or s.scalar(select(Account.id).where(Account.actor==pid)):
                booking.fail('ACCOUNT_EXISTS','开通需新账号及临时密码，已有账号请重置密码',422)
            username=body.username.lower()
            if s.scalar(select(Account.id).where(Account.username==username)):
                booking.fail('ACCOUNT_EXISTS','登录账号已使用',409)
            data={'username':username,'name':person.name,'role':person.role,
                  'passwordHash':accounts.hash_password(body.password.get_secret_value()),'reason':reason}
        elif body.kind in ('enable','disable'):
            if body.password is not None or person.active==(body.kind=='enable'):
                booking.fail('INVALID_PERSONNEL','人员状态无变化或字段不适用',422)
            data={'reason':reason}
        else:
            if not body.password or not s.scalar(select(Account.id).where(Account.actor==pid)):
                booking.fail('ACCOUNT_REQUIRED','重置需已有独立账号和新临时密码',422)
            data={'passwordHash':accounts.hash_password(body.password.get_secret_value()),'reason':reason}
        before=view(s,person);data['before']=before;expected=person.auth_epoch
    review=PersonnelReview(id=booking.uid(),store=owner.store,actor=owner.id,target=pid,
        kind=body.kind,expected_epoch=expected,data=data,expires=booking.now()+timedelta(minutes=10))
    s.add(review);s.flush()
    return {'id':review.id,'kind':review.kind,'before':before,
            'person':{k:v for k,v in data.items() if k in ('username','name','role','roleName','roleCode','permissions')},
            'reason':reason,'expires':review.expires.isoformat()}


def confirm(s,actor,rid,key,inject_failure=False):
    booking.lock_store(s,actor);owner=store_access.current_manager(s,actor,True)
    review=s.get(PersonnelReview,rid)
    if not review or review.actor!=owner.id or review.store!=owner.store:booking.fail('NOT_FOUND','人员核对单不存在',404)
    old=s.scalar(select(PersonnelReview).where(PersonnelReview.store==owner.store,
        PersonnelReview.actor==owner.id,PersonnelReview.request_key==key))
    if old and old.id!=review.id:booking.fail('KEY_REUSED','请求标识已用于另一张人员核对单')
    if review.result is not None:return review.result
    if review.expires<=booking.now():booking.fail('EXPIRED','人员核对单已过期')
    if review.kind=='create':
        if s.scalar(select(Account.id).where(Account.username==review.data['username'])):
            booking.fail('ACCOUNT_EXISTS','登录账号已使用',409)
        code = review.data.get('roleCode')
        if not code or permission_preview(s, review.data['role'], code)['permissions'] != review.data.get('permissions'):
            booking.fail('STALE_PERSONNEL', '岗位授权已变化，请重新核对')
        person=Person(id='P'+booking.uid(),store=owner.store,name=review.data['name'],role=review.data['role'],role_code=code,
                      can_book=False,can_manage_access=False,active=True,data={'passwordOnly': True})
        s.add(person);s.flush()
        account=Account(id=booking.uid(),actor=person.id,username=review.data['username'],
            password_hash=review.data['passwordHash'],must_change_password=True,password_changed_at=booking.now())
        s.add(account)
    else:
        person=target(s,owner,review.target)
        if person.auth_epoch!=review.expected_epoch or view(s,person)!=review.data['before']:
            booking.fail('STALE_PERSONNEL','人员或账号已变化，请重新核对')
        if review.kind=='open':
            if (s.scalar(select(Account.id).where(Account.actor==person.id))
                or s.scalar(select(Account.id).where(Account.username==review.data['username']))):
                booking.fail('ACCOUNT_EXISTS','人员或登录账号已开通，请重新核对')
            s.add(Account(id=booking.uid(),actor=person.id,username=review.data['username'],
                password_hash=review.data['passwordHash'],must_change_password=True,password_changed_at=booking.now()))
        elif review.kind in ('enable','disable'):person.active=review.kind=='enable'
        else:
            account=s.scalar(select(Account).where(Account.actor==person.id).with_for_update())
            if not account:booking.fail('ACCOUNT_REQUIRED','独立账号不存在')
            account.password_hash=review.data['passwordHash'];account.must_change_password=True
            account.version+=1;account.failed_attempts=0;account.locked_until=None;account.password_changed_at=booking.now()
        accounts.revoke(s,person)
    s.flush()
    if inject_failure:raise RuntimeError('injected personnel failure')
    review.result={'reviewId':review.id,'person':view(s,person)};review.request_key=key
    s.add(Event(id=booking.uid(),actor=owner.id,kind='personnel.'+review.kind,
        data={'target':person.id,'reason':review.data['reason']}))
    s.flush();return review.result
