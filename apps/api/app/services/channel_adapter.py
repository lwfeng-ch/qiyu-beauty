"""Local channel adapter used to validate publishing state transitions.

The adapter deliberately stores only synthetic receipt state. It never accepts
or persists OAuth tokens and it never represents a local receipt as an external
platform acknowledgement.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from threading import RLock
from typing import Any


class ChannelAdapterError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


SUPPORTED_CHANNELS = {
    'douyin': '抖音',
    'wechat_video': '视频号',
    'xiaohongshu': '小红书',
    'mock': '本地模拟渠道',
}
RECEIPT_STATES = {'submitted', 'accepted', 'unknown', 'rejected', 'revoked'}


def _key(*parts: Any) -> str:
    raw = '|'.join(str(part or '') for part in parts)
    return sha256(raw.encode('utf-8')).hexdigest()[:32]


class FakeChannelAdapter:
    """In-memory adapter for local demos and deterministic tests."""

    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], dict[str, Any]] = {}
        self._receipts: dict[str, dict[str, Any]] = {}
        self._requests: dict[tuple[str, str, str], str] = {}
        self._lock = RLock()

    @staticmethod
    def channels() -> list[dict[str, str]]:
        return [{'id': key, 'name': name, 'mode': 'fake'}
                for key, name in SUPPORTED_CHANNELS.items()]

    def authorize(self, store: str, channel: str, account: str = '本机模拟账号',
                  scopes: tuple[str, ...] = ('content.submit',)) -> dict[str, Any]:
        if not store or channel not in SUPPORTED_CHANNELS:
            raise ChannelAdapterError('CHANNEL_UNSUPPORTED', '当前渠道未配置本机模拟适配器')
        binding = _key(store, channel, account)
        grant = {
            'store': store, 'channel': channel, 'account': account,
            'binding': binding, 'scopes': sorted(set(scopes)),
            'state': 'authorized', 'mode': 'fake',
        }
        with self._lock:
            self._grants[(store, channel)] = grant
        return deepcopy(grant)

    def submit(self, store: str, channel: str, asset_hash: str, version: int,
               request_key: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not request_key or not asset_hash or version < 1 or not payload:
            raise ChannelAdapterError('INVALID_SUBMISSION', '素材、版本、请求标识和内容不能为空')
        with self._lock:
            grant = self._grants.get((store, channel))
            if not grant or grant['state'] != 'authorized':
                raise ChannelAdapterError('CHANNEL_UNAUTHORIZED', '渠道尚未授权或已撤销')
            if 'content.submit' not in grant['scopes']:
                raise ChannelAdapterError('CHANNEL_SCOPE_MISSING', '当前模拟账号没有提交权限')
            request = (store, channel, request_key)
            prior = self._requests.get(request)
            if prior:
                return deepcopy(self._receipts[prior]) | {'deduped': True}
            receipt_id = 'FAKE-' + _key(store, channel, request_key, asset_hash, version)
            receipt = {
                'receiptId': receipt_id, 'store': store, 'channel': channel,
                'assetHash': asset_hash, 'version': version, 'state': 'submitted',
                'mode': 'fake', 'platformVerified': False,
                'message': '已提交本机模拟渠道，未代表平台受理。',
            }
            self._requests[request] = receipt_id
            self._receipts[receipt_id] = receipt
            return deepcopy(receipt) | {'deduped': False}

    def query(self, receipt_id: str) -> dict[str, Any]:
        with self._lock:
            receipt = self._receipts.get(receipt_id)
            if not receipt:
                raise ChannelAdapterError('RECEIPT_NOT_FOUND', '模拟回执不存在')
            if receipt['state'] == 'submitted':
                receipt = {**receipt, 'state': 'accepted',
                           'message': '模拟渠道返回 accepted，仅用于本机状态机演示。',
                           'platformVerified': True}
                self._receipts[receipt_id] = receipt
            return deepcopy(receipt)

    def revoke(self, receipt_id: str) -> dict[str, Any]:
        with self._lock:
            receipt = self._receipts.get(receipt_id)
            if not receipt:
                raise ChannelAdapterError('RECEIPT_NOT_FOUND', '模拟回执不存在')
            if receipt['state'] != 'revoked':
                receipt = {**receipt, 'state': 'revoked',
                           'platformVerified': False, 'message': '本机模拟回执已撤回。'}
                self._receipts[receipt_id] = receipt
            return deepcopy(receipt)

    def transition(self, receipt_id: str, state: str) -> dict[str, Any]:
        """Move a fake receipt through local-only unknown/rejected states."""
        if state not in {'submitted', 'unknown', 'rejected'}:
            raise ChannelAdapterError('INVALID_RECEIPT_STATE', '本机只允许模拟 submitted、unknown 或 rejected')
        with self._lock:
            receipt = self._receipts.get(receipt_id)
            if not receipt:
                raise ChannelAdapterError('RECEIPT_NOT_FOUND', '模拟回执不存在')
            receipt = {**receipt, 'state': state, 'platformVerified': False,
                       'message': f'本机模拟回执状态已更新为 {state}。'}
            self._receipts[receipt_id] = receipt
            return deepcopy(receipt)

    @staticmethod
    def normalize_receipt(raw: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ChannelAdapterError('INVALID_RECEIPT', '平台回执必须是对象')
        state = str(raw.get('state') or raw.get('status') or 'unknown').lower()
        if state not in RECEIPT_STATES:
            state = 'unknown'
        verified = bool(raw.get('platformVerified'))
        if state == 'accepted' and not verified:
            state = 'unknown'
        return {
            'receiptId': str(raw.get('receiptId') or raw.get('id') or ''),
            'state': state,
            'platformVerified': verified if state == 'accepted' else False,
            'message': str(raw.get('message') or '')[:400],
            'mode': str(raw.get('mode') or 'external')[:20],
        }


fake_adapter = FakeChannelAdapter()
