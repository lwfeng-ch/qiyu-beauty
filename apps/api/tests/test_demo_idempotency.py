"""Synthetic demo seeds are repeatable and preserve edited business facts."""
from datetime import date

from sqlalchemy import select

from app.db import Session
from app.db.demo import STORE, seed_demo
from app.db.models import Appointment, LedgerOrder


def test_workbench_seed_rerun_preserves_appointments_and_ledger():
    first = seed_demo(date(2027, 3, 1))
    assert first['sampleData'] is True
    assert first['insertedAppointments'] > 0

    with Session.begin() as session:
        appointment = session.scalar(select(Appointment).where(Appointment.store == STORE))
        assert appointment is not None
        appointment.data = {**appointment.data, 'operatorEdit': '保留店长修改'}
        session.add(LedgerOrder(
            id='DEMO_LEDGER_KEEP', store=STORE, customer='DEMO_C1', amount_fen=12800,
            data={'appointmentId': appointment.id, 'operatorEdit': '保留收银备注'},
        ))
        appointment_id = appointment.id

    second = seed_demo(date(2027, 3, 1))
    assert second['insertedAppointments'] == 0

    with Session() as session:
        appointment = session.get(Appointment, appointment_id)
        ledger = session.get(LedgerOrder, 'DEMO_LEDGER_KEEP')
        assert appointment.data['operatorEdit'] == '保留店长修改'
        assert ledger is not None and ledger.data['operatorEdit'] == '保留收银备注'


def test_workbench_seed_summary_contains_only_synthetic_roles():
    result = seed_demo(date(2027, 3, 1))
    assert result['accounts'] == ['DEMO_M1', 'DEMO_M2', 'DEMO_F1', 'DEMO_E1', 'DEMO_C1']
    assert result['sampleData'] is True
