from app.services.channel_adapter import FakeChannelAdapter


def test_fake_channel_state_machine_is_idempotent_and_revocable():
    adapter = FakeChannelAdapter()
    grant = adapter.authorize('H1', 'mock')
    assert grant['state'] == 'authorized'
    first = adapter.submit('H1', 'mock', 'asset-hash', 1, 'request-1', {'title': '本机演示'})
    again = adapter.submit('H1', 'mock', 'asset-hash', 1, 'request-1', {'title': '本机演示'})
    assert first['receiptId'] == again['receiptId'] and again['deduped'] is True
    queried = adapter.query(first['receiptId'])
    assert queried['state'] == 'accepted' and queried['platformVerified'] is True
    revoked = adapter.revoke(first['receiptId'])
    assert revoked['state'] == 'revoked'
    assert adapter.query(first['receiptId'])['state'] == 'revoked'
    next_receipt = adapter.submit('H1', 'mock', 'asset-hash', 1, 'request-2', {'title': '再次提交'})
    assert next_receipt['state'] == 'submitted'


def test_normalize_receipt_does_not_promote_unverified_accepted():
    value = FakeChannelAdapter.normalize_receipt({'id': 'x', 'status': 'accepted', 'platformVerified': False})
    assert value['state'] == 'unknown'
    assert value['platformVerified'] is False


def test_fake_transition_supports_unknown_and_rejected_without_verification():
    adapter = FakeChannelAdapter()
    adapter.authorize('H1', 'mock')
    receipt = adapter.submit('H1', 'mock', 'asset-hash', 1, 'request-3', {'title': '演示'})
    unknown = adapter.transition(receipt['receiptId'], 'unknown')
    assert unknown['state'] == 'unknown' and unknown['platformVerified'] is False
    rejected = adapter.transition(receipt['receiptId'], 'rejected')
    assert rejected['state'] == 'rejected' and rejected['platformVerified'] is False
