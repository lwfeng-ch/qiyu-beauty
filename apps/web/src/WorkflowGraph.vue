<script lang="ts">
export type NodeKind = 'trigger' | 'condition' | 'action' | 'reply'
export type FlowNode = {
  id: string
  type: NodeKind
  label?: string | null
  text?: string | null
  agentId?: string | null
  action?: string | null
  config?: Record<string, unknown> | null
}
export type FlowEdge = { from: string; to: string; label?: string | null }
export type Canvas = { nodes: FlowNode[]; edges: FlowEdge[] }
export const nodeNames = { trigger: '触发', condition: '条件', action: '待确认动作', reply: '回复' }
export const actions: Record<string, string> = {
  reply_customer: '回复顾客', create_appointment_draft: '生成预约草稿',
  send_followup_draft: '生成随访草稿', record_publish: '记录发布', escalate_human: '转人工接待',
}
export const fieldNames: Record<string, string> = { intent: '顾客意向', message: '咨询内容', channel: '来源渠道' }
export const intents: Record<string, string> = { book: '预约', consult: '咨询', followup: '随访' }
</script>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, useId } from 'vue'
import UiIcon from './UiIcon.vue'

const props = defineProps<{ canvas: Canvas; current: number }>()
const emit = defineEmits<{ pick: [index: number] }>()
const icons = { trigger: 'spark', condition: 'settings', action: 'task', reply: 'chat' }
const marker = useId()
const viewport = ref<HTMLElement>()
const width = ref(320)
const observer = new ResizeObserver(([entry]) => { width.value = entry.contentRect.width })
onMounted(() => { if (viewport.value) observer.observe(viewport.value) })
onUnmounted(() => observer.disconnect())

function hint(n: FlowNode) {
  if (n.type === 'action') return actions[n.action || ''] || '选择动作'
  if (n.type === 'reply') return n.text || n.config?.text || '填写回复文案'
  if (n.type === 'trigger') return '运行起点'
  const field = String(n.config?.field || '')
  const value = String(n.config?.value ?? '')
  return (fieldNames[field] || field) + (n.config?.op === 'contains' ? '包含' : '等于') + (field === 'intent' && intents[value] || value)
}

// 由连线计算层级。草稿有环或缺失节点时仍可选中并修正。
const graph = computed(() => {
  const { nodes, edges } = props.canvas
  const ids = new Map(nodes.map((n, i) => [n.id, i]))
  const links = edges.map(e => ({ source: ids.get(e.from) ?? -1, target: ids.get(e.to) ?? -1, label: e.label }))
    .filter(e => e.source >= 0 && e.target >= 0)
  const incoming = nodes.map(() => 0)
  links.forEach(e => incoming[e.target]++)
  const levels = nodes.map(() => 0)
  const queue = nodes.map((_, i) => i).filter(i => !incoming[i])
  for (const i of queue) {
    for (const edge of links.filter(e => e.source === i)) {
      levels[edge.target] = Math.max(levels[edge.target], levels[i] + 1)
      if (--incoming[edge.target] === 0) queue.push(edge.target)
    }
  }
  let last = Math.max(-1, ...levels.filter((_, i) => !incoming[i]))
  incoming.forEach((count, i) => { if (count) levels[i] = ++last })
  const rows = Array.from({ length: last + 1 }, () => [] as number[])
  levels.forEach((row, i) => rows[row].push(i))
  const columns = Math.max(1, ...rows.map(row => row.length))
  const w = Math.max(width.value, 134 * columns + 14)
  const nodeWidth = Math.min(218, (w - 16) / columns - 10)
  const points = nodes.map((node, i) => {
    const row = rows[levels[i]]
    const gap = Math.min(266, (w - 16) / row.length)
    const center = w / 2 + (row.indexOf(i) - (row.length - 1) / 2) * gap
    return { node, x: center, y: 18 + levels[i] * 120 }
  })
  const paths = links.map(({ source, target, label }) => {
    const a = points[source], b = points[target]
    const y = a.y + 72, end = b.y - 4
    const side = a.x <= w / 2 ? 7 : w - 7
    const branch = a.node.type === 'condition'
    const tagged = links.some(link => link.source === source && link.label)
    const skip = branch && tagged && !label
    const chip = !branch ? '' : skip ? '忽略' : label === 'false' ? '不符合' : '符合'
    const near = levels[target] === levels[source] + 1
    const d = near
      ? `M ${a.x} ${y} C ${a.x} ${y + 28} ${b.x} ${end - 28} ${b.x} ${end}`
      : `M ${a.x} ${y} V ${y + 19} H ${side} V ${end - 19} H ${b.x} V ${end}`
    return { d, chip, x: near ? (a.x + b.x) / 2 : (a.x + side) / 2, y: y + 20,
      color: skip ? '#958b93' : branch && label !== 'false' ? '#286854' : '#923b51' }
  })
  return { w, nodeWidth, height: Math.max(126, rows.length * 120 - 12), points, paths }
})
</script>

<template>
  <div ref="viewport" class="flow-view" aria-label="工作流节点与连接方向">
    <div class="flow-inner" :style="{ width: graph.w + 'px', height: graph.height + 'px' }">
      <svg :width="graph.w" :height="graph.height" aria-hidden="true">
        <defs>
          <marker :id="marker" markerWidth="7" markerHeight="7" refX="5.5" refY="3" orient="auto">
            <path d="M0 0L6 3L0 6Z" fill="#846f79"/>
          </marker>
        </defs>
        <path v-for="(p,i) in graph.paths" :key="i" :d="p.d" fill="none" :stroke="p.chip ? p.color : '#9e8b96'"
          stroke-width="1.55" :marker-end="'url(#'+marker+')'" stroke-linejoin="round" />
        <g v-for="(p,i) in graph.paths" :key="'label-'+i">
          <template v-if="p.chip">
            <rect :x="p.x-23" :y="p.y-10" width="46" height="20" rx="7" fill="white" :stroke="p.color" stroke-opacity=".35"/>
            <text :x="p.x" :y="p.y+4" :fill="p.color" font-size="11" text-anchor="middle">{{ p.chip }}</text>
          </template>
        </g>
      </svg>
      <button v-for="({node,x,y}, i) in graph.points" :key="i" type="button" class="flow-node" :class="node.type"
        :style="{ top: y+'px', left: (x-graph.nodeWidth/2)+'px', width: graph.nodeWidth+'px' }"
        :aria-pressed="current===i" :title="(node.label || nodeNames[node.type])+' · '+hint(node)" @click="emit('pick',i)">
        <span><UiIcon :name="icons[node.type]" :size="14"/>{{ nodeNames[node.type] }}</span>
        <b>{{ node.label || node.id }}</b><small>{{ hint(node) }}</small>
      </button>
      <p v-if="!canvas.nodes.length" class="studio-muted">在右侧或下方添加第一个触发节点。</p>
    </div>
  </div>
</template>

<style scoped>
.flow-view {
  min-width: 0;
  overflow: auto;
  max-height: 534px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: radial-gradient(circle,#ded7df .75px,transparent 1px) 0 0 / 15px 15px,#faf9fb;
}
.flow-inner { position: relative; margin: auto }
.flow-inner > p { position: absolute; inset: 22px }
.flow-node {
  position: absolute;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-content: start;
  gap: 1px;
  height: 72px;
  border-radius: 12px;
  background: white;
  box-shadow: 0 3px 9px #3523300a;
  padding: 6px 10px;
  text-align: left;
  color: var(--ink);
  border: 1px solid #dcd7de;
  line-height: 1.36;
}
.flow-node span { display: flex; align-items: center; gap: 4px; color: var(--berry); font-size: 11px; font-weight: 600 }
.flow-node.reply span { color: var(--sage) }
.flow-node.condition span { color: #8b611d }
.flow-node.trigger { background: var(--ink); color: white; border-color: var(--ink) }
.flow-node.trigger small, .flow-node.trigger span { color: #f4dce5 }
.flow-node b,.flow-node small { display: block; white-space: nowrap; text-overflow: ellipsis; overflow: hidden }
.flow-node b { font-size: 13px }
.flow-node small { font-size: 11px }
.flow-node[aria-pressed=true] { box-shadow: 0 0 0 3px #923b5129,0 5px 15px #3523300c; border-color: var(--berry) }
.flow-node:hover { border-color: var(--berry) }
</style>
