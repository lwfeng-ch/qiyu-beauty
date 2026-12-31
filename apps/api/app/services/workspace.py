"""Role-scoped workbench facts; no synthesized performance or revenue."""
from datetime import timedelta
from sqlalchemy import select, func
from app.db.models import Person, Service, Task
from app.services import booking, schedule


def snapshot(s, actor):
    current, store, _ = schedule.scoped(s, actor)
    now = booking.now().astimezone(schedule.ZONE)
    today = schedule.calendar(s, current, now.date(), 1)
    history = schedule.calendar(s, current, now.date() - timedelta(days=6), 7)
    own_tasks = select(Task).where(Task.store == current.store, Task.actor == current.id)
    task_count = s.scalar(select(func.count()).select_from(own_tasks.subquery()))
    tasks = list(s.scalars(own_tasks.order_by(Task.id.desc()).limit(3)))
    services = list(s.scalars(select(Service).where(Service.store == current.store).order_by(Service.id)))
    active = [v for v in services if v.data.get('active')]
    customer_options = []
    staff_options = []
    service_options = []
    human_count = 0
    customer_count = 0
    if current.role == 'manager':
        customers = list(s.scalars(select(Person).where(Person.store == current.store, Person.role == 'customer', Person.active.is_(True)).order_by(Person.name)))
        customer_count = len(customers)
        customer_options = [{'id': p.id, 'name': p.name} for p in customers]
        human_count = s.scalar(select(func.count()).select_from(Task).where(Task.store == current.store, Task.human.is_(True)))
    if current.role != 'staff':
        staff_options = [{'id': p.id, 'name': p.name, 'serviceIds': p.data.get('services', [])}
                         for p in s.scalars(select(Person).where(Person.store == current.store, Person.role == 'staff', Person.active.is_(True)).order_by(Person.name))]
        service_options = [{'id': v.id, 'name': v.data['name'], 'minutes': v.data['minutes'], 'priceFen': v.data['priceFen']} for v in active]
    metrics = [
        {'label': '今日预约', 'value': today['summary']['appointments'], 'unit': '单', 'icon': 'calendar', 'target': '预约日历'},
        {'label': '已排服务时长', 'value': today['summary']['serviceMinutes'], 'unit': '分钟', 'icon': 'clock', 'target': '预约日历'},
    ]
    if current.role == 'manager':
        metrics.extend([
            {'label': '人工会话', 'value': human_count, 'unit': '项', 'icon': 'chat', 'target': '人工接待'},
            {'label': '登记顾客', 'value': customer_count, 'unit': '位', 'icon': 'users', 'target': None},
        ])
    elif current.role == 'customer':
        metrics.append({'label': '我的咨询任务', 'value': task_count, 'unit': '项', 'icon': 'task', 'target': '任务记录'})
    hour = now.hour
    return {'today': now.date().isoformat(), 'greeting': '早上好' if 5 <= hour < 12 else '下午好' if 12 <= hour < 18 else '晚上好',
        'store': {'id': store.id, 'name': store.data['name'], 'opens': store.data['opens'], 'closes': store.data['closes'], 'step': store.data['step'],
                  'sampleData': store.data.get('sampleDataset') == 'workbench-v1'},
        'role': current.role, 'metrics': metrics, 'appointments': today['appointments'][:6],
        'todayTotal': today['summary']['appointments'], 'nextAppointmentDate': today['nextAppointmentDate'],
        'activity': [{'date': d['date'], 'appointments': d['appointments']} for d in history['daily']],
        'tasks': [{'id': t.id, 'status': t.status, 'version': t.version} for t in tasks],
        'options': {'customers': customer_options, 'staff': staff_options, 'services': service_options},
        'humanCount': human_count, 'canBook': today['canBook']}
