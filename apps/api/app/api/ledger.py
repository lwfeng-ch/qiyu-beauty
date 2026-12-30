from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import ledger as ledger_service, reconciliation as reconciliation_service, role_mapping

router = APIRouter(prefix='/ledger', tags=['交易账本'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class OrderInput(Input):
    serviceId: str = Field(min_length=1, max_length=64)
    customer: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=500)
    requestKey: str | None = Field(default=None, max_length=128)


class PaymentInput(Input):
    amountFen: int = Field(gt=0, le=100_000_000)
    channel: str | None = Field(default=None, max_length=32)
    voucher: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=500)
    requestKey: str | None = Field(default=None, max_length=128)


class RefundInput(Input):
    amountFen: int = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=1, max_length=300)
    paymentId: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=500)
    requestKey: str | None = Field(default=None, max_length=128)


class ReconciliationInput(Input):
    sourceName: str | None = Field(default=None, max_length=80)
    csvText: str = Field(min_length=1, max_length=600_000)
    requestKey: str | None = Field(default=None, max_length=128)


@router.get('/orders')
def orders(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'ledger.view')
        return ledger_service.list_orders(s, actor)


@router.post('/orders')
def create_order(body: OrderInput, actor=Depends(identity)):
    with Session.begin() as s:
        return ledger_service.create_order(s, actor, body.model_dump())


@router.get('/orders/{order_id}')
def order(order_id: str, actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'ledger.view')
        return ledger_service.order_view(s, ledger_service.get_order(s, actor, order_id))


@router.post('/orders/{order_id}/payments')
def pay(order_id: str, body: PaymentInput, actor=Depends(identity)):
    with Session.begin() as s:
        return ledger_service.record_payment(s, actor, order_id, body.model_dump())


@router.post('/orders/{order_id}/refunds')
def refund(order_id: str, body: RefundInput, actor=Depends(identity)):
    with Session.begin() as s:
        return ledger_service.record_refund(s, actor, order_id, body.model_dump())


@router.get('/summary')
def summary(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'ledger.view')
        return ledger_service.summary(s, actor)


@router.post('/reconciliations/import')
def import_reconciliation(body: ReconciliationInput, actor=Depends(identity)):
    with Session.begin() as s:
        return reconciliation_service.import_statement(s, actor, body.model_dump())


@router.get('/reconciliations')
def reconciliations(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'ledger.view')
        return reconciliation_service.list_reconciliations(s, actor)


@router.get('/reconciliations/{rid}')
def reconciliation(rid: str, actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'ledger.view')
        return reconciliation_service.get_reconciliation(s, actor, rid)
