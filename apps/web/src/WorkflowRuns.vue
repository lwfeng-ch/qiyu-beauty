<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import { api, newKey } from './api'
import { actions, nodeNames, fieldNames, intents, type FlowNode, type NodeKind } from './WorkflowGraph.vue'

type Step = { nodeId: string; label: string; type: NodeKind; field: string; op: string; expected: unknown; actual: unknown; outcome: string }
type Run = {
  id: string; workflowVersion: number; createdAt: string; steps: Step[]
  pendingActions: { nodeId: string; agentName: string; action: string }[]
  outputs: { nodeId: string; text: string }[]
}
const props = defineProps<{ workflow: { id: string; publishedVersion: number | null; status: string; nodes: FlowNode[] }; token: string; canRun: boolean }>()
const outcomes: Record<string,string> = { started:'开始', passed:'符合', failed:'不符合', pending_confirmation:'待人工确认', replied:'已生成回复' }
const records = ref<Run[]>([]), current = ref<Run>(), loading = ref(false), error = ref('')
const raw = ref(''), useCode = ref(false)
const inputs = ref<{ field: string; value: string }[]>([])
watch(() => props.workflow, w => {
  const values = new Map<string,string>()
  for (const n of w.nodes) {
    if (n.type === 'condition' && n.config?.field) values.set(String(n.config.field), String(n.config.value ?? ''))
  }
  inputs.value = Array.from(values, ([field, value]) => ({ field, value }))
  useCode.value = false
}, { immediate: true })

const payload = computed(() => {
  const data = Object.create(null)
  for (const item of inputs.value) {
    const keys = item.field.split('.')
    const last = keys.pop()!
    let obj = data
    for (const key of keys) {
      if (!obj[key] || typeof obj[key] !== 'object') obj[key] = Object.create(null)
      obj = obj[key]
    }
    obj[last] = item.value
  }
  return data
})
function toggleCode() {
  if (!useCode.value) raw.value = JSON.stringify(payload.value, null, 2)
  useCode.value = !useCode.value
}
const path = '/workflows/' + props.workflow.id + '/runs'
async function run() {
  loading.value = true
  error.value = ''
  try {
    const input = useCode.value ? JSON.parse(raw.value) : payload.value
    if (!input || Array.isArray(input) || typeof input !== 'object') throw new Error('请填写有效的输入对象')
    const result = await api(props.token, path, { input, requestKey: newKey('run') })
    current.value = result
    records.value.unshift(result)
  } catch (e) {
    error.value = e instanceof SyntaxError ? '请检查输入 JSON 的格式' : (e as Error).message
  } finally { loading.value = false }
}
onMounted(async () => {
  loading.value = true
  try {
    records.value = await api(props.token,path)
    current.value = records.value[0]
  } catch (e) { error.value = (e as Error).message }
  finally { loading.value = false }
})
</script>

<template>
  <div class="studio-block studio-stack">
    <div class="studio-head">
      <h2>工作流演练</h2>
      <span class="studio-tag">{{ workflow.publishedVersion ? '已发布 v'+workflow.publishedVersion : '尚未发布' }}</span>
    </div>
    <template v-if="canRun && workflow.publishedVersion">
      <p class="studio-muted">仅演练最近发布的版本，回复不会发送，动作不会执行。{{ workflow.status==='draft' ? '下方字段来自草稿，可能与已发布版本不同。' : '' }}</p>
      <label v-if="useCode">运行输入 JSON<textarea v-model="raw" class="studio-code" spellcheck="false"></textarea></label>
      <div v-else-if="inputs.length" class="studio-fields">
        <label v-for="item in inputs" :key="item.field">{{ fieldNames[item.field] || item.field }}
          <select v-if="item.field==='intent' && Object.hasOwn(intents,item.value)" v-model="item.value">
            <option v-for="(title,key) in intents" :key="key" :value="key">{{ title }}</option>
            <option value="">自定义</option>
          </select>
          <input v-else v-model="item.value" placeholder="填写演练值">
        </label>
      </div>
      <div class="studio-row"><button class="studio-btn" :disabled="loading" @click="run">运行工作流</button><button class="studio-link" @click="toggleCode">{{ useCode ? '返回表单' : '高级输入 JSON' }}</button></div>
    </template>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <label v-if="records.length">运行记录 · {{ records.length }} 次
      <select v-model="current">
        <option v-for="r in records" :key="r.id" :value="r">{{ r.createdAt?.slice(0,19).replace('T',' ') }} · v{{ r.workflowVersion }} · {{ r.steps.length }} 步</option>
      </select>
    </label>
    <p v-else class="studio-muted">暂无运行记录。发布后可查看每一步的判断与回复。</p>
    <div v-if="current" class="studio-stack studio-cut">
      <div class="studio-head"><h3>运行轨迹 · v{{ current.workflowVersion }}</h3><span class="studio-tag warm">{{ current.pendingActions.length }} 项待人工确认</span></div>
      <ol>
        <li v-for="(s,i) in current.steps" :key="s.nodeId">
          <span>{{ i + 1 }}</span>
          <div>
            <div class="studio-row"><b>{{ s.label || nodeNames[s.type] }}</b><span class="studio-tag" :class="{live:s.outcome==='passed'}">{{ outcomes[s.outcome] || s.outcome }}</span></div>
            <p v-if="s.type==='condition'" class="studio-muted">{{ fieldNames[s.field] || s.field }}{{ s.op==='eq' ? '等于' : '包含' }}「{{ s.expected }}」，本次为「{{ s.actual ?? '未提供' }}」</p>
            <p v-for="a in current.pendingActions.filter(a=>a.nodeId===s.nodeId)" :key="a.nodeId">{{ a.agentName }} · {{ actions[a.action] || a.action }}</p>
            <p v-for="r in current.outputs.filter(r=>r.nodeId===s.nodeId)" :key="r.nodeId">{{ r.text }}</p>
          </div>
        </li>
      </ol>
      <small>运行编号 {{ current.id }}</small>
    </div>
  </div>
</template>
<style scoped>
ol { list-style: none; padding: 0; margin: 0 }
li { display: flex; align-items: start; gap: 13px; position: relative; font-size: 13px }
li:not(:last-child) { padding-bottom: 19px }
li:not(:last-child)::before { content: ''; position: absolute; inset: 26px auto 0 13px; border-left: 1px solid #dacbd4 }
li > span { flex: none; width: 26px; height: 26px; text-align: center; line-height: 26px; background: var(--ink); color: white; border-radius: 50% }
li p { margin-top: 4px }
</style>
