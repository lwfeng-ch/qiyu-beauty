<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from './api'
import UiIcon from './UiIcon.vue'

type Kind = 'morning' | 'handover'
type Scope = 'all' | 'home'
interface Request { question: string; kind: Kind; scope: Scope }
interface Totals {
  paidFen: number; refundedFen: number; netFen: number; previousFen: number; deltaFen: number
  scheduled: number; arrivals: number; cancelled: number; waiting: number
}
interface Brief {
  scope: Scope; kind: Kind; date: string; comparedTo: string; asOf: string
  complete: boolean; canCompareStores: boolean; future: boolean
  rows: (Totals & { id: string; name: string })[]
  totals: Totals | null; document: string; answer: string
}

const props = defineProps<{ token: string }>()
const brief = ref<Brief>()
const question = ref('')
const loading = ref(false)
const error = ref('')
const message = ref('')
const preview = ref(false)
let sequence = 0
let last: Request = { question: '', kind: 'morning', scope: 'all' }
const shortcuts = ['昨天哪家店净收下降最多？', '今天实收多少？', '给晚班出一份明天的候补交接单']
const title = computed(() => brief.value?.kind === 'handover' ? '交接单' : '早会简报')
const money = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
function amount(fen: number) { return '¥' + money.format(fen / 100) }
const scale = computed(() => {
  const values = brief.value?.rows.flatMap(row => brief.value?.future
    ? [row.scheduled, row.waiting] : [row.netFen, row.previousFen]) ?? []
  const min = Math.min(0, ...values)
  const span = Math.max(0, ...values) - min || 1
  return { zero: -min * 100 / span, span }
})
function bar(value: number) {
  const width = Math.abs(value) * 100 / scale.value.span
  return { width: width + '%', left: (scale.value.zero - (value < 0 ? width : 0)) + '%' }
}
function difference(row: Totals) {
  if (row.deltaFen === 0) return '持平'
  const sign = row.deltaFen > 0 ? '+' : '−'
  return sign + (row.previousFen > 0
    ? (Math.abs(row.deltaFen) * 100 / row.previousFen).toFixed(1) + '%'
    : amount(Math.abs(row.deltaFen)))
}

async function load(request: Request, action?: 'copy' | 'download' | 'print') {
  const current = ++sequence
  loading.value = true
  error.value = ''
  message.value = ''
  let checked = false
  try {
    const result: Brief = await api(props.token, '/business-brief', request)
    if (current !== sequence) return
    const previous = brief.value
    brief.value = result
    last = { ...request, scope: result.scope, kind: result.kind }
    checked = true
    if (!action) {
      preview.value = false
      return
    }
    // Reread grants and figures before a memo leaves this view.
    if (!previous || !result.complete || previous.date !== result.date || previous.scope !== result.scope ||
        JSON.stringify(previous.rows) !== JSON.stringify(result.rows)) {
      message.value = '门店范围或数据有变化，已刷新草稿，请核对后重新操作。'
      return
    }
    if (action === 'copy') {
      if (!navigator.clipboard) throw new Error('浏览器未开放剪贴板，请下载文档。')
      await navigator.clipboard.writeText(result.document)
      if (current === sequence) message.value = '已复制文档'
    } else if (action === 'download') {
      const link = document.createElement('a')
      link.href = URL.createObjectURL(new Blob(['\uFEFF', result.document], { type: 'text/plain;charset=utf-8' }))
      link.download = '栖屿-' + title.value + '-' + result.date + '.txt'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(link.href), 3000)
    } else {
      const frame = document.createElement('iframe')
      frame.style.cssText = 'position:fixed;bottom:0;right:0;border:0;width:1px;height:1px;opacity:0'
      frame.title = '打印' + title.value
      document.body.appendChild(frame)
      try {
        const page = frame.contentDocument!
        const memo = page.createElement('pre')
        memo.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;font:12pt/1.65 "Microsoft YaHei",sans-serif'
        memo.textContent = result.document
        page.title = '栖屿' + title.value
        page.body.appendChild(memo)
        frame.contentWindow!.print()
      } finally {
        frame.remove()
      }
    }
  } catch (e) {
    if (current !== sequence) return
    if (!checked) {
      brief.value = undefined
      preview.value = false
    }
    error.value = e instanceof Error ? e.message : '暂时无法生成简报，请重试。'
  } finally {
    if (current === sequence) loading.value = false
  }
}
function ask(text: string) {
  question.value = text
  void load({ question: text, kind: last.kind, scope: last.scope })
}
function choose(kind: Kind) {
  question.value = ''
  void load({ question: '', kind, scope: last.scope })
}
watch(() => props.token, () => {
  brief.value = undefined
  preview.value = false
  question.value = ''
  last = { question: '', kind: 'morning', scope: 'all' }
  void load(last)
}, { immediate: true })
onBeforeUnmount(() => { sequence++ })
</script>

<template>
  <section class="brief">
    <header class="brief-top">
      <div>
        <h1>经营简报</h1>
        <p>看清各店收支和预约，带着核对清单开早会。</p>
      </div>
      <div class="brief-switch">
        <button v-for="(label, k) in { morning: '早会简报', handover: '交接单' }" :key="k"
          :aria-pressed="brief?.kind === k" :disabled="loading" @click="choose(k)">{{ label }}</button>
      </div>
    </header>

    <div class="brief-ask panel">
      <form @submit.prevent="ask(question)">
        <input v-model.trim="question" aria-label="问经营情况" placeholder="问一问昨天的净收、今天的到店或明天的预约" maxlength="160" />
        <button :disabled="loading"><UiIcon name="search" :size="16"/>{{ loading ? '查询中' : '问经营' }}</button>
      </form>
      <div class="brief-tags">
        <button v-for="item in shortcuts" :key="item" :disabled="loading" @click="ask(item)">{{ item }}</button>
      </div>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <p v-else-if="brief" class="brief-answer" aria-live="polite">{{ brief.answer }}</p>
    </div>

    <template v-if="brief">
      <article class="panel brief-data">
        <div class="brief-line">
          <h2>{{ brief.date }}<small>{{ brief.rows.length }} 家门店</small></h2>
          <div class="brief-actions">
            <button v-if="brief.canCompareStores" class="secondary" :disabled="loading"
              @click="load({ ...last, question: last.question.replace('本店',''), scope: brief.scope === 'all' ? 'home' : 'all' })">
              {{ brief.scope === 'all' ? '只看本店' : '看授权门店' }}
            </button>
            <button class="secondary" :disabled="loading" @click="load(last)">刷新</button>
          </div>
        </div>
        <div v-if="brief.totals" class="brief-sums">
          <template v-if="!brief.future">
            <div><small>净收</small><strong>{{ amount(brief.totals.netFen) }}</strong></div>
            <div><small>较前一日</small><strong :class="{ up: brief.totals.deltaFen > 0, down: brief.totals.deltaFen < 0 }">{{ difference(brief.totals) }}</strong></div>
            <div><small>实收</small><strong>{{ amount(brief.totals.paidFen) }}</strong></div>
            <div><small>实退</small><strong>{{ amount(brief.totals.refundedFen) }}</strong></div>
          </template>
          <template v-else>
            <div><small>待服务预约</small><strong>{{ brief.totals.scheduled }} 单</strong></div>
            <div><small>候补待核对</small><strong>{{ brief.totals.waiting }} 条</strong></div>
          </template>
        </div>
        <div class="brief-line compare-title">
          <h3>{{ brief.future ? '预约与候补' : '门店净收' }}</h3>
          <div class="key">
            <span>{{ brief.future ? '待服务' : '当日净收' }}</span>
            <span>{{ brief.future ? '待核对候补' : '前日净收' }}</span>
          </div>
        </div>
        <div v-for="row in brief.rows" :key="row.id" class="store-compare">
          <div class="store-info">
            <b>{{ row.name }}</b>
            <span v-if="!brief.future" class="change" :class="{ up: row.deltaFen > 0, down: row.deltaFen < 0 }">{{ difference(row) }}</span>
            <p v-if="brief.future">已取消 {{ row.cancelled }} 单</p>
            <p v-else>待服务 {{ row.scheduled }} 单 · 候补 {{ row.waiting }} 条</p>
          </div>
          <div class="store-bars" :class="{ future: brief.future }">
            <div class="rail" aria-hidden="true">
              <i :style="bar(brief.future ? row.scheduled : row.netFen)"></i>
              <u v-if="scale.zero" :style="{ left: scale.zero + '%' }"></u>
            </div>
            <b><span class="visually-hidden">{{ brief.future ? '待服务' : '当日净收' }}</span>{{ brief.future ? row.scheduled + ' 单' : amount(row.netFen) }}</b>
            <div class="rail prior" aria-hidden="true">
              <i :style="bar(brief.future ? row.waiting : row.previousFen)"></i>
              <u v-if="scale.zero" :style="{ left: scale.zero + '%' }"></u>
            </div>
            <small><span class="visually-hidden">{{ brief.future ? '候补' : '前日净收' }}</span>{{ brief.future ? row.waiting + ' 条' : amount(row.previousFen) }}</small>
          </div>
          <div v-if="!brief.future" class="store-receipts">
            <p>实收 {{ amount(row.paidFen) }} · 实退 {{ amount(row.refundedFen) }}</p>
            <p>到店 {{ row.arrivals }} 单 · 取消 {{ row.cancelled }} 单</p>
          </div>
        </div>
        <p class="brief-notes">
          截至 {{ brief.asOf.slice(0,16).replace('T',' ') }}（上海时间）。
          <template v-if="!brief.future">账本实收减实退，与 {{ brief.comparedTo }} 全日比较。前日净收非正时显示差额。</template>
          预约按开始日统计，候补不占位。
        </p>
      </article>

      <article class="panel brief-doc">
        <div class="brief-line">
          <h2><UiIcon name="task" :size="18"/>{{ title }}<small>草稿</small></h2>
          <button :disabled="loading" :aria-expanded="preview" @click="preview = !preview">{{ preview ? '收起草稿' : '预览文档' }}</button>
        </div>
        <template v-if="preview">
          <pre>{{ brief.document }}</pre>
          <div class="brief-actions">
            <button :disabled="loading || !brief.complete" @click="load(last, 'copy')">复制文档</button>
            <button class="secondary" :disabled="loading || !brief.complete" @click="load(last, 'download')">下载文本</button>
            <button class="secondary" :disabled="loading || !brief.complete" @click="load(last, 'print')">打印 / 存为 PDF</button>
          </div>
          <p v-if="message" role="status">{{ message }}</p>
        </template>
      </article>
    </template>
  </section>
</template>

<style scoped>
.brief{display:grid;gap:18px;min-width:0;color:var(--color-text);font-variant-numeric:tabular-nums}
.brief>*{min-width:0}
.brief-top,.brief-line,.brief-actions,.brief-tags,.brief-switch,.brief h2{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
.brief-top,.brief-line{justify-content:space-between}
.brief h1,.brief h2,.brief p{margin:0}
.brief h2{font-size:17px}
.brief p,.brief small{font-size:13px;color:var(--color-muted);font-weight:400;line-height:1.75;overflow-wrap:anywhere}
.brief-switch{gap:3px;padding:4px;background:#f0eef2;border-radius:13px}
.brief-switch button,.brief-tags button{background:transparent;color:#534450;padding:8px 14px;box-shadow:none}
.brief-switch button[aria-pressed=true]{background:white;color:#8f3546;box-shadow:0 1px 5px #74354112}
.brief-ask,.brief-data,.brief-doc{padding:22px;border-radius:16px}
.brief-data{container:brief-card / inline-size}
.brief-ask form{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:9px}
.brief-ask input{width:100%;min-width:0;background:white;padding:12px}
.brief-tags{margin:12px 0;gap:6px}
.brief-tags button{background:#ffffffbb;padding:6px 10px;font-size:12px;border:1px solid #e8d9d4}
.brief-tags button:hover,.brief-switch button:hover{background:#fff;color:#863947}
.brief p.brief-answer{font-size:16px;color:#693638;font-weight:600}
.brief-sums{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:10px;margin:20px 0}
.brief-sums>div{padding:15px 19px;background:#f7f7f9;border-radius:13px}
.brief-sums strong{display:block;font:600 clamp(22px,2.8cqw,30px)/1.45 var(--qiyu-font-num);overflow-wrap:anywhere}
.brief-sums div:first-child{background:radial-gradient(ellipse at 100% 130%,#87415c,transparent 78%),#352330;color:white}
.brief-sums div:first-child small{color:#eddee5}
.brief .up{color:#286854}
.brief .down{color:#923b51}
.compare-title{padding:5px 0 13px}
.key,.key span{display:flex;align-items:center;gap:7px}
.key{gap:16px;font-size:12px;color:#665e68}
.key span:before{content:'';width:11px;height:8px;border-radius:3px;background:#923b51}
.key span+span:before{background:#8eafa4}
.store-compare{display:grid;grid-template-columns:minmax(170px,1fr) minmax(0,2.2fr) minmax(185px,1fr);gap:22px;align-items:center;padding:18px 0;border-top:1px solid #edebef;overflow-wrap:anywhere}
.store-info b{font-size:15px}
.change{font-size:13px;font-weight:600;margin-left:9px}
.store-bars{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 14px;align-items:center;text-align:right}
.store-bars.future{grid-column:2/-1}
.store-bars b{color:#352330;font-size:16px}
.rail{position:relative;height:10px;background:#f3f2f5;border-radius:5px}
.rail i,.rail u{position:absolute;top:0;height:100%;border-radius:inherit}
.rail i{background:#923b51}
.rail.prior i{background:#8eafa4}
.rail u{width:1px;background:#807581;top:-3px;height:16px}
.store-receipts{text-align:right}
.visually-hidden{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.brief .brief-notes{border-top:1px solid #edebef;padding-top:15px}
.brief-actions button,.brief-line button{font-size:13px;padding:8px 12px}
.brief p.brief-notes{font-size:12px}
.brief-doc pre{font:14px/1.9 var(--qiyu-font-sans);white-space:pre-wrap;overflow-wrap:anywhere;background:#faf8f6;padding:18px;border-radius:10px}
@container brief-card (max-width:710px){
  .store-compare{grid-template-columns:minmax(0,1fr);gap:10px;padding:16px 0}
  .store-bars.future{grid-column:auto}
  .store-receipts,.store-info{display:flex;align-items:center;flex-wrap:wrap;gap:4px 8px;text-align:left}
  .store-info p{margin-left:auto}
  .store-receipts p,.store-info p{font-size:12px}
  .change{margin-left:0}
  .brief-sums>div{padding:12px}
}
@media(max-width:700px){
  .brief-ask,.brief-data,.brief-doc{padding:15px}
  .brief-sums{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
  .brief-ask form button{padding:10px}
  .brief-ask input{font-size:14px}
}
</style>

