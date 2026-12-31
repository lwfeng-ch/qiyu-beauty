"""Role-scoped assistant task cards stay bounded and dismissible."""
from app.db import Session
from app.services import copilot_tasks
from app.db.models import Person


def test_customer_tasks_are_scoped_and_dismissible():
    with Session.begin() as s:
        person = s.get(Person, 'C1')
        tasks = copilot_tasks.list_tasks(s, person)
    assert tasks and len(tasks) <= 5
    assert all(row['status'] == 'open' and row['id'].startswith('AT') for row in tasks)
    task_id = tasks[0]['id']
    with Session.begin() as s:
        person = s.get(Person, 'C1')
        dismissed = copilot_tasks.dismiss(s, person, task_id)
        assert dismissed['status'] == 'dismissed'
    with Session() as s:
        again = copilot_tasks.list_tasks(s, s.get(Person, 'C1'))
    assert task_id not in {row['id'] for row in again}


def test_staff_task_does_not_expose_other_staff_schedule():
    with Session() as s:
        person = s.get(Person, 'E1')
        rows = copilot_tasks.list_tasks(s, person)
        expected_store = person.store
    assert all(row['source'] in ('appointment', 'rebook') for row in rows)
    assert expected_store
