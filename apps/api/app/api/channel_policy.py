"""Local multi-store policy checks and fake channel adapter controls."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.auth import identity
from app.db import Session
from app.services import booking, business_brief, channel_adapter, role_mapping

router = APIRouter(prefix='/channel-policy', tags=['门店策略'])


class PolicyCheck(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    operation: Literal['read', 'write']
    storeId: str | None = Field(default=None, max_length=120)
    channel: str = Field(default='mock', min_length=1, max_length=40)


class FakeAuthorize(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    channel: str = Field(min_length=1, max_length=40)
    account: str = Field(default='本机模拟账号', min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=lambda: ['content.submit'], max_length=8)


class FakeSubmit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    channel: str = Field(min_length=1, max_length=40)
    assetHash: str = Field(min_length=8, max_length=160)
    version: int = Field(ge=1, strict=True)
    requestKey: str = Field(min_length=1, max_length=160)
    payload: dict[str, Any] = Field(min_length=1, max_length=20)
    confirmed: StrictBool


class FakeState(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    state: Literal['submitted', 'unknown', 'rejected']
    confirmed: StrictBool


def _manager(session, actor):
    person = booking.current_actor(session, actor)
    role_mapping.require_permission(session, person, 'analytics.view')
    if person.role != 'manager':
        booking.fail('FORBIDDEN', '只有经营人员可以查看门店策略', 403)
    return person


def _readable_stores(session, person):
    stores, can_compare, complete = business_brief._scope(session, person, 'home')
    return stores, can_compare, complete


@router.get('/summary')
def summary(actor=Depends(identity)):
    with Session() as session:
        person = _manager(session, actor)
        stores, can_compare, complete = _readable_stores(session, person)
        return {
            'store': person.store,
            'readableStores': [{'id': store.id, 'name': (store.data or {}).get('name', store.id)}
                               for store in stores],
            'writableStores': [person.store],
            'canCompareStores': can_compare,
            'complete': complete,
            'channels': channel_adapter.fake_adapter.channels(),
            'localOnly': True,
            'notice': '跨店只读洞察，本店动作写入。当前为 fake channel adapter。',
        }


@router.post('/check')
def check(body: PolicyCheck, actor=Depends(identity)):
    with Session() as session:
        person = _manager(session, actor)
        stores, _, _ = _readable_stores(session, person)
        readable = {store.id for store in stores}
        target = body.storeId or person.store
        if body.channel not in channel_adapter.SUPPORTED_CHANNELS:
            booking.fail('CHANNEL_UNSUPPORTED', '当前渠道未配置本机模拟适配器', 422)
        if body.operation == 'write' and target != person.store:
            booking.fail('CROSS_STORE_WRITE', '跨店只读范围不能生成写入动作', 403)
        if body.operation == 'read' and target not in readable:
            booking.fail('STORE_SCOPE', '当前身份没有该门店的读取授权', 403)
        return {
            'allowed': True, 'operation': body.operation, 'store': target,
            'scope': 'home_write' if body.operation == 'write' else ('branch_read' if target != person.store else 'home_read'),
            'channel': body.channel, 'localOnly': True,
        }


@router.post('/fake/authorize')
def authorize(body: FakeAuthorize, actor=Depends(identity)):
    with Session() as session:
        person = _manager(session, actor)
        role_mapping.require_permission(session, person, 'publish.manage')
    return channel_adapter.fake_adapter.authorize(person.store, body.channel, body.account, tuple(body.scopes))


def _publisher(session, actor):
    person = _manager(session, actor)
    role_mapping.require_permission(session, person, 'publish.manage')
    return person


def _audit(person, action: str, result: dict[str, Any]) -> dict[str, Any]:
    return {**result, 'audit': {
        'action': action, 'actor': person.id, 'store': person.store,
        'mode': 'fake', 'externalWrites': False,
    }}


@router.post('/fake/submit')
def submit(body: FakeSubmit, actor=Depends(identity)):
    with Session() as session:
        person = _publisher(session, actor)
        if body.confirmed is not True:
            booking.fail('CONFIRM_REQUIRED', '请明确确认本机模拟提交', 422)
        result = channel_adapter.fake_adapter.submit(
            person.store, body.channel, body.assetHash, body.version,
            body.requestKey, body.payload,
        )
        return _audit(person, 'channel.submit', result)


@router.get('/fake/receipts/{receipt_id}')
def query(receipt_id: str, actor=Depends(identity)):
    with Session() as session:
        person = _publisher(session, actor)
        result = channel_adapter.fake_adapter.query(receipt_id)
        if result.get('store') != person.store:
            booking.fail('STORE_SCOPE', '当前身份没有该门店的回执权限', 403)
        return _audit(person, 'channel.query', result)


@router.post('/fake/receipts/{receipt_id}/state')
def state(receipt_id: str, body: FakeState, actor=Depends(identity)):
    with Session() as session:
        person = _publisher(session, actor)
        if body.confirmed is not True:
            booking.fail('CONFIRM_REQUIRED', '请明确确认本机回执状态变更', 422)
        result = channel_adapter.fake_adapter.transition(receipt_id, body.state)
        if result.get('store') != person.store:
            booking.fail('STORE_SCOPE', '当前身份没有该门店的回执权限', 403)
        return _audit(person, 'channel.transition', result)


@router.post('/fake/receipts/{receipt_id}/revoke')
def revoke(receipt_id: str, body: FakeState, actor=Depends(identity)):
    with Session() as session:
        person = _publisher(session, actor)
        if body.confirmed is not True:
            booking.fail('CONFIRM_REQUIRED', '请明确确认撤回本机回执', 422)
        result = channel_adapter.fake_adapter.revoke(receipt_id)
        if result.get('store') != person.store:
            booking.fail('STORE_SCOPE', '当前身份没有该门店的回执权限', 403)
        return _audit(person, 'channel.revoke', result)
