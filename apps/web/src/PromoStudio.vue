<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, fen } from './api'
import { promoBundle } from './promoBundle'
import UiIcon from './UiIcon.vue'
import cover from './assets/qiyu-login-visual.webp'

type Channel = 'dy' | 'wx' | 'xhs' | 'moment'
type Format = 'poster' | 'video'
type Offer = { id: string; storeName: string; name: string; minutes: number; priceFen: number }
type Generated = {
  offer: Offer; title: string; captions: Record<Channel, string>
  poster: string | null; video: string | null; warning: string
}
type Media = { file: File; url: string }
const props = defineProps<{ token: string; disabled: boolean }>()
const emit = defineEmits<{
  edit: [draft: { title: string; caption: string; channel: 'dy' | 'wx'; file: File; offer: Offer }]
  busy: [value: boolean]
}>()
const names: Record<Channel, string> = { dy: '抖音', wx: '视频号', xhs: '小红书', moment: '朋友圈' }
const offers = ref<Offer[]>([])
const serviceId = ref('')
const theme = ref('relax')
const offer = computed(() => offers.value.find(item => item.id === serviceId.value))
const editing = ref(true)
const themeName = computed(() => theme.value === 'relax' ? '给自己一点时间' : '初次到店指南')
const channel = ref<Channel>('dy')
const format = ref<Format>('poster')
const draft = ref<Generated | null>(null)
const assets = ref<Partial<Record<Format, Media>>>({})
const selected = computed(() => assets.value[format.value])
const assisted = ref<Partial<Record<Channel, { title: string; caption: string }>>>({})
const current = computed(() => assisted.value[channel.value] || (draft.value && {
  title: draft.value.title, caption: draft.value.captions[channel.value],
}))
const enabled = ref(false)
const error = ref('')
const notice = ref('')
const loading = ref(false)
const locked = computed(() => props.disabled || loading.value)
const prefix = '/publishing/studio'
let disposed = false

function reset() {
  editing.value = true
  for (const asset of Object.values(assets.value)) URL.revokeObjectURL(asset.url)
  assets.value = {}
  draft.value = null
  assisted.value = {}
  notice.value = error.value = ''
}

async function catalog() {
  offers.value = await api(props.token, prefix + '/catalog')
  if (!offers.value.some(offer => offer.id === serviceId.value)) {
    serviceId.value = offers.value[0]?.id || ''
  }
}

async function run(task: () => Promise<void>) {
  if (loading.value) return
  loading.value = true
  emit('busy', true)
  error.value = notice.value = ''
  try { await task() }
  catch (e) { error.value = e instanceof Error ? e.message : '制作失败，请重试' }
  finally {
    loading.value = false
    if (!disposed) emit('busy', false)
  }
}

function media(encoded: string, image: boolean): Media {
  const bytes = Uint8Array.from(atob(encoded), value => value.charCodeAt(0))
  const file = new File([bytes], image ? '栖屿护理海报.png' : '栖屿护理短片.mp4',
    { type: image ? 'image/png' : 'video/mp4' })
  return { file, url: URL.createObjectURL(file) }
}

function generate() {
  run(async () => {
    reset()
    const result: Generated = await api(props.token, prefix + '/generate', {
      serviceId: serviceId.value, theme: theme.value,
    })
    if (disposed) return
    draft.value = result
    if (result.poster) assets.value.poster = media(result.poster, true)
    if (result.video) assets.value.video = media(result.video, false)
    format.value = 'poster'
    editing.value = false
  })
}

async function checkFresh() {
  const original = draft.value?.offer
  try {
    await catalog()
  } catch (cause) {
    reset()
    offers.value = []
    serviceId.value = ''
    throw cause
  }
  if (disposed) return
  const latest = offers.value.find(item => item.id === original?.id)
  if (!original || !latest || latest.priceFen !== original.priceFen || latest.minutes !== original.minutes
    || latest.name !== original.name || latest.storeName !== original.storeName) {
    reset()
    throw new Error('项目资料有变化，请重新制作。')
  }
}

function enhance() {
  run(async () => {
    await checkFresh()
    if (disposed) return
    const key = channel.value
    assisted.value[key] = await api(props.token, '/draft-assist', { service: serviceId.value, channel: key })
  })
}

function sentToEditor() {
  run(async () => {
    await checkFresh()
    if (disposed || !draft.value || !selected.value || !current.value || (channel.value !== 'dy' && channel.value !== 'wx')) return
    emit('edit', { ...current.value, channel: channel.value, file: selected.value.file, offer: draft.value.offer })
  })
}

function copyText() {
  run(async () => {
    await checkFresh()
    if (disposed || !current.value) return
    try {
      await navigator.clipboard.writeText(current.value.title + '\n' + current.value.caption)
      notice.value = '标题和正文已复制'
    } catch {
      notice.value = '浏览器未开放剪贴板，请选择上方文字复制。'
    }
  })
}

function downloadAll() {
  run(async () => {
    await checkFresh()
    const item = draft.value
    const { poster, video } = assets.value
    if (disposed || !item || !poster || !video) return
    const textFor = (key: Channel) => {
      const revision = assisted.value[key]
      return (revision?.title ?? item.title) + '\n\n' + (revision?.caption ?? item.captions[key])
    }
    const info = item.offer
    const archive = await promoBundle(poster.file, video.file, {
      dy: textFor('dy'), wx: textFor('wx'), xhs: textFor('xhs'), moment: textFor('moment'),
    }, [info.storeName, info.name, info.minutes + ' 分钟', fen(info.priceFen) + ' 元'].join('　'))
    if (disposed || draft.value !== item) return
    const link = document.createElement('a')
    link.href = URL.createObjectURL(archive)
    link.download = '栖屿-四渠道推广资料.zip'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    notice.value = '已准备海报、短片和四份文案，尚未发布。'
  })
}

function download() {
  run(async () => {
    await checkFresh()
    if (disposed || !selected.value) return
    const link = document.createElement('a')
    link.download = selected.value.file.name
    link.href = selected.value.url
    link.click()
  })
}

onMounted(() => {
  run(catalog)
  api(props.token, '/draft-assist/availability')
    .then(result => { enabled.value = result.enabled === true })
    .catch(() => { enabled.value = false })
})
onBeforeUnmount(() => { disposed = true; reset(); emit('busy', false) })
</script>

<template>
  <article class="studio" :class="{'has-draft': draft, 'edit-open': editing}">
    <section class="studio-options">
      <div v-if="draft && !editing" class="summary">
        <div>
          <h2>{{ draft.offer.name }}</h2>
          <p>{{ themeName }}　{{ draft.offer.minutes }} 分钟　¥{{ fen(draft.offer.priceFen) }}</p>
        </div>
        <button class="outline" :disabled="locked" @click="editing=true">调整项目</button>
      </div>
      <form v-show="editing" @submit.prevent="generate">
        <div class="title-row">
          <h2>制作推广素材</h2>
          <button v-if="draft" class="as-link" :disabled="locked" type="button" @click="editing=false">收起</button>
        </div>
        <p class="lead">一次制作海报、15 秒竖屏短片和四版文案。</p>
        <div class="settings">
          <label>在售项目
            <select v-model="serviceId" :disabled="locked" @change="reset">
              <option v-for="item in offers" :key="item.id" :value="item.id">
                {{ item.name }}　{{ item.minutes }} 分钟　¥{{ fen(item.priceFen) }}
              </option>
            </select>
          </label>
          <label>推广主题
            <select v-model="theme" :disabled="locked" @change="reset">
              <option value="relax">给自己一点时间</option>
              <option value="intro">初次到店指南</option>
            </select>
          </label>
        </div>
        <div class="deliverables">
          <div>
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="3"/><path d="m4 16 4-4 4 4 4-5 4 5"/><circle cx="10" cy="8" r="1.3"/></svg>
            <span>海报<small>PNG　3∶4</small></span>
          </div>
          <div>
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="2" width="14" height="20" rx="3"/><path d="m10 9 5 3-5 3Z"/></svg>
            <span>无声短片<small>MP4　9∶16</small></span>
          </div>
          <div>
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h4"/></svg>
            <span>渠道文案<small>4 个平台</small></span>
          </div>
        </div>
        <button v-if="serviceId || loading" class="primary" :disabled="locked || !serviceId">
          <UiIcon name="spark" :size="18"/>
          {{ loading ? '准备中…' : draft ? '重新制作' : '一键制作' }}
        </button>
        <button v-else type="button" class="outline" @click="run(catalog)">刷新在售项目</button>
        <p v-if="!offers.length && !loading && !error">请先在门店资料中维护项目名称、价格、时长和在售状态。</p>
        <p v-else class="footnote">本地模板制作，可预览和下载，不会自动发布。</p>
      </form>
      <p v-if="error || draft?.warning" role="alert" class="studio-alert">{{ error || draft?.warning }}</p>
    </section>

    <section class="canvas" aria-label="素材预览">
      <div v-if="selected" class="canvas-nav">
        <button class="segment" :aria-pressed="format === 'poster'" :disabled="locked" @click="format='poster'">海报</button>
        <button class="segment" :aria-pressed="format === 'video'" :disabled="locked || !assets.video" @click="format='video'">短片 15 秒</button>
      </div>
      <div v-else class="preview-label">{{draft ? '制作示意图' : '海报示意图'}}</div>
      <div class="stage">
        <template v-if="selected">
          <img v-if="format === 'poster'" class="rendered" :src="selected.url" alt="项目推广海报">
          <video v-else class="rendered video" :src="selected.url" :poster="assets.poster?.url" aria-label="项目推广短片"
                 controls controlslist="nodownload" playsinline muted preload="metadata"/>
        </template>
        <div v-else class="mock">
          <div class="photo">
            <img :src="cover" alt="栖屿品牌静物样图">
            <span>栖屿　QIYU</span>
          </div>
          <div class="mock-body">
            <b>{{ themeName }}</b>
            <strong>{{ offer?.name || '栖屿护理时光' }}</strong>
            <div v-if="offer">约 {{ offer.minutes }} 分钟　 /　门店价 {{ fen(offer.priceFen) }} 元</div>
            <small>{{ offer?.storeName || '栖屿美业' }}</small>
          </div>
        </div>
      </div>
      <button v-if="selected" class="save-media" :disabled="locked" @click="download">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></svg>
        {{ format === 'poster' ? '下载 PNG 海报' : '下载 MP4 短片' }}
      </button>
      <p v-else class="canvas-note">背景图由人工智能生成，成品以制作结果为准</p>
    </section>

    <section v-if="draft && current" class="copy">
      <div class="title-row">
        <h3>渠道文案</h3>
        <button class="as-link" :disabled="locked" @click="copyText">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2"/></svg>
          复制文案
        </button>
      </div>
      <div class="channels">
        <button v-for="(label,key) in names" :key="key" class="segment" :disabled="locked"
          :aria-pressed="channel === key" @click="channel=key;notice=''">{{ label }}</button>
      </div>
      <div v-if="notice" role="status" class="copy-status">{{ notice }}</div>
      <h4>{{ current.title }}</h4>
      <p class="body">{{ current.caption }}</p>
      <button v-if="assets.poster && assets.video" class="bundle-download" :disabled="locked" @click="downloadAll">
          <UiIcon name="bag" :size="16"/>下载四渠道资料包
        </button>
        <div class="source">
        <small>{{ assisted[channel] ? '模型辅助文案，请核实' : '本地模板' }}</small>
        <button v-if="enabled && !assisted[channel]" class="as-link" :disabled="locked" @click="enhance">智能改写</button>
        <button v-if="assisted[channel]" class="as-link" :disabled="locked" @click="delete assisted[channel]">恢复模板</button>
      </div>
      <template v-if="channel === 'dy' || channel === 'wx'">
        <button class="primary" :disabled="locked || !selected" @click="sentToEditor">
          带入编辑与核对 <UiIcon name="arrow" :size="16"/>
        </button>
        <p class="handoff">所选{{ format === 'poster' ? '海报' : '短片' }}将保存到本机。核对后可导出资料包，再前往{{ names[channel] }}人工发布。</p>
      </template>
      <p v-else class="handoff">此渠道仅提供备稿。下载素材并复制文案后，请在{{ names[channel] }}核对发布。</p>
      <p class="handoff">发布前请核实门店价、素材授权和生成内容标识。</p>
    </section>
  </article>
</template>

<style scoped>
.studio .bundle-download{width:100%;background:#fff;color:#7b3147;border:1px solid #deced3;font-size:14px;min-height:42px;border-radius:11px;box-shadow:none;margin-top:12px}
.studio .bundle-download:hover{background:#faf4f6}
.studio{
  --studio-gap:clamp(22px,2.7vw,44px);
  --muted-ink:#6b6670;
  display:grid;
  grid-template-columns:minmax(0,1fr) minmax(0,1.02fr);
  grid-template-areas:"options art";
  align-items:center;
  border:1px solid var(--studio-rule);
  border-radius:19px;
  color:#231f22;
  background:#fff;
  overflow-wrap:anywhere;
  box-shadow:0 3px 9px #382a3403;
}
.studio.has-draft{grid-template-areas:"options art" "copy art";grid-template-rows:auto 1fr;align-items:start}
.studio .studio-options{grid-area:options;padding:var(--studio-gap)}
.studio.has-draft .studio-options{padding-bottom:0}
.studio .title-row,.studio .summary,.studio .source{display:flex;align-items:center;justify-content:space-between;gap:10px}
.studio h2{font-size:21px;line-height:1.5;letter-spacing:-.2px}
.studio h3{font-size:16px}
.studio h4{font-size:16px;line-height:1.55;margin:18px 0 4px}
.studio p{font-size:13px;line-height:1.65;color:var(--muted-ink);margin:6px 0 0}
.studio p.lead{font-size:14px;line-height:1.65}
.settings{display:grid;gap:19px;margin:29px 0}
.settings label{margin:0;min-width:0;display:grid;gap:8px;font-size:14px;color:#3b353e;font-weight:550}
.settings select{border-radius:9px;border:1px solid #dedce0;color:#231f22;padding:0 12px;background:#fff;height:45px;font-size:14px;font-weight:400;min-width:0;text-overflow:ellipsis}
.studio button{min-height:38px;font-size:14px;font-weight:550;line-height:1.4;box-shadow:none}
.studio button:disabled{opacity:.5;cursor:default}
.studio .primary{width:100%;min-height:46px;padding:12px 14px;background:var(--studio-berry);font-size:15px;color:white;border-radius:10px}
.studio .primary:hover{background:#7b3043}
.studio .outline,.studio .save-media{padding:8px 14px;background:white;border:1px solid #dedce0;color:#49444d;border-radius:9px;flex:none}
.studio .as-link{padding:4px 0;flex:none;color:var(--studio-berry);background:transparent;font-size:13px}
.studio .footnote{margin-top:12px;text-align:center;font-size:12px}
.deliverables{display:flex;gap:12px;justify-content:space-between;margin:6px 0 25px}
.deliverables div{display:flex;gap:8px;align-items:center;font-size:13px;font-weight:550}
.deliverables small{display:block;color:var(--muted-ink);font-weight:400;font-size:11.5px;margin-top:2px}
.deliverables svg{height:22px;width:22px;stroke:#8b6271;fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.studio .canvas{
  grid-area:art;align-self:stretch;display:flex;align-items:center;justify-content:center;gap:22px;
  min-width:0;padding:26px 20px;position:relative;overflow:hidden;
  border-radius:0 18px 18px 0;border-left:1px solid #e8e4e7;
  background:radial-gradient(ellipse at 84% 105%,#e5d6d3,transparent 69%),linear-gradient(130deg,#f4f1f1,#efebeb 66%,#dfd6d5);
  flex-direction:column;
}
.canvas .preview-label,.studio .canvas-note{font-size:12px;line-height:1.5;color:#685f67;margin:0}
.canvas .preview-label{font-weight:550;letter-spacing:1.5px}
.canvas .stage{width:min(77%,320px);display:grid;justify-items:center;align-items:center;min-width:0}
.canvas .mock,.canvas .rendered{width:100%;aspect-ratio:3/4;box-shadow:0 18px 33px -10px #4e2a3335,0 3px 8px #47263012;border-radius:5px;overflow:hidden;display:block}
.canvas .rendered.video{width:75%;aspect-ratio:9/16;background:#171416}
.canvas .mock{background:#fff7ed;container-type:inline-size;color:#3b2724}
.photo{position:relative;height:54.8%;isolation:isolate}
.photo img{width:100%;height:100%;object-fit:cover;object-position:center 83%;display:block}
.photo span{position:absolute;top:10%;left:6%;background:#fff7ed;color:#852f42;font-weight:700;font-size:3.65cqw;border-radius:30px;padding:1.3cqw 3.7cqw}
.mock-body{display:grid;gap:3cqw;padding:7cqw 7.2cqw 0;font-size:5cqw;color:#852f42;line-height:1.45}
.mock-body b{font-size:4cqw}
.mock-body strong{font-size:8.1cqw;color:#3b2724;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.mock-body small{border-top:1px solid #debfaa;padding-top:5cqw;margin-top:1.5cqw;color:#3b2724;font-size:3.8cqw}
.canvas-nav,.channels{display:flex;gap:3px;padding:4px;border-radius:11px;background:#f3f2f4}
.canvas-nav{background:#e4dfe0}
.studio .segment{color:#625b64;background:transparent;min-height:34px;padding:7px 15px;border-radius:8px;font-size:13px}
.studio .segment[aria-pressed=true]{background:#fff;color:#35272e;box-shadow:0 1px 4px #28172c17;font-weight:650}
.studio .save-media{min-height:42px;padding:10px 22px;border-color:#dfd5d8;color:#412e36}
.copy{grid-area:copy;margin:22px var(--studio-gap) 0;padding:15px 0 var(--studio-gap);border-top:1px solid var(--studio-rule)}
.channels{margin-top:9px}
.channels .segment{flex:1;padding:7px 2px}
.studio .body{white-space:pre-wrap;font-size:14px;color:#38333c;margin:6px 0 13px;line-height:1.8}
.studio .source{margin:0 0 18px}
.studio .source small{font-size:12px;color:var(--muted-ink)}
.studio .handoff{font-size:12px;line-height:1.65;margin-top:9px}
.studio .studio-alert{color:#92223e;background:#fff4f6;border-radius:9px;padding:9px 14px;margin-top:12px}
.studio .copy-status{color:#276445;font-size:13px;margin:12px 0}
@media(max-width:1160px){
  .studio{--studio-gap:24px}
  .deliverables svg{display:none}
}
@media(max-width:950px){
  .studio{grid-template-columns:minmax(0,1fr) minmax(0,1fr);--studio-gap:18px}
  .settings{margin:20px 0;gap:14px}
  .deliverables{gap:6px;margin-bottom:18px}
  .deliverables div{font-size:12.5px}
  .deliverables small{font-size:10px}
  .canvas .stage{width:min(93%,290px)}
  .studio .canvas{padding:20px 12px}
}
@media(max-width:800px){
  .studio,.studio.has-draft{grid-template-columns:minmax(0,1fr);grid-template-rows:auto;grid-template-areas:"options" "art" "copy";--studio-gap:20px}
  .studio .canvas{border:0;border-radius:12px;margin:0 var(--studio-gap) var(--studio-gap);gap:13px;padding:14px 12px}
  .studio.has-draft .canvas{margin-top:15px}
  .canvas .stage{width:min(74%,237px)}
  .studio h2{font-size:18px}
  .settings{margin:18px 0;gap:12px}
  .settings select{height:42px}
  .settings label{gap:5px;font-size:13px}
  .deliverables{display:none}
  .studio .copy{margin-top:0;padding-top:0;border:0}
  .studio .summary p {font-size:12px}
  .studio .outline{font-size:12px;padding:7px 10px}
  .studio .footnote{margin-top:8px}
  .studio .canvas-note{font-size:11px}
  .studio .lead{font-size:13px}
}
</style>
