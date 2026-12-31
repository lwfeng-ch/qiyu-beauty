from app.api import draft_assist
from conftest import auth, send


def test_reception_direct_request_and_reply(client):
    guest, manager = auth(client), auth(client, 'M1')
    result = send(client, guest, '转人工，我想问护理步骤')
    assert result['status'] == '待人工'
    tid = result['id']
    answer = client.post(f'/handoffs/{tid}/reply', headers=manager,
                         json={'text': '您好，请问想了解哪个项目？', 'clientId': 'reply', 'version': 0})
    assert answer.status_code == 200
    messages = client.get(f'/conversations/{tid}/messages', headers=guest).json()
    assert any('您好' in message['text'] for message in messages)
    assert send(client, guest, '眼周项目', result)['status'] == '人工处理中'


def test_copy_requires_separate_opt_in(client, monkeypatch):
    h = auth(client, 'M1')
    monkeypatch.delenv('QIYU_DRAFT_ASSIST', raising=False)
    assert client.get('/draft-assist/availability', headers=h).json() == {'enabled': False}
    body = {'service': '6', 'channel': 'dy'}
    assert client.post('/draft-assist', headers=h, json=body).status_code == 409
    assert client.post('/draft-assist', headers=auth(client), json=body).status_code == 403
    monkeypatch.setattr(draft_assist, '_enabled', lambda: True)
    monkeypatch.setattr(draft_assist, '_suggest', lambda *_: draft_assist.Intro(
        title='给自己一点时间', opening='今天也给自己留一点空闲吧。'))
    result = client.post('/draft-assist', headers=h, json=body)
    assert result.status_code == 200
    assert '298 元' in result.json()['caption']
    assert '人工智能生成' in result.json()['caption']
    result = client.post('/draft-assist', headers=h, json={**body, 'service': 'unknown'})
    assert result.status_code == 404
    monkeypatch.setattr(draft_assist, '_suggest', lambda *_: draft_assist.Intro(
        title='限时优惠', opening='保证立刻见效。'))
    assert client.post('/draft-assist', headers=h, json=body).status_code == 422



def test_sensitive_reception_skips_model(client, monkeypatch):
    def reject_external(*args, **kwargs):
        raise AssertionError('敏感对话不应发给模型')
    monkeypatch.setattr('app.main.run', reject_external)
    guest = auth(client)
    for text in ('怀孕了能做吗', '转人工', '联系店员', '有治疗作用吗'):
        assert send(client, guest, text)['human']

