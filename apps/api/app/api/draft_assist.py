"""Optional, explicitly enabled copy suggestions. Never publish or send store records."""
import os
import re
from threading import BoundedSemaphore
from typing import Literal

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agents.adapter import parse_model_json
from app.auth import identity
from app.db import Session
from app.services import publishing, promo_studio, marketing_content
from app.services.booking import fail

router = APIRouter(prefix='/draft-assist', tags=['栖屿文案草稿'])
_LIMIT = BoundedSemaphore(2)
CHANNELS = {'dy': '抖音', 'wx': '视频号', 'xhs': '小红书', 'moment': '朋友圈'}


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    service: str = Field(min_length=1, max_length=180)
    channel: Literal['dy', 'wx', 'xhs', 'moment']


class Intro(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=20)
    opening: str = Field(min_length=5, max_length=85)


def _enabled():
    return (os.getenv('QIYU_DRAFT_ASSIST') == 'true' and os.getenv('MODEL_MODE') == 'live'
            and all(os.getenv(k) for k in ('MODEL_NAME', 'MODEL_BASE_URL', 'MODEL_API_KEY')))


@router.get('/availability')
def availability(actor=Depends(identity)):
    with Session() as s:
        publishing.authorize(s, actor, write=True)
    return {'enabled': _enabled()}


def _suggest(channel: str, topic: str) -> Intro:
    # Only fixed choices leave the process, never user text or database identifiers.
    prompt = (
        f'给{CHANNELS[channel]}写一条{topic}生活美容日常文案。'
        '只返回JSON，title不超过20字，opening为一句5至85字的生活场景引言。'
        '仅中文和标点，不要店名、人名、数字、价格、具体时间、折扣、疗效承诺或联系方式。'
    )
    with httpx.Client(timeout=10, trust_env=False) as client:
        result = client.post(
            os.environ['MODEL_BASE_URL'].rstrip('/') + '/chat/completions',
            headers={'Authorization': 'Bearer ' + os.environ['MODEL_API_KEY']},
            json={'model': os.environ['MODEL_NAME'], 'temperature': 0.65,
                  'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': 250})
        result.raise_for_status()
        value = result.json()['choices'][0]['message']['content']
        return Intro.model_validate(parse_model_json(value))


@router.post('')
def suggest(body: DraftRequest, actor=Depends(identity)):
    items = promo_studio.offers_for(actor, body.service)
    if not items:
        fail('NOT_FOUND', '请重新选择本店在售项目', 404)
    if not _enabled():
        fail('DRAFT_DISABLED', '未启用模型文案，可使用本地模板', 409)
    if not _LIMIT.acquire(blocking=False):
        fail('DRAFT_BUSY', '正在起草其他文案，请稍后重试', 429)
    item = items[0]
    topic = next((t for t in ('眼周', '补水', '面部') if t in item.name), '到店体验')
    try:
        intro = _suggest(body.channel, topic)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, ValidationError):
        fail('DRAFT_UNAVAILABLE', '暂时无法生成新文案，已保留本地模板', 502)
    finally:
        _LIMIT.release()
    text = intro.title + intro.opening
    if (not re.fullmatch(r'[\u4e00-\u9fff，。！？、；：“”《》「」… ]+', text)
            or re.search('疗效|医疗|治疗|治愈|根治|永久|去皱|祛斑|折扣|优惠|免费|限时|保证|立刻|马上见效|诊断|微信|手机号|元|分[钟鐘]', text)):
        fail('DRAFT_REVIEW', '引言包含未核实信息，请改用原稿或重试', 422)
    if promo_studio.offers_for(actor, body.service) != items:
        fail('STALE', '项目已更新，请重新选取', 409)
    caption = (f'{intro.opening}\n{item.storeName}的{item.name}，约 {item.minutes} 分钟，'
               f'门店价 {item.price} 元。\n到店前可先咨询可约时间。\n含人工智能生成内容')
    if not marketing_content.precheck(intro.title, caption)['ok']:
        fail('DRAFT_REVIEW', '文案未通过核对，请改用原稿或重试', 422)
    return {'title': intro.title, 'caption': caption}

