<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import { api, newKey } from './api'
import UiIcon from './UiIcon.vue'
import StudioPanel from './StudioPanel.vue'
import WorkflowGraph, { actions, nodeNames, intents, fieldNames, type FlowNode, type Canvas, type NodeKind } from './WorkflowGraph.vue'
import WorkflowRuns from './WorkflowRuns.vue'

type Agent = { id: string; name: string; kind: string; status: string; actions: string[]; revision: number; systemPrompt?: string }
type Workflow = Canvas & { id: string; name: string; status: string; version: number; publishedVersion: number | null }
type Check = { valid: boolean; errors: { field: string; message: string }[]; warnings: { message: string }[] }

const props = defineProps<{ token: string; canManageAgent: boolean; canManageWorkflow: boolean }>()
const kinds: Record<string, string> = { reception: '接待', followup: '随访', reminder: '提醒', custom: '自定义' }
const statuses: Record<string, string> = { active: '已启用', disabled: '已停用', archived: '已归档', published: '已发布', draft: '草稿' }
const templates = [
  { name: '咨询分流', icon: 'chat', action: '', intent: 'book', reply: '请告诉我们您想预约的项目和到店时间。' },
  { name: '预约接待', icon: 'calendar', action: 'create_appointment_draft', intent: 'book', reply: '已收到预约意向，具体安排请以门店确认为准。' },
  { name: '护理随访', icon: 'heart', action: 'send_followup_draft', intent: 'followup', reply: '感谢反馈，门店同事会核对本次护理情况。' },
]
const agents = ref<Agent[]>([]), workflows = ref<Workflow[]>([])
const agentForm = ref({ name: '', kind: 'reception', systemPrompt: '', actions: [] as string[] })
const loading = ref(false), error = ref(''), notice = ref('')
const profiles = ref<HTMLDetailsElement>(), showAgent = ref(false)
const selected = ref<Workflow>()
const name = ref(''), canvas = ref<Canvas>({ nodes: [], edges: [] })
const index = ref(0), preset = ref(0), advanced = ref(false), raw = ref('')
const validation = ref<Check>()
const original = ref(''), branch = ref('true')
const node = computed(() => canvas.value.nodes[index.value])
const writable = computed(() => props.canManageWorkflow && selected.value?.status !== 'archived')
const activeAgents = computed(() => agents.value.filter(a => a.status === 'active'))
const available = computed(() => activeAgents.value.filter(a => a.actions.includes(node.value?.action || '')))
const serial = computed(() => JSON.stringify({ name: name.value, ...canvas.value }))
const dirty = computed(() => serial.value !== original.value || (advanced.value && raw.value !== JSON.stringify(canvas.value, null, 2)))
const missing = computed(() => canvas.value.nodes.filter(n => n.type === 'action' &&
  !activeAgents.value.some(a => a.id === n.agentId && a.actions.includes(n.action || ''))))
const outgoing = computed(() => canvas.value.edges.filter(e => e.from === node.value?.id))
const hasLabels = computed(() => outgoing.value.some(e => e.label))
watch([serial, advanced], () => { validation.value = undefined })
watch(index, () => { branch.value = 'true' })

async function act(fn: () => Promise<void>) {
  if (loading.value) return
  loading.value = true
  error.value = notice.value = ''
  try { await fn() } catch (e) { error.value = (e as Error).message } finally { loading.value = false }
}
function canSwitch() {
  return !dirty.value || window.confirm('切换后会丢弃未保存的画布修改，继续吗？')
}
function reset(title: string, graph: Canvas, workflow?: Workflow) {
  selected.value = workflow
  name.value = title
  canvas.value = graph
  index.value = 0
  advanced.value = false
  validation.value = undefined
  original.value = serial.value
}
function open(w: Workflow) {
  reset(w.name, JSON.parse(JSON.stringify({ nodes: w.nodes, edges: w.edges })), w)
}
function useTemplate(i: number) {
  preset.value = i
  const t = templates[i]
  const nodes: FlowNode[] = [
    { id: 'start', type: 'trigger', label: '收到顾客咨询' },
    { id: 'test', type: 'condition', label: '是否想' + intents[t.intent], config: { field: 'intent', op: 'eq', value: t.intent } },
    { id: 'yes', type: 'reply', label: intents[t.intent] + '引导', text: t.reply },
    { id: 'no', type: 'reply', label: '继续了解需求', text: '您好，请问有什么可以帮您？' },
  ]
  const edges = [
    { from: 'start', to: 'test' }, { from: 'test', to: t.action ? 'task' : 'yes', label: 'true' },
    { from: 'test', to: 'no', label: 'false' },
  ]
  if (t.action) {
    const agentId = activeAgents.value.find(a => a.actions.includes(t.action))?.id
    nodes.splice(2, 0, { id: 'task', type: 'action', label: actions[t.action], action: t.action, agentId })
    edges.push({ from: 'task', to: 'yes' })
  }
  reset(t.name + '流程', { nodes, edges })
  index.value = t.action ? 2 : 1
}
function pick(id: string) {
  if (loading.value || !canSwitch()) return
  notice.value = error.value = ''
  const w = workflows.value.find(w => w.id === id)
  if (w) open(w)
  else useTemplate(0)
}
function refresh() {
  if (original.value && !canSwitch()) return
  act(async () => {
    const [a,w] = await Promise.all([api(props.token, '/agents'), api(props.token, '/workflows')])
    agents.value = a
    workflows.value = w
    const target = workflows.value.find(f => f.id === selected.value?.id) || workflows.value.find(f => f.status !== 'archived')
    if (target) open(target)
    else if (!props.canManageWorkflow && workflows.value.length) open(workflows.value[0])
    else useTemplate(0)
  })
}
function toggle(code: string) {
  const list = agentForm.value.actions
  const i = list.indexOf(code)
  if (i >= 0) list.splice(i, 1)
  else list.push(code)
}
function prepareAgent() {
  showAgent.value = true
  if (profiles.value) {
    profiles.value.open = true
    profiles.value.scrollIntoView({ block: 'start' })
  }
  for (const n of missing.value) if (n.action && actions[n.action] && !agentForm.value.actions.includes(n.action)) toggle(n.action)
}
function createAgent() {
  act(async () => {
    const f = agentForm.value
    const a: Agent = await api(props.token, '/agents', { ...f, systemPrompt: f.systemPrompt || null, requestKey: newKey('ag') })
    agents.value = [a, ...agents.value.filter(x => x.id !== a.id)]
    if (!advanced.value && writable.value) {
      for (const n of missing.value) if (a.actions.includes(n.action || '')) n.agentId = a.id
    }
    notice.value = '已创建智能体「' + a.name + '」'
    agentForm.value = { name: '', kind: f.kind, systemPrompt: '', actions: [] }
    showAgent.value = false
  })
}
function setAgent(a: Agent, archive = false) {
  if ((archive || a.status === 'active') && !window.confirm('确认' + (archive ? '归档' : '停用') + '「' + a.name + '」？引用它的动作将无法运行。')) return
  act(async () => {
    const updated = await api(props.token, '/agents/' + a.id + (archive ? '/archive' : '/update'), archive ? { note: '归档' } : { active: a.status !== 'active' })
    agents.value = agents.value.map(x => x.id === a.id ? updated : x)
    validation.value = undefined
    notice.value = '「' + updated.name + '」' + statuses[updated.status]
  })
}

function addNode(type: NodeKind) {
  const { nodes, edges } = canvas.value
  let i = nodes.length + 1
  while (nodes.some(n => n.id === 'n' + i)) i++
  const fresh: FlowNode = { id: 'n' + i, type, label: nodeNames[type] }
  if (type === 'condition') fresh.config = { field: 'intent', op: 'eq', value: 'book' }
  if (type === 'action') {
    fresh.action = 'create_appointment_draft'
    fresh.agentId = activeAgents.value.find(a => a.actions.includes(fresh.action || ''))?.id
  }
  if (node.value && type !== 'trigger') {
    const conditional = node.value.type === 'condition'
    if (conditional) outgoing.value.forEach(e => { e.label ||= 'true' })
    edges.push({ from: node.value.id, to: fresh.id, label: conditional ? branch.value : undefined })
  }
  nodes.push(fresh)
  index.value = nodes.length - 1
}
function removeNode() {
  const id = node.value.id
  canvas.value.edges = canvas.value.edges.filter(e => e.from !== id && e.to !== id)
  canvas.value.nodes.splice(index.value, 1)
  index.value = Math.max(0, index.value - 1)
}
function connected(id: string, label: string) {
  return outgoing.value.some(e => e.to === id && (!label || (e.label || (!hasLabels.value && 'true')) === label))
}
function link(id: string, label: string) {
  if (label) outgoing.value.forEach(e => { e.label ||= 'true' })
  const edges = canvas.value.edges
  const at = edges.findIndex(e => e.from === node.value.id && e.to === id && (!label || e.label === label))
  if (at === -1) edges.push({ from: node.value.id, to: id, label: label || undefined })
  else edges.splice(at, 1)
}
function configure(key: string, value: string) {
  node.value.config = { ...node.value.config, [key]: value }
}
function valueOf(event: Event) { return (event.target as HTMLInputElement).value }
function toggleCode() {
  if (advanced.value && writable.value) {
    try {
      const data = JSON.parse(raw.value)
      if (!Array.isArray(data?.nodes) || !Array.isArray(data?.edges) || data.nodes.length > 50 || data.edges.length > 100
        || !data.nodes.every((n: FlowNode) => typeof n?.id === 'string' && Object.hasOwn(nodeNames, n.type))
        || !data.edges.every((e: {from: string; to: string}) => typeof e?.from === 'string' && typeof e?.to === 'string')) throw new Error()
      canvas.value = { nodes: data.nodes, edges: data.edges }
      index.value = 0
    } catch { error.value = '请检查画布 JSON，需要有效的 nodes 和 edges 数组，最多 50 个节点与 100 条连线。'; return }
  } else raw.value = JSON.stringify(canvas.value, null, 2)
  error.value = ''
  advanced.value = !advanced.value
}
function save() {
  act(async () => {
    const id = selected.value?.id
    const payload = { name: name.value, ...canvas.value }
    const w = await api(props.token, id ? '/workflows/' + id + '/update' : '/workflows', id ? payload : { ...payload, requestKey: newKey('wf') })
    workflows.value = [w, ...workflows.value.filter(x => x.id !== w.id)]
    open(w)
    notice.value = '草稿已保存，请校验画布后发布。'
  })
}
function operate(mode: 'validate' | 'publish' | 'archive') {
  const w = selected.value
  if (!w || dirty.value || advanced.value) return
  if (mode !== 'validate' && !window.confirm(mode === 'archive' ? '归档「' + w.name + '」后将无法编辑或运行，确认归档？' : '将「' + w.name + '」发布为新的运行版本？')) return
  act(async () => {
    const data = await api(props.token, '/workflows/' + w.id + '/' + mode, {})
    if (mode === 'validate') { validation.value = data; return }
    workflows.value = workflows.value.map(item => item.id === w.id ? data : item)
    open(data)
    notice.value = mode === 'publish' ? '已发布版本 v' + data.version : '已归档工作流'
  })
}
onMounted(refresh)
</script>
<template>
  <StudioPanel class="agent-page">
    <div class="studio-head">
      <div><h1>智能体与工作流</h1><p>按规则演练顾客接待与随访。仅生成回复预览和待确认动作，不调用模型或自动外发。</p></div>
      <div class="studio-row">
        <button class="studio-alt" :disabled="loading" @click="refresh">刷新</button>
        <button v-if="canManageWorkflow" class="studio-btn" :disabled="loading" @click="pick('')"><UiIcon name="plus" :size="16"/>新建工作流</button>
      </div>
    </div>
    <div class="studio-block studio-stack">
      <div class="studio-head">
        <div class="studio-row">
          <h2>工作流画布</h2>
          <span class="studio-tag" :class="{live: selected?.status==='published'}">{{ selected ? statuses[selected.status] : '模板预览' }}</span>
          <small>{{ canvas.nodes.length }} 个节点 · {{ canvas.edges.length }} 条连线</small>
        </div>
        <select v-if="workflows.length" :key="selected?.id" :value="selected?.id || ''" class="flow-picker" :disabled="loading" aria-label="切换工作流"
          @change="pick(valueOf($event)); ($event.target as HTMLSelectElement).value = selected?.id || ''">
          <option v-if="canManageWorkflow" value="">新建工作流</option>
          <option v-for="w in workflows" :key="w.id" :value="w.id">{{ w.name }} · {{ statuses[w.status] }} v{{ w.version }}</option>
        </select>
      </div>
      <div v-if="!selected && canManageWorkflow" class="templates">
        <button v-for="(t,i) in templates" :key="t.name" class="studio-choice" :aria-pressed="i === preset" :disabled="loading"
          @click="canSwitch() && useTemplate(i)"><UiIcon :name="t.icon" :size="17"/>{{ t.name }}</button>
      </div>
      <p v-else-if="!writable" class="studio-muted">{{ selected ? '只读画布，选择节点查看配置。' : '本店暂无工作流，以下是示例画布。' }}</p>
      <div class="flow-bar">
        <label v-if="writable">工作流名称<input v-model="name" maxlength="80" :disabled="loading"></label>
        <h3 v-else>{{ name }}</h3>
        <button class="studio-link" :disabled="loading" @click="toggleCode">{{ advanced ? writable ? '应用到画布' : '返回画布' : '高级 JSON' }}</button>
      </div>
      <div v-if="advanced" class="studio-stack">
        <label>节点与连线<textarea v-model="raw" class="studio-code" spellcheck="false" rows="14" :readonly="!writable"></textarea></label>
        <div v-if="writable" class="studio-row"><button class="studio-btn" @click="toggleCode">应用到画布</button><button class="studio-alt" @click="advanced=false; error=''">放弃代码修改</button></div>
      </div>
      <div v-else class="flow-desk">
        <WorkflowGraph :canvas="canvas" :current="index" @pick="index=$event" />
        <fieldset class="inspector studio-stack" :disabled="!writable || loading">
          <template v-if="node">
            <div class="studio-head"><h3>{{ nodeNames[node.type] }}设置</h3><small>节点 {{ index + 1 }} / {{ canvas.nodes.length }}</small></div>
            <label>节点名称<input v-model="node.label" maxlength="80"></label>
            <template v-if="node.type==='condition'">
              <div class="condition">
                <label>判断字段<input :value="node.config?.field" list="rule-fields" maxlength="32" @input="configure('field',valueOf($event))"></label>
                <label>判断方式<select :value="node.config?.op" @change="configure('op',valueOf($event))"><option value="eq">等于</option><option value="contains">包含</option></select></label>
              </div>
              <datalist id="rule-fields"><option v-for="(title,key) in fieldNames" :key="key" :value="key">{{ title }}</option></datalist>
              <label>比较值<input :value="node.config?.value" list="rule-intents" @input="configure('value',valueOf($event))"></label>
              <datalist id="rule-intents"><option v-for="(title,key) in intents" :key="key" :value="key">{{ title }}</option></datalist>
              <div v-if="writable" class="studio-row">
                <button v-for="(title,key) in intents" :key="key" class="studio-choice" :aria-pressed="node.config?.field==='intent' && node.config?.value===key"
                  @click="configure('field','intent'); configure('value',key); configure('op','eq')">{{ title }}意向</button>
              </div>
            </template>
            <template v-if="node.type==='action'">
              <label>待确认动作<select :value="node.action" @change="node.action=valueOf($event); node.agentId=available[0]?.id || ''"><option v-for="(title, key) in actions" :key="key" :value="key">{{ title }}</option></select></label>
              <label>授权智能体<select :value="node.agentId || ''" @change="node.agentId=valueOf($event)">
                <option value="">{{ available.length ? '请选择智能体' : '暂无可用智能体' }}</option>
                <option v-if="node.agentId && !available.some(a=>a.id===node.agentId)" :value="node.agentId" disabled>原智能体不可用</option>
                <option v-for="a in available" :key="a.id" :value="a.id">{{ a.name }}</option>
              </select></label>
              <label>动作备注<input :value="node.config?.note" @input="configure('note',valueOf($event))"></label>
            </template>
            <label v-if="node.type==='reply'">回复文案<textarea :value="node.text || String(node.config?.text ?? '')" rows="3" maxlength="500" @input="node.text=valueOf($event); if(node.config) delete node.config.text"></textarea></label>
            <div class="studio-cut studio-stack">
              <div v-for="choice in node.type==='condition' ? ['true','false'] : ['']" :key="choice">
                <span class="studio-caption">{{ !choice ? '下一步' : choice==='true' ? '符合时前往' : '不符合时前往' }}{{ writable ? ' · 可多选' : '' }}</span>
                <div class="studio-row destinations">
                  <template v-for="(n,i) in canvas.nodes" :key="i">
                    <button v-if="i!==index && (connected(n.id,choice) || (writable && n.type!=='trigger'))" class="studio-choice" :aria-pressed="connected(n.id,choice)"
                      :disabled="canvas.edges.length>=100 && !connected(n.id,choice)" @click="link(n.id,choice)">{{ n.label || n.id }}</button>
                  </template>
                  <small v-if="!canvas.nodes.some(n=>connected(n.id,choice))">结束</small>
                </div>
              </div>
            </div>
          </template>
          <div v-if="writable" class="studio-row studio-cut">
            <select v-if="node?.type==='condition'" v-model="branch" aria-label="新增节点所属分支"><option value="true">添加到符合分支</option><option value="false">添加到不符合分支</option></select>
            <button v-for="kind in (canvas.nodes.some(n=>n.type==='trigger') ? ['condition','action','reply'] : ['trigger']) as NodeKind[]" :key="kind" class="studio-choice"
              :disabled="canvas.nodes.length>=50 || canvas.edges.length>=100" @click="addNode(kind)"><UiIcon name="plus" :size="13"/>{{ nodeNames[kind] }}</button>
            <button v-if="node && node.type!=='trigger'" class="studio-link" @click="removeNode">移除节点和连线</button>
          </div>
        </fieldset>
      </div>
      <div v-if="!advanced && missing.length && writable" class="studio-row alert-line">
        <span>{{ missing.length }} 个动作需要选择已授权的智能体</span>
        <button v-if="canManageAgent" class="studio-link" @click="prepareAgent">创建智能体档案</button>
      </div>
      <div v-if="writable && !advanced" class="studio-head studio-cut">
        <div class="studio-row">
          <button class="studio-btn" :disabled="loading || !name.trim() || (!!selected && !dirty)" @click="save">{{ selected ? '保存草稿' : '新建工作流草稿' }}</button>
          <button class="studio-alt" :disabled="loading || !selected || dirty" @click="operate('validate')">校验画布</button>
          <button class="studio-alt" :disabled="loading || !selected || dirty || !validation?.valid" @click="operate('publish')">发布当前画布</button>
        </div>
        <button v-if="selected" class="studio-link" :disabled="loading || dirty" @click="operate('archive')">归档</button>
      </div>
      <template v-if="validation">
        <div :class="validation.valid ? 'result-note':'error'" role="status">校验{{ validation.valid ? '通过' : '未通过' }}
          <p v-for="(e,i) in validation.errors" :key="i">{{ e.field }} · {{ e.message }}</p>
          <p v-for="(w,i) in validation.warnings" :key="i">{{ w.message }}</p>
        </div>
      </template>
      <p v-if="notice" class="result-note" role="status">{{ notice }}</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </div>
    <WorkflowRuns v-if="selected" :key="selected.id" :workflow="selected" :token="token" :can-run="writable" />
    <details ref="profiles" class="studio-block" open>
      <summary>智能体档案 · 已启用 {{ activeAgents.length }} / {{ agents.length }}</summary>
      <div class="studio-stack">
        <div class="studio-head"><small>动作仅供人工确认，角色设定仅作展示和模板引用。</small><button v-if="canManageAgent" class="studio-alt" @click="showAgent=!showAgent">{{ showAgent ? '收起表单' : '新建智能体' }}</button></div>
        <div v-if="showAgent && canManageAgent" class="studio-stack agent-form">
          <div class="studio-fields">
            <label>名称<input v-model="agentForm.name" maxlength="80" placeholder="例如 接待助手"></label>
            <label>类型<select v-model="agentForm.kind"><option v-for="(title,key) in kinds" :key="key" :value="key">{{ title }}</option></select></label>
            <label>角色设定<input v-model="agentForm.systemPrompt" maxlength="500"></label>
          </div>
          <div class="studio-row"><span class="studio-caption">允许的动作</span>
            <button v-for="(title,key) in actions" :key="key" class="studio-choice" :aria-pressed="agentForm.actions.includes(key)" @click="toggle(key)">{{ title }}</button>
          </div>
          <div><button class="studio-btn" :disabled="loading || !agentForm.name.trim()" @click="createAgent">创建智能体档案</button></div>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
        </div>
        <div v-for="a in agents" :key="a.id" class="studio-head studio-cut">
          <div>
            <div class="studio-row"><b :title="a.id">{{ a.name }}</b><small>{{ kinds[a.kind] }} · v{{ a.revision }}</small><span class="studio-tag" :class="{live:a.status==='active'}">{{ statuses[a.status] }}</span></div>
            <p>{{ a.actions.map(code=>actions[code] || code).join('、') || '暂无授权动作' }}</p>
            <small v-if="a.systemPrompt">{{ a.systemPrompt }}</small>
          </div>
          <div v-if="canManageAgent && a.status!=='archived'" class="studio-row">
            <button class="studio-alt" :disabled="loading" @click="setAgent(a)">{{ a.status==='active' ? '停用' : '启用' }}</button>
            <button class="studio-link" :disabled="loading" @click="setAgent(a,true)">归档</button>
          </div>
        </div>
        <p v-if="!agents.length" class="studio-muted">暂无智能体。只需判断和回复的流程可以直接使用咨询分流模板。</p>
      </div>
    </details>
  </StudioPanel>
</template>

<style scoped>
.flow-picker { width: min(100%,310px); min-width: 0 }
.templates { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 9px }
.templates .studio-choice { min-height: 43px }
.flow-bar { display: flex; gap: 12px; align-items: end; justify-content: space-between }
.flow-bar label { flex: 1; max-width: 540px }
.flow-bar button { flex: none }
.flow-desk { display: grid; grid-template-columns: minmax(0,1.6fr) minmax(315px,1fr); align-items: start; gap: 17px }
.inspector,.agent-form { min-width: 0; margin: 0; padding: 17px; border: 1px solid var(--line); border-radius: 13px; background: #fcfbfc }
.inspector.studio-stack { gap: 12px }
.condition { display: grid; grid-template-columns: minmax(0,1fr) 108px; gap: 10px }
.destinations { margin-top: 5px }
.inspector .studio-choice { font-size: 12px; padding: 5px 9px; min-height: 31px }
.inspector :disabled { opacity: 1 }
.alert-line { background: #fdf4ed; color: #865128; padding: 8px 12px; border-radius: 10px; font-size: 13px }
@container studio (max-width: 760px) {
  .flow-desk { grid-template-columns: minmax(0,1fr) }
  .inspector { padding: 13px }
  .templates .studio-choice { padding: 8px 4px; flex-direction: column; font-size: 12px }
  .flow-picker { width: 100% }
}
</style>
