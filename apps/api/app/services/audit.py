"""Bounded administrator audit projection; never exposes event payloads or credentials."""
from datetime import datetime,time,timedelta
from sqlalchemy import select,func,or_
from app.db.models import Event,Person
from app.services import booking,schedule,store_access

LABELS={'auth.login':'账号登录','auth.login_failed':'登录未成功','auth.logout':'账号退出','auth.password_changed':'修改密码',
        'personnel.create':'新增人员账号','personnel.open':'开通已有人员账号','personnel.enable':'启用人员','personnel.disable':'停用人员','personnel.reset':'重置临时密码',
        'access.changed':'调整业务权限','care.saved':'保存护理草稿','care.published':'发布护理记录','care.corrected':'更正护理记录',
        'confirmed':'确认预约'}
CATEGORIES=('auth','personnel','access','appointment','care','publishing')


def read(s,actor,start=None,end=None,category='',page=1,page_size=25,include_undated=False):
    owner=store_access.current_manager(s,actor,True)
    end=end or booking.now().astimezone(schedule.ZONE).date()
    try:
        start=start or end-timedelta(days=29)
        lower=datetime.combine(start,time.min,schedule.ZONE)
        upper=datetime.combine(end+timedelta(days=1),time.min,schedule.ZONE)
    except OverflowError:booking.fail('INVALID_RANGE','日期范围超出支持范围',422)
    if end<start or (end-start).days>365:booking.fail('INVALID_RANGE','审计范围最多366天',422)
    window=(Event.created_at>=lower)&(Event.created_at<upper)
    if include_undated:window=or_(window,Event.created_at.is_(None))
    query=select(Event).where(Event.store==owner.store,window)
    if category:
        if category not in CATEGORIES:booking.fail('INVALID_CATEGORY','未知操作类别',422)
        condition=Event.kind.startswith(category+'.')
        if category=='appointment':condition=or_(condition,Event.kind=='confirmed')
        if category=='publishing':condition=or_(*(Event.kind.startswith(prefix+'.') for prefix in ('publishing','account','executor','delivery')))
        query=query.where(condition)
    total=s.scalar(select(func.count()).select_from(query.subquery()))
    rows=s.scalars(query.order_by(Event.created_at.desc().nullslast(),Event.id.desc()).offset((page-1)*page_size).limit(page_size))
    items=[]
    for event in rows:
        person=s.get(Person,event.actor)
        target=next((event.data[k] for k in ('target','appointment','record','job','work','account','executor')
                     if isinstance(event.data.get(k),str)),None)
        items.append({'id':event.id,'time':event.created_at.astimezone(schedule.ZONE).isoformat() if event.created_at else None,
            'actorName':person.name if person and person.store==owner.store else '系统执行端',
            'action':LABELS.get(event.kind,event.kind),'kind':event.kind,'target':target})
    return {'fromDate':start.isoformat(),'toDate':end.isoformat(),'page':page,'pageSize':page_size,'total':total,'items':items}
