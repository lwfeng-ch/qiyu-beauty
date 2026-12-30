"""Bounded role-scoped service history using existing appointment facts."""
from datetime import datetime, timedelta, time
from sqlalchemy import select, func, or_
from app.db.models import Appointment, CareRecord
from app.services import booking, schedule


def read(s, actor, start=None, end=None, query='', page=1, page_size=20):
    current, _, scoped=schedule.scoped(s,actor)
    end=end or booking.now().astimezone(schedule.ZONE).date()
    try:
        start=start or end-timedelta(days=89)
        upper=datetime.combine(end+timedelta(days=1),time.min,schedule.ZONE)
    except OverflowError:
        booking.fail('INVALID_RANGE','日期范围超出支持范围',422)
    if end<start or (end-start).days>365:
        booking.fail('INVALID_RANGE','历史范围最多366天，结束日期不能早于开始',422)
    base=scoped.where(Appointment.start>=datetime.combine(start,time.min,schedule.ZONE),Appointment.start<upper)
    if query.strip():
        escaped=query.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        pattern='%'+escaped+'%'
        base=base.where(or_(Appointment.data['customerName'].as_string().ilike(pattern,escape='\\'),
                           Appointment.data['serviceName'].as_string().ilike(pattern,escape='\\')))
    total=s.scalar(select(func.count()).select_from(base.subquery()))
    rows=list(s.scalars(base.order_by(Appointment.start.desc(),Appointment.id.desc()).offset((page-1)*page_size).limit(page_size)))
    items=[]
    for row in rows:
        published=s.scalar(select(CareRecord).where(CareRecord.store==current.store,
            CareRecord.appointment==row.id,CareRecord.state=='published').order_by(CareRecord.revision.desc()).limit(1)) if row.status=='completed' else None
        items.append({**schedule.item(row,current.role),'careSummary':published.summary[:120] if published else None})
    return {'fromDate':start.isoformat(),'toDate':end.isoformat(),'page':page,'pageSize':page_size,'total':total,'items':items}
