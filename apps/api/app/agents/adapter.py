"""Only the model boundary is replaceable. Stub is deliberately limited."""
import json, os, re
from pathlib import Path
import httpx
from jsonschema import validate
ROOT=Path(__file__).resolve().parents[4]

def parse_model_json(raw):
    """Strip optional Markdown fences / surrounding text before JSON parsing."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('empty model content')
    value = raw.strip()
    if value.startswith('```'):
        value = re.sub(r'^```(?:json)?\s*', '', value, flags=re.I)
        value = re.sub(r'\s*```$', '', value)
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        start, end = value.find('{'), value.rfind('}')
        if start < 0 or end <= start:
            raise
        return json.loads(value[start:end + 1])

def model_content(text,schema):
    url=os.environ['MODEL_BASE_URL'].rstrip('/')+'/chat/completions'
    headers={'Authorization':'Bearer '+os.environ['MODEL_API_KEY']}
    payload={'model':os.environ['MODEL_NAME'],'messages':[{'role':'system','content':'提取本轮原文变化，不能推断身份、金额、授权或成功。仅输出 JSON，结构：'+json.dumps(schema,ensure_ascii=False)},{'role':'user','content':text}],'temperature':0}
    last=None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=60, trust_env=False) as client:
                res=client.post(url,headers=headers,json=payload)
                res.raise_for_status()
                return res.json()['choices'][0]['message']['content']
        except (httpx.TransportError, httpx.TimeoutException) as e:
            last=e
    raise last

def extract(text,role):
    manager=role=='manager'
    if re.search(r'H[23]|T2|跨店|其他店',text,re.I):
        return {'intent':'unsupported','changes':{},'flags':['unsupported_scope'] if manager else ['other_write_request']}
    stem='manager-intent' if manager else 'intent'
    schema=json.loads((ROOT/'contracts'/f'{stem}.schema.json').read_text(encoding='utf-8-sig'))
    if os.getenv('MODEL_MODE','stub')=='live':
        value=parse_model_json(model_content(text,schema))
    else:
        # Contract fixtures provide deterministic intent extraction for acceptance inputs.
        examples=json.loads((ROOT/'contracts'/f'{stem}.examples.json').read_text(encoding='utf-8-sig'))['examples']
        exact=next((x['output'] for x in examples if x['valid'] and x.get('input')==text),None)
        value=exact or rule(text,manager)
    validate(value,schema)
    # Text fields must have literal support in this turn; identifiers never come from the model.
    for key,val in value['changes'].items():
        if key.endswith('Text') and isinstance(val,str) and val not in text:
            raise ValueError('unsupported text span')
    return value

def rule(text,manager):
    c={}; flags=[]
    if manager and re.search(r'H[23]|T2|跨店|其他店',text,re.I):
        return {'intent':'unsupported','changes':{},'flags':['unsupported_scope']}
    changed=re.search(r'换成([^，。\s]+)',text)
    if manager and changed: c['customerText']=changed.group(1)
    for name in ('林知夏','陈曼婷','宋佳宁'):
        if name in text and manager: c['customerText']=name
    if manager and not c and ('她' in text or '刚才那位' in text): c['referenceText']='她' if '她' in text else '刚才那位'
    if '周五' in text: c['dateText']='周五'
    date=re.search(r'\d{4}-\d{2}-\d{2}',text)
    if date: c['dateText']=date.group()
    for name in ('苏棠','许静'):
        if name in text: c['staffText']=name
    for name in ('水光','补水','眼周','洗头'):
        if name in text: c['serviceText']=name; break
    times=re.findall(r'\d{1,2}:\d{2}|(?:晚上|下午)?[一二三四五六七八九十两]+点(?:半|二十)?',text)
    if times: c['arrivalText']=times[0]
    if not manager:
        if len(times)>1: c['leaveText']=times[1]
        if times and ('再走' in text or '离店' in text) and len(times)==1: c['leaveText']=c.pop('arrivalText')
        m=re.search(r'预算\s*(\d+)\s*元',text)
        if m: c['budgetFen']=int(m.group(1))*100
        if '不办卡' in text: c['allowCardSale']=False
        if '不用卡' in text: c['allowExistingCard']=False
    elif '用已有次卡' in text: c['existingCardText']='用已有次卡'
    if manager:
        intent='revise' if ('改' in text or '换成' in text or '推迟' in text) else 'draft_booking'
        if '余额' in text or '权益' in text or '剩' in text: intent='benefits'; c={k:v for k,v in c.items() if k in ('customerText','referenceText','serviceText')}
        if '取消任务' in text: intent='cancel_task'; c={}
        elif '确认' in text: intent='request_review'; c={}
        if intent in ('benefits','draft_booking') and not any(k in c for k in ('customerText','referenceText')): intent='clarify'; flags=['unclear_customer']
    else:
        intent='revise' if '改' in text or '再走' in text else 'match'
        if '余额' in text or '还剩' in text: intent='benefits'; c={}
        if '不用预约' in text or '只想了解' in text: flags=['no_booking']
        if '扣款' in text or '免费卡' in text: intent='unsupported'; c={}
    return {'intent':intent,'changes':c,'flags':flags}
