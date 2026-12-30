<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api, newKey, fen } from './api'

const props = defineProps<{ token: string; canManage: boolean; canView: boolean }>()
const loading = ref(false), error = ref(''), notice = ref('')
const ws = ref<any>(null), contents = ref<any[]>([]), assets = ref<any[]>([]), records = ref<any[]>([])
const contentForm = ref({ template: 'service_intro', channel: 'xiaohongshu', serviceId: '', title: '', body: '' })
const precheckForm = ref({ title: '', body: '', channel: 'xiaohongshu' })
const precheckResult = ref<any>(null)
const assetForm = ref({ kind: 'image', title: '', path: '', tags: '', serviceId: '', text: '' })
const recordForm = ref({ contentId: '', platform: 'xiaohongshu', publishedAt: '', link: '', note: '' })
const approvedContents = computed(() => contents.value.filter((x: any) => x.status === 'approved'))
const channelLabels: Record<string, string> = { douyin: '抖音', xiaohongshu: '小红书', wechat: '公众号', moment: '朋友圈' }
const templateLabels: Record<string, string> = { service_intro: '项目种草', care_reminder: '护理提醒', winback: '流失唤醒', festival: '节日' }

async function load() {
  loading.value = true; error.value = ''
  try {
    const [w, c, a, r] = await Promise.all([
      api(props.token, '/workspace'), api(props.token, '/marketing/contents'),
      api(props.token, '/marketing/assets'), api(props.token, '/marketing/publish-records'),
    ])
    ws.value = w; contents.value = c; assets.value = a; records.value = r
    if (!contentForm.value.serviceId) contentForm.value.serviceId = w.options?.services?.[0]?.id || ''
    if (!recordForm.value.contentId) recordForm.value.contentId = approvedContents.value[0]?.id || ''
  } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function act(fn: () => Promise<void>) {
  error.value = ''; notice.value = ''; loading.value = true
  try { await fn() } catch (e: any) { error.value = e.message } finally { loading.value = false }
}

async function createContent() { await act(async () => {
  const f = contentForm.value
  await api(props.token, '/marketing/contents', { template: f.template, channel: f.channel, serviceId: f.serviceId || null, title: f.title || null, body: f.body || null, requestKey: newKey('mk') })
  notice.value = '内容草稿已生成（规则模板，未调用模型）'; contentForm.value.title = ''; contentForm.value.body = ''; await load()
}) }

async function contentAction(id: string, action: 'approve' | 'archive') { await act(async () => {
  await api(props.token, `/marketing/contents/${id}/${action}`, { note: action === 'approve' ? '内容可用' : '下架归档' })
  notice.value = action === 'approve' ? '内容已审批通过，可人工复制使用' : '内容已归档'; await load()
}) }

async function runPrecheck() { await act(async () => {
  precheckResult.value = await api(props.token, '/marketing/precheck', precheckForm.value)
}) }

async function createAsset() { await act(async () => {
  const f = assetForm.value
  const tags = f.tags.split(/[,，]/).map((x: string) => x.trim()).filter(Boolean)
  await api(props.token, '/marketing/assets', { kind: f.kind, title: f.title, path: f.path || null, tags, serviceId: f.serviceId || null, text: f.text || null, requestKey: newKey('ma') })
  notice.value = '素材已登记（只保存元数据与相对路径）'; assetForm.value.title = ''; assetForm.value.path = ''; assetForm.value.tags = ''; assetForm.value.text = ''; await load()
}) }

async function archiveAsset(id: string) { await act(async () => {
  await api(props.token, `/marketing/assets/${id}/archive`, { note: '归档' })
  notice.value = '素材已归档'; await load()
}) }

async function createRecord() { await act(async () => {
  const f = recordForm.value
  await api(props.token, '/marketing/publish-records', { contentId: f.contentId || null, platform: f.platform, publishedAt: f.publishedAt || null, link: f.link || null, note: f.note, requestKey: newKey('pr') })
  notice.value = '人工发布记录已登记（仅登记事实，不外发）'; recordForm.value.link = ''; recordForm.value.note = ''; await load()
}) }

async function voidRecord(id: string) { await act(async () => {
  await api(props.token, `/marketing/publish-records/${id}/void`, { note: '登记有误', correction: '作废留痕' })
  notice.value = '发布记录已作废留痕'; await load()
}) }

onMounted(load)
</script>

<template>
  <div class="marketing-page">
    <div class="page-heading">
      <span class="eyebrow">P4 · 获客内容与发布</span>
      <h1>获客内容</h1>
      <p>内容草稿由规则模板生成、不调用模型；发布前本地核对旧品牌字面、绝对化用语与渠道长度；发布只登记人工发布事实，不自动外发。</p>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="result-note" role="status">{{ notice }}</p>

    <div class="panel block">
      <div class="panel-title"><h2>内容草稿</h2><span class="subtle">纯规则模板，不调用模型；审批后才可人工复制</span><button class="text-button" :disabled="loading" @click="load">刷新</button></div>
      <template v-if="canManage">
        <div class="form-grid">
          <label>模板<select v-model="contentForm.template"><option v-for="(label, key) in templateLabels" :key="key" :value="key">{{ label }}</option></select></label>
          <label>渠道<select v-model="contentForm.channel"><option v-for="(label, key) in channelLabels" :key="key" :value="key">{{ label }}</option></select></label>
          <label>服务项目<select v-model="contentForm.serviceId"><option value="">不指定</option><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }} · ¥{{ fen(s.priceFen) }}</option></select></label>
        </div>
        <label>标题（留空则使用模板生成）<input v-model="contentForm.title" maxlength="80"></label>
        <label>正文（留空则使用模板生成）<textarea v-model="contentForm.body" rows="3" maxlength="2000"></textarea></label>
        <button :disabled="loading" @click="createContent">生成内容草稿</button>
      </template>
      <p v-else class="subtle">当前身份只读。</p>
      <div class="table-wrap" style="margin-top:12px"><table>
        <thead><tr><th>编号</th><th>渠道 / 模板</th><th>标题 / 正文</th><th>状态</th><th>操作</th></tr></thead>
        <tbody><tr v-for="c in contents" :key="c.id">
          <td><code>{{ c.id }}</code></td><td>{{ channelLabels[c.channel] || c.channel }}<br><small>{{ templateLabels[c.template] || c.template }}</small></td>
          <td><b>{{ c.title }}</b><br><small>{{ c.body }}</small></td><td><span class="status-tag">{{ c.status }}</span></td>
          <td><template v-if="canManage"><button v-if="c.status === 'draft'" class="secondary" :disabled="loading" @click="contentAction(c.id, 'approve')">审批通过</button> <button v-if="c.status !== 'archived'" class="secondary" :disabled="loading" @click="contentAction(c.id, 'archive')">归档</button></template></td>
        </tr></tbody>
      </table></div>
      <p v-if="!contents.length" class="subtle">还没有内容草稿。</p>
    </div>

    <div class="two-col">
      <div class="panel block">
        <div class="panel-title"><h2>发布前核对</h2><span class="subtle">旧品牌 / 绝对化用语 / 渠道长度</span></div>
        <label>标题<input v-model="precheckForm.title" maxlength="200"></label>
        <label>正文<textarea v-model="precheckForm.body" rows="4" maxlength="2000"></textarea></label>
        <label>渠道<select v-model="precheckForm.channel"><option v-for="(label, key) in channelLabels" :key="key" :value="key">{{ label }}</option></select></label>
        <button :disabled="loading" @click="runPrecheck">开始核对</button>
        <template v-if="precheckResult">
          <p class="result-note">核对{{ precheckResult.ok ? '通过' : '未通过' }} · 标题 {{ precheckResult.lengths?.title }} 字 / 正文 {{ precheckResult.lengths?.body }} 字</p>
          <div v-if="!precheckResult.ok" class="error"><p v-for="(e, i) in precheckResult.errors" :key="i">{{ e.field }}：{{ e.message }}</p></div>
          <p v-for="(w, i) in precheckResult.warnings || []" :key="'w' + i" class="subtle">{{ w.message || w }}</p>
        </template>
      </div>
      <div class="panel block">
        <div class="panel-title"><h2>素材库</h2><span class="subtle">只存元数据与本地相对路径</span></div>
        <template v-if="canManage">
          <div class="form-grid">
            <label>类型<select v-model="assetForm.kind"><option value="image">图片</option><option value="copy">文案</option><option value="script">脚本</option><option value="template">模板</option></select></label>
            <label>关联项目<select v-model="assetForm.serviceId"><option value="">不关联</option><option v-for="s in ws?.options?.services || []" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
          </div>
          <label>标题<input v-model="assetForm.title" maxlength="80"></label>
          <label>相对路径<input v-model="assetForm.path" maxlength="200" placeholder="assets/demo.jpg，禁止绝对路径与 .."></label>
          <label>标签（逗号分隔）<input v-model="assetForm.tags" maxlength="200"></label>
          <label>文本内容<input v-model="assetForm.text" maxlength="1000"></label>
          <button :disabled="loading || !assetForm.title.trim()" @click="createAsset">登记素材</button>
        </template>
        <div class="table-wrap" style="margin-top:10px"><table>
          <thead><tr><th>标题</th><th>类型</th><th>路径 / 标签</th><th>操作</th></tr></thead>
          <tbody><tr v-for="a in assets" :key="a.id">
            <td><b>{{ a.title }}</b></td><td>{{ a.kind }}</td><td><small>{{ a.path || '—' }} · {{ (a.tags || []).join('、') || '无标签' }}</small></td>
            <td><button v-if="canManage && a.status === 'active'" class="secondary" :disabled="loading" @click="archiveAsset(a.id)">归档</button></td>
          </tr></tbody>
        </table></div>
        <p v-if="!assets.length" class="subtle">还没有素材。</p>
      </div>
    </div>

    <div class="panel block">
      <div class="panel-title"><h2>人工发布记录</h2><span class="subtle">仅登记人工在外部平台发布的事实，不自动外发</span></div>
      <template v-if="canManage">
        <div class="form-grid">
          <label>关联已审批内容<select v-model="recordForm.contentId"><option value="">不关联内容（手工发布）</option><option v-for="c in approvedContents" :key="c.id" :value="c.id">{{ c.title }} · {{ c.id }}</option></select></label>
          <label>发布平台<input v-model="recordForm.platform" maxlength="40" placeholder="例如：小红书 / 抖音"></label>
          <label>发布时间<input v-model="recordForm.publishedAt" maxlength="40" placeholder="例如：2026-12-30 12:00"></label>
        </div>
        <div class="form-grid">
          <label>发布链接<input v-model="recordForm.link" maxlength="300"></label>
          <label>备注<input v-model="recordForm.note" maxlength="300"></label>
          <div style="align-self:end"><button :disabled="loading || !recordForm.platform.trim()" @click="createRecord">登记发布记录</button></div>
        </div>
      </template>
      <div class="table-wrap"><table>
        <thead><tr><th>编号</th><th>内容</th><th>平台</th><th>发布时间</th><th>链接 / 备注</th><th>状态</th><th>操作</th></tr></thead>
        <tbody><tr v-for="r in records" :key="r.id">
          <td><code>{{ r.id }}</code></td><td>{{ r.contentId || '—' }}</td><td>{{ r.platform }}</td><td>{{ r.publishedAt || '—' }}</td><td><small>{{ r.link || '—' }} · {{ r.note || '' }}</small></td>
          <td><span class="status-tag">{{ r.status }}</span></td>
          <td><button v-if="canManage && r.status === 'recorded'" class="secondary" :disabled="loading" @click="voidRecord(r.id)">作废留痕</button></td>
        </tr></tbody>
      </table></div>
      <p v-if="!records.length" class="subtle">还没有发布记录。</p>
    </div>
  </div>
</template>

<style scoped>
.marketing-page{display:grid;gap:16px}.block{padding:18px}.two-col{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}.form-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 7px;border-bottom:1px solid #f0e9e5;vertical-align:top}th{color:var(--color-muted);font-size:12px;font-weight:600;white-space:nowrap}code{font-size:12px;color:#A8434F;background:#FBF0EE;padding:1px 5px;border-radius:5px}@media(max-width:950px){.two-col{grid-template-columns:1fr}.form-grid{grid-template-columns:1fr}}
</style>
