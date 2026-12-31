<script setup lang="ts">
import { ref } from 'vue'
import { errorMessage, fen } from './api'

const props = defineProps<{ token: string }>()
const summary = ref<any>()
const preview = ref<any>()
const loading = ref(false)
const error = ref('')
const customerId = ref('C1')

async function request(path: string, options: RequestInit = {}) {
  const response = await fetch('/api' + path, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + props.token, ...(options.headers || {}) },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(errorMessage(data, '隐私数据暂时无法读取'))
  return data
}

async function load() {
  loading.value = true
  error.value = ''
  try { summary.value = await request('/privacy/summary') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '隐私数据暂时无法读取' }
  finally { loading.value = false }
}

async function exportPreview() {
  loading.value = true
  error.value = ''
  try { preview.value = await request('/privacy/export-preview/' + encodeURIComponent(customerId.value)) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '导出预览暂时无法生成' }
  finally { loading.value = false }
}

async function deletionPreview() {
  loading.value = true
  error.value = ''
  try {
    preview.value = await request('/privacy/deletion-preview', {
      method: 'POST',
      body: JSON.stringify({ customerId: customerId.value, confirmed: true }),
    })
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '删除影响预览暂时无法生成' }
  finally { loading.value = false }
}

void load()
</script>

<template>
  <section class="privacy-page" aria-label="隐私与数据治理">
    <header class="privacy-head">
      <div><span class="eyebrow">门店治理</span><h1>隐私与数据治理</h1><p>管理营销许可，查看数据导出和删除影响预览。所有动作只在本机生成预览，不执行外发或真实删除。</p></div>
      <button class="secondary" type="button" :disabled="loading" @click="load">{{ loading ? '读取中…' : '刷新汇总' }}</button>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section v-if="summary" class="privacy-stats" aria-label="隐私汇总">
      <article class="panel"><small>顾客</small><strong>{{ summary.customers }}</strong><span>本店虚构顾客</span></article>
      <article class="panel"><small>允许营销</small><strong>{{ summary.marketingAllowed }}</strong><span>已明确允许触达</span></article>
      <article class="panel"><small>拒绝营销</small><strong>{{ summary.marketingDenied }}</strong><span>已阻断推广任务</span></article>
      <article class="panel"><small>隐私事件</small><strong>{{ summary.privacyEvents }}</strong><span>站内审计记录</span></article>
    </section>
    <section class="panel privacy-actions">
      <div class="panel-title"><div><h2>数据操作预览</h2><p>财务凭证、已确认预约和已发布护理事实始终保留。</p></div><label>演示顾客<select v-model="customerId"><option value="C1">林知夏 · C1</option><option value="C2">周一然 · C2</option></select></label></div>
      <div class="action-row"><button type="button" :disabled="loading" @click="exportPreview">生成导出预览</button><button class="secondary" type="button" :disabled="loading" @click="deletionPreview">查看删除影响</button></div>
      <div v-if="preview" class="preview-box"><div class="preview-title"><b>{{ preview.previewOnly ? '仅预览' : '治理结果' }}</b><span>{{ preview.customer }}</span></div><p v-if="preview.message">{{ preview.message }}</p><p v-if="preview.fields">可导出字段：{{ preview.fields.join('、') }}</p><p v-if="preview.wouldRemove">拟影响草稿：{{ preview.wouldRemove.join('、') }}</p><p v-if="preview.preservedFacts">保留事实：{{ preview.preservedFacts.join('、') }}</p><small>数据模式 {{ preview.dataMode }} · 不执行真实删除 · 不外发</small></div>
    </section>
    <p class="privacy-note">营销许可默认谨慎处理。拒绝营销的顾客不会进入复购草稿和推广触达任务。</p>
  </section>
</template>

<style scoped>
.privacy-page{max-width:1180px;margin:0 auto;display:grid;gap:18px}.privacy-head{display:flex;justify-content:space-between;align-items:flex-end;gap:18px}.privacy-head h1{margin:8px 0;font-size:32px}.privacy-head p,.panel-title p,.privacy-note{margin:0;color:var(--color-muted);font-size:13px;line-height:1.7}.privacy-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.privacy-stats article{display:grid;gap:7px;padding:18px}.privacy-stats small,.privacy-stats span{color:var(--color-muted);font-size:12px}.privacy-stats strong{font-size:28px;color:var(--color-text)}.privacy-actions{padding:22px}.panel-title{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}.panel-title h2{margin:0 0 5px;font-size:18px}.panel-title label{display:grid;gap:5px;color:var(--color-muted);font-size:12px}.panel-title select{min-width:180px}.action-row{display:flex;gap:10px;margin-top:18px;flex-wrap:wrap}.preview-box{margin-top:18px;border:1px solid var(--elite-line,#e6dfe1);border-radius:12px;padding:16px;background:#fbf9fa;display:grid;gap:7px}.preview-title{display:flex;justify-content:space-between;color:var(--color-text)}.preview-box p{margin:0;font-size:13px;line-height:1.7}.preview-box small{color:var(--color-muted)}.error{color:#b54453}.privacy-note{padding:0 4px}@media(max-width:760px){.privacy-head{display:block}.privacy-head button{margin-top:12px}.privacy-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.panel-title{display:block}.panel-title label{margin-top:12px}.panel-title select{width:100%}}
</style>
