"""Local campaign previews. Only the existing, explicit upload flow persists assets."""
from base64 import b64encode
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageDraw, ImageFont, ImageOps
from sqlalchemy import select

from app.db import Session
from app.db.models import Service, Store
from app.services import marketing_content, publishing
from app.services.booking import fail

_VISUAL = Path(__file__).resolve().parents[3] / 'web/src/assets/qiyu-login-visual.webp'
_RENDERERS = BoundedSemaphore(2)
_CREAM = '#FFF7ED'
_WINE = '#852F42'
_INK = '#3B2724'


@dataclass(frozen=True)
class Offer:
    id: str
    storeName: str
    name: str
    priceFen: int
    minutes: int

    @property
    def price(self) -> str:
        yuan, cents = divmod(self.priceFen, 100)
        return f'{yuan}.{cents:02d}' if cents else str(yuan)


def _offer(store_name: str, row: Service) -> Offer | None:
    data = row.data or {}
    label = data.get('name')
    price, minutes = data.get('priceFen'), data.get('minutes')
    if (data.get('active') is not True or not isinstance(label, str) or not label.strip()
            or type(price) is not int or price < 0 or type(minutes) is not int or minutes <= 0):
        return None
    return Offer(row.id, store_name, label.strip(), price, minutes)


def offers_for(actor, service_id=None) -> list[Offer]:
    with Session() as session:
        publishing.authorize(session, actor, write=True)
        name = session.get(Store, actor.store).data.get('name')
        if not isinstance(name, str) or not name.strip():
            fail('MISSING_STORE_NAME', '请先完善门店名称', 422)
        query = select(Service).where(Service.store == actor.store)
        if service_id is not None:
            query = query.where(Service.id == service_id)
        rows = session.scalars(query.order_by(Service.id))
        return [offer for row in rows if (offer := _offer(name.strip(), row))]


def catalog(actor) -> list[dict]:
    return [asdict(item) for item in offers_for(actor)]


def copy_for(item: Offer, theme: str) -> dict:
    heading = '给自己一点时间' if theme == 'relax' else '初次到店指南'
    facts = f'{item.storeName}的{item.name}，约 {item.minutes} 分钟，门店价 {item.price} 元。'
    opener = '把一段空闲留给自己。' if theme == 'relax' else '初次到店？先看看时间和预算是否合适。'
    versions = {
        'dy': f'{opener}\n{facts}\n想了解项目步骤或可约时间？欢迎在店内咨询。\n#栖屿 #护理日常',
        'wx': f'{facts}\n{opener} 出发前可以先向门店了解护理步骤，再确定到店时间。',
        'xhs': f'{opener}\n\n项目  {item.name}\n时长  约 {item.minutes} 分钟\n门店价  {item.price} 元\n'
               f'门店  {item.storeName}\n\n预约前，别忘了问清服务包含哪些环节。#到店指南',
        'moment': f'{opener} {facts} 如果你也在安排这周的护理时间，可以先问问门店有哪些空档。',
    }
    title = item.name if len(item.name) <= 20 else heading
    for caption in versions.values():
        check = marketing_content.precheck(title, caption)
        if not check['ok']:
            fail('CONTENT_PRECHECK', marketing_content.error_text(check['errors']), 422)
        if len(caption) > 1000:
            fail('CONTENT_TOO_LONG', '项目资料过长，请精简后再制作', 422)
    return {'heading': heading, 'title': title, 'captions': versions}


def _font(size: int, bold=False) -> ImageFont.FreeTypeFont:
    fonts = [
        'C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/System/Library/Fonts/PingFang.ttc',
    ]
    for filename in fonts:
        if Path(filename).is_file():
            return ImageFont.truetype(filename, size)
    raise OSError('Chinese font unavailable')


def _line(draw, text, y, size, color, bold=False):
    font = _font(size, bold)
    length = draw.textlength(text, font=font)
    if length > 616:
        adjusted = int(616 * size / length)
        if adjusted < 22:
            fail('PROMO_LAYOUT', '项目或门店名称过长，请精简后再制作图片', 422)
        font = _font(adjusted, bold)
    draw.text((52, y), text, anchor='lm', fill=color, font=font)


def _card(photo: Image.Image, item: Offer, heading: str, scene: int = 0) -> bytes:
    """Poster uses 3:4. Three 9:16 cards form the silent short."""
    height = 1280 if scene else 960
    photo_height = 790 if scene else 526
    card = Image.new('RGB', (720, height), _CREAM)
    crop_y = (0.83, 0.07, 0.97, 0.54)[scene]
    card.paste(ImageOps.fit(photo, (720, photo_height), centering=(0.5, crop_y)))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((42, 42, 237, 102), 30, fill=_CREAM)
    draw.text((139, 71), '栖屿   QIYU', anchor='mm', fill=_WINE, font=_font(26, True))
    # The bundled brand still is synthetic. Keep the disclosure on each exported frame.
    draw.rounded_rectangle((442, photo_height - 57, 704, photo_height - 15), 18, fill=_INK)
    draw.text((573, photo_height - 36), '背景图由人工智能生成', anchor='mm', fill=_CREAM, font=_font(21))
    if scene:
        for index in range(3):
            x = 548 + index * 42
            draw.rounded_rectangle((x, 70, x + 32, 76), 3,
                                   fill=_CREAM if index == scene - 1 else '#9F7A66')
    label, title, detail = (
        (heading, item.name, f'约 {item.minutes} 分钟     /     门店价 {item.price} 元'),
        ('栖屿护理时光', heading, item.name),
        ('项目与门店价', item.name, f'约 {item.minutes} 分钟     /     {item.price} 元'),
        ('准备到店', '先问问可约时间', '确认护理步骤，再安排到店'),
    )[scene]
    offset = photo_height + (20 if scene else 0)
    _line(draw, label, offset + 68, 28, _WINE, True)
    _line(draw, title, offset + 156, 60, _INK, True)
    _line(draw, detail, offset + 243, 36, _WINE)
    draw.line((52, offset + 307, 668, offset + 307), fill='#DCBCAC', width=2)
    _line(draw, item.storeName, offset + 364, 28, _INK)
    buf = BytesIO()
    card.save(buf, 'PNG')
    return buf.getvalue()


def _short(photo: Image.Image, item: Offer, heading: str) -> bytes:
    images = b''.join(_card(photo, item, heading, index) for index in (1, 2, 3))
    with TemporaryDirectory(prefix='qiyu-promo-') as folder:
        path = Path(folder) / 'short.mp4'
        # Only generated PNG bytes pass through the pipe; no user text in the command.
        subprocess.run([
            get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-f', 'image2pipe',
            '-framerate', '1/5', '-c:v', 'png', '-i', 'pipe:0', '-an',
            '-vf', 'fps=24,fade=in:d=0.3,fade=out:st=14.6:d=0.4',
            '-t', '15', '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(path),
        ], input=images, capture_output=True, timeout=35, check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return path.read_bytes()


def generate(actor, service_id: str, theme: str, *, heading: str | None = None) -> dict:
    offers = offers_for(actor, service_id)
    if not offers:
        fail('UNAVAILABLE', '本店项目不可用，请检查在售状态、价格和时长', 404)
    item = offers[0]
    result = {**copy_for(item, theme), 'offer': asdict(item), 'mode': 'local-template',
              'poster': None, 'video': None, 'warning': ''}
    if heading is not None:
        if not heading.isprintable() or not 1 <= len(heading.strip()) <= 20:
            fail('PROMO_LAYOUT', '请填写不超过 20 字的单行海报标题', 422)
        checked = marketing_content.precheck(heading, result['captions']['moment'], 'moment')
        if not checked['ok']:
            fail('CONTENT_PRECHECK', marketing_content.error_text(checked['errors']), 422)
        result['heading'] = heading.strip()
    if not _RENDERERS.acquire(blocking=False):
        fail('STUDIO_BUSY', '制作中的任务较多，请稍后重试', 429)
    try:
        with Image.open(_VISUAL) as src:
            photo = src.convert('RGB')
        result['poster'] = b64encode(_card(photo, item, result['heading'])).decode('ascii')
        result['video'] = b64encode(_short(photo, item, result['heading'])).decode('ascii')
    except (OSError, subprocess.SubprocessError, RuntimeError):
        result['warning'] = ('短片未生成，请检查本机视频编码器或重试。' if result['poster']
                             else '图片和短片未生成，请检查本机中文字体和品牌素材。')
    finally:
        _RENDERERS.release()
    # The render takes seconds. Never hold a DB lock while encoding.
    if offers_for(actor, service_id) != offers:
        fail('PROMO_CHANGED', '门店或项目资料有变化，请重新制作')
    return result
