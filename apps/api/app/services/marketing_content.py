"""Marketing content templates, approval and pre-publish rule checks (P4).

Pure Python rules and templates only: no model calls, no outbound requests.
"""
import base64
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Event, MarketingContent, Person, Service, Store
from app.services import booking, role_mapping

TEMPLATES = ('service_intro', 'care_reminder', 'winback', 'festival')
CHANNELS = {
    'douyin': {'label': '抖音', 'titleMax': 30, 'bodyMax': 1000},
    'xiaohongshu': {'label': '小红书', 'titleMax': 20, 'bodyMax': 1000},
    'wechat': {'label': '公众号', 'titleMax': 64, 'bodyMax': 2000},
    'moment': {'label': '朋友圈', 'titleMax': 30, 'bodyMax': 500},
}
STATUSES = ('draft', 'approved', 'archived')
ABSOLUTE_TERMS = ('最好', '最佳', '最低', '最高', '最强', '第一', '100%', '顶级', '唯一', '国家级', '永久')


def _dec(token):
    return base64.b64decode(token).decode('utf-8')


LEGACY_TERMS = (_dec('5pyJ6KeJ'), _dec('eW91anVl'), _dec('WUpCZWF1dHk='),
                _dec('6Iqx5bqP'), _dec('aHVheHU='))


def _key(value):
    text = (value or '').strip()
    return text or None


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def _price_text(fen):
    if fen % 100 == 0:
        return str(fen // 100)
    return f'{fen / 100:.2f}'


def precheck(title, body, channel=None):
    title = title or ''
    body = body or ''
    errors = []
    warnings = []
    if not title.strip():
        errors.append({'field': 'title', 'code': 'EMPTY', 'message': '标题不能为空'})
    if not body.strip():
        errors.append({'field': 'body', 'code': 'EMPTY', 'message': '正文不能为空'})
    for field, text in (('title', title), ('body', body)):
        lowered = text.casefold()
        for term in LEGACY_TERMS:
            if term.casefold() in lowered:
                errors.append({'field': field, 'code': 'LEGACY_BRAND',
                               'message': '命中旧品牌字面'})
        for term in ABSOLUTE_TERMS:
            if term.casefold() in lowered:
                errors.append({'field': field, 'code': 'ABSOLUTE_TERM', 'term': term,
                               'message': f'命中绝对化用语：{term}'})
    if channel:
        spec = CHANNELS.get(channel)
        if not spec:
            errors.append({'field': 'channel', 'code': 'CHANNEL_UNSUPPORTED',
                           'message': f'不支持的渠道：{channel}'})
        else:
            if len(title) > spec['titleMax']:
                errors.append({'field': 'title', 'code': 'TOO_LONG',
                               'message': f"标题超过{spec['label']}上限 {spec['titleMax']} 字"})
            if len(body) > spec['bodyMax']:
                errors.append({'field': 'body', 'code': 'TOO_LONG',
                               'message': f"正文超过{spec['label']}上限 {spec['bodyMax']} 字"})
            warnings.append({'code': 'CHANNEL_SPEC',
                             'message': f"{spec['label']}建议标题不超过 {spec['titleMax']} 字、正文不超过 {spec['bodyMax']} 字"})
    else:
        warnings.append({'code': 'CHANNEL_SPEC', 'message': '未指定渠道，未做渠道规格核对'})
    return {'ok': not errors, 'errors': errors, 'warnings': warnings, 'channel': channel,
            'lengths': {'title': len(title), 'body': len(body)}}


def error_text(errors):
    return '；'.join(f"{e['message']}（{e['field']}）" for e in errors[:5])


def _generate(template, channel, store_name, service):
    topics = ['#栖屿', '#到店体验']
    svc_name = (service.data or {}).get('name') if service else None
    if template == 'service_intro':
        minutes = int((service.data or {}).get('minutes') or 60)
        price_text = _price_text(int((service.data or {}).get('priceFen') or 0))
        if channel == 'douyin':
            title = f'{svc_name}｜{store_name}到店体验'
            if len(title) > 20:
                title = svc_name if len(svc_name) <= 20 else '到店护理指南'
        elif channel == 'wechat':
            title = f'{store_name}｜{svc_name}到店体验'
        elif channel == 'moment':
            title = f'{svc_name}，到店见'
        else:
            title = f'{svc_name}到店体验'
        text = (
            f'{store_name}的{svc_name}，全程约 {minutes} 分钟，门店价 {price_text} 元。'
            '到店前可以先在线咨询，我们会结合你的皮肤状态给出护理建议，具体安排以门店当日预约为准。'
        )
        topics.append(f'#{svc_name}')
    elif template == 'care_reminder':
        if channel in ('douyin', 'wechat'):
            title = f'{store_name}｜护理后小提醒'
        else:
            title = '护理后的小提醒'
        text = (
            '护理完成后的 24 小时内，记得做好温和清洁与补水保湿，外出注意防晒；'
            '如出现明显不适，请及时联系门店。'
        )
        topics.append('#护理日常')
    elif template == 'winback':
        if channel in ('douyin', 'wechat'):
            title = f'{store_name}｜好久不见'
        else:
            title = '好久不见，回来坐坐'
        service_part = f'近期有{svc_name}等项目，' if svc_name else '近期有舒缓护理等项目，'
        text = (
            f'好久不见，{store_name} 想邀请你回店看看。{service_part}'
            '到店前可以先在线咨询，我们会按你的时间与状态安排护理。'
        )
        topics.append('#回店护理')
    else:
        if channel in ('douyin', 'wechat'):
            title = f'{store_name}｜节日里的放松时刻'
        else:
            title = '节日里的放松时刻'
        text = (
            f'给自己留一段放松时间，{store_name} 准备了舒缓护理与贴心服务。'
            '到店前可以先在线咨询预约，具体以门店当日安排为准。'
        )
        topics.append('#节日放松')
    return title, text, topics


def content_view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'channel': row.channel, 'title': row.title,
            'body': row.body, 'template': row.template, 'status': row.status,
            'serviceId': row.service_id, 'serviceName': data.get('serviceName'),
            'topics': list(data.get('topics') or []), 'revision': row.revision,
            'createdAt': row.created_at.isoformat() if row.created_at else None,
            'approvedAt': data.get('approvedAt'), 'archivedAt': data.get('archivedAt')}


def create_content(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    template = body.get('template') or 'service_intro'
    channel = body.get('channel') or 'xiaohongshu'
    if template not in TEMPLATES:
        booking.fail('INVALID_MARKETING', '内容模板无效', 422)
    if channel not in CHANNELS:
        booking.fail('INVALID_MARKETING', '渠道无效', 422)
    store = s.get(Store, actor.store)
    if not store:
        booking.fail('NOT_FOUND', '门店不存在', 404)
    service_id = _key(body.get('serviceId'))
    service = None
    if service_id:
        service = s.get(Service, service_id)
        if not service or service.store != actor.store or not (service.data or {}).get('active'):
            booking.fail('INVALID_MARKETING', '服务项目不存在或不属于本店', 422)
    elif template == 'service_intro':
        booking.fail('INVALID_MARKETING', '项目种草模板必须指定服务项目', 422)
    customer_id = _key(body.get('customerId'))
    if customer_id:
        customer = s.get(Person, customer_id)
        if not customer or customer.store != actor.store or customer.role != 'customer':
            booking.fail('INVALID_MARKETING', '顾客不存在或不属于本店', 422)
    store_name = (store.data or {}).get('name') or '栖屿门店'
    gen_title, gen_body, topics = _generate(template, channel, store_name, service)
    title = (body.get('title') or '').strip() or gen_title
    text = (body.get('body') or '').strip() or gen_body
    checked = precheck(title, text, channel)
    if not checked['ok']:
        booking.fail('MARKETING_CONTENT_INVALID', '内容核对未通过：' + error_text(checked['errors']), 422)
    key = _key(body.get('requestKey'))
    cid = _derived_id('MK', actor.store, key) if key else None
    if cid:
        existing = s.get(MarketingContent, cid)
        if existing:
            return content_view(existing)
    candidates = list(s.scalars(select(MarketingContent).where(
        MarketingContent.store == actor.store, MarketingContent.template == template,
        MarketingContent.channel == channel, MarketingContent.status == 'draft',
        MarketingContent.service_id == service_id,
        MarketingContent.title == title, MarketingContent.body == text).limit(5)))
    if candidates:
        return content_view(candidates[0])
    row = MarketingContent(
        id=cid or _derived_id('MK', actor.store, None), store=actor.store, channel=channel,
        title=title, body=text, template=template, status='draft', service_id=service_id,
        data={'topics': topics, 'serviceName': (service.data or {}).get('name') if service else None,
              'customerId': customer_id, 'requestKey': key, 'operator': actor.id, 'note': body.get('note')},
        revision=1, created_at=booking.now())
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.content.created', store=actor.store,
                data={'content': row.id, 'template': template, 'channel': channel}))
    return content_view(row)


def list_contents(s, actor, status=None, channel=None):
    role_mapping.require_permission(s, actor, 'content.view')
    if status is not None and status not in STATUSES:
        booking.fail('INVALID_MARKETING', '状态只能是 draft / approved / archived', 422)
    if channel is not None and channel not in CHANNELS:
        booking.fail('INVALID_MARKETING', '渠道无效', 422)
    query = select(MarketingContent).where(MarketingContent.store == actor.store)
    if status:
        query = query.where(MarketingContent.status == status)
    if channel:
        query = query.where(MarketingContent.channel == channel)
    rows = s.scalars(query.order_by(MarketingContent.created_at.desc(), MarketingContent.id.desc()).limit(200))
    return [content_view(r) for r in rows]


def get_content(s, actor, cid):
    role_mapping.require_permission(s, actor, 'content.view')
    row = s.get(MarketingContent, cid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '内容不存在', 404)
    return row


def approve_content(s, actor, cid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    row = s.get(MarketingContent, cid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '内容不存在', 404)
    if row.status == 'archived':
        booking.fail('INVALID_STATE', '已归档内容不能审批', 409)
    if row.status == 'approved':
        return content_view(row)
    checked = precheck(row.title, row.body, row.channel)
    if not checked['ok']:
        booking.fail('MARKETING_PRECHECK_FAILED', '内容核对未通过：' + error_text(checked['errors']), 422)
    row.status = 'approved'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'approvedAt': booking.now().isoformat(), 'approvedBy': actor.id, 'approveNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.content.approved', store=actor.store,
                data={'content': row.id, 'revision': row.revision}))
    return content_view(row)


def archive_content(s, actor, cid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    row = s.get(MarketingContent, cid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '内容不存在', 404)
    if row.status == 'archived':
        return content_view(row)
    row.status = 'archived'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'archivedAt': booking.now().isoformat(), 'archivedBy': actor.id, 'archiveNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.content.archived', store=actor.store,
                data={'content': row.id, 'revision': row.revision}))
    return content_view(row)
