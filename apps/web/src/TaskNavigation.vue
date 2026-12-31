<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import UiIcon from './UiIcon.vue'

const props = defineProps<{
  role: string
  tab: string
  canVisit: (tab: string) => boolean
  humanCount: number
  canBook: boolean
}>()
const emit = defineEmits<{ choose: [name: string] }>()
type Entry = { id: string; title: string; icon: string; hint: string }
function item(id: string, title: string, icon: string, hint: string): Entry {
  return { id, title, icon, hint }
}
const sections = computed(() => {
  const guest = props.role === 'customer'
  const staff = props.role === 'staff'
  const home = guest ? '选护理' : staff ? '今日安排' : '今日工作台'
  const primaryItems = guest
    ? [
        item('栖屿助手', '栖屿助手', 'spark', '一句话、项目、预算、时间、联系店员'),
        item('工作台', home, 'grid', '选项目、问价格、看空档、联系店员'),
        item('预约日历', '我的预约', 'calendar', '下一次护理、改期、取消、预约记录'),
        item('我的护理', '我的护理', 'heart', '护理反馈、评价、再约、联系偏好'),
        item('我的档案', '我的档案', 'users', '权益、余额、卡券、护理记录'),
      ]
    : staff
      ? [
          item('栖屿助手', '栖屿助手', 'spark', '下一单、护理记录、交接任务'),
          item('工作台', home, 'grid', '今日安排、查权益、待办'),
          item('预约日历', '我的日程', 'calendar', '本人日程、到店、服务进度'),
          item('团队协作', '团队与业绩', 'users', '站内任务、交接、排班'),
          item('服务历史', '服务历史', 'clock', '护理记录、服务更正'),
        ]
      : [
          item('栖屿助手', '栖屿助手', 'spark', '经营建议、派单、推广、回访'),
          item('工作台', home, 'grid', '今日任务、经营事实、快捷动作'),
          item('预约日历', '预约日历', 'calendar', '日程、改期、到店、取消、排班'),
          item('客户经营', '顾客管理', 'heart', '顾客档案、会员、留存、随访'),
          item('人工接待', '接待顾客', 'chat', '客服、人工会话、消息、回复'),
          item('营销中心', '做推广', 'spark', '获客、视频、海报、文案、发布'),
        ]
  const primaryIds = new Set(primaryItems.map(i => i.id))
  const sections = [
    {
      label: guest ? '我的护理' : staff ? '我的工作' : '常用',
      primary: true,
      items: primaryItems,
    },
    {
      label: guest ? '预约与咨询' : '服务与顾客',
      items: [
        ...(props.canBook ? [item('手动预约', '查档与预约', 'plus', '指定美容师、选时间、代约')] : []),
        item('到店处理','到店处理','calendar','临时到店、排队、迟到、未到、爽约、补录、提醒'),
        item('候补排班', '候补与排班', 'clock', '预约候补、释放时段、空档'),
        item('客户经营', '顾客管理', 'heart', '顾客档案、会员、留存、随访、流失'),
        item('任务记录', '咨询记录', 'chat', '任务、对话、消息、继续办理'),
        item('服务历史', '服务历史', 'clock', '护理记录、服务更正'),
        item('团队协作', staff ? '团队与业绩' : '团队协作', 'users', '门店授权、派单、工作流、排班、请假、耗材、绩效与提成'),
      ],
    },
    {
      label: '经营与内容',
      items: [
        item('经营简报', '经营简报', 'chart', '多店、晨报、日报、交接单、净收、退款'),
        item('完工结算', guest ? '消费收据' : staff ? '交接状态' : '完工结算', 'bag', '核销、收银、退款、退次、免单、结算明细'),
        item('我的护理', '我的护理', 'heart', '护理反馈、评价、再约、联系偏好'),
        item('交易账本', '交易与对账', 'bag', '收款、退款、订单、实收'),
        item('获客追踪','获客追踪','chart','活动、链接、渠道、成本、获客来源、转化、推广效果'),
        item('平台分发','平台分发','spark','授权、官方发布、平台回执、抖音'),
        item('经营分析', '经营分析', 'search', '报表、看板、趋势、导出'),
        item('获客内容', '内容与审核', 'task', '获客文案、素材库、内容审批、发布记录'),
        item('智能体与工作流', '智能体与工作流', 'spark', '规则、流程、自动化'),
      ],
    },
    {
      label: '设置',
      items: [
        item('项目资料','顾客入口与项目资料','store','门店码、项目介绍、审核、注意事项、收费与公开资料'),
        item('角色与主数据', '门店与项目', 'bag', '角色与主数据、价格、服务、床位、导入'),
        item('人员管理', '人员管理', 'users', '员工、账号、美容师'),
        item('人员权限', '人员权限', 'users', '授权、操作范围'),
        item('操作审计', '操作审计', 'task', '日志、历史记录'),
        item('账号安全', '账号安全', 'users', '改密码、登录、安全'),
        item('多店 AI 策略', '多店 AI 策略', 'spark', '跨店只读、本店写入、模拟渠道'),
        item('隐私与数据治理', '隐私与数据治理', 'shield', '营销许可、导出预览、删除影响、审计'),
      ],
    },
  ]
  return sections.map(group => ({
    ...group,
    items: group.items.filter(i => props.canVisit(i.id) && (group.primary || !primaryIds.has(i.id))),
  }))
    .filter(group => group.items.length)
})
const query = ref('')
const searchBox = ref<HTMLInputElement>()
const searchDialog = ref<HTMLDialogElement>()
const results = computed(() => sections.value.flatMap(g => g.items)
  .filter(i => (i.title + i.id + i.hint).includes(query.value.trim())))
function closeSearch() {
  searchDialog.value?.close()
  query.value = ''
}
function choose(id: string) {
  closeSearch()
  emit('choose', id)
}
function openSearch() {
  query.value = ''
  if (!searchDialog.value?.open) searchDialog.value?.showModal()
  nextTick(() => searchBox.value?.focus())
}
function shortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && !document.querySelector('.overlay,dialog[open]')) {
    event.preventDefault()
    openSearch()
  }
}
watch(() => props.role, closeSearch)
onMounted(() => window.addEventListener('keydown', shortcut))
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut))
defineExpose({ openSearch })
</script>
<template>
  <button class="finder-trigger" type="button" @click="openSearch"><UiIcon name="search" :size="16"/>找功能<kbd>Ctrl K</kbd></button>
  <nav class="task-nav" aria-label="常用功能">
    <template v-for="section in sections" :key="section.label">
      <div v-if="section.primary" class="primary-links">
        <button v-for="i in section.items" :key="i.id" class="nav-button" :class="{ active: tab === i.id }"
                :aria-current="tab === i.id ? 'page' : undefined" @click="choose(i.id)">
          <UiIcon :name="i.icon" :size="18"/>{{ i.title }}
          <span v-if="i.id === '人工接待' && humanCount" class="nav-count">{{ humanCount }}</span>
        </button>
      </div>
      <details v-else class="nav-group" :open="section.items.some(i => i.id === tab) || role !== 'manager' && section.label !== '设置'">
        <summary><UiIcon :name="section.label.includes('服务')?'users':section.label.includes('经营')?'bag':section.label==='设置'?'settings':'clock'" :size="17"/>{{ section.label }}<UiIcon name="chevron" :size="14"/></summary>
        <button v-for="i in section.items" :key="i.id" class="nav-button" :class="{ active: tab === i.id }"
                :aria-current="tab === i.id ? 'page' : undefined" @click="choose(i.id)">
          <UiIcon :name="i.icon" :size="16"/>{{ i.title }}
        </button>
      </details>
    </template>
  </nav>
  <Teleport to="body">
    <dialog ref="searchDialog" class="feature-finder" aria-label="找功能" @click.self="closeSearch">
      <div class="finder-panel">
        <form @submit.prevent="results[0] && choose(results[0].id)">
          <UiIcon name="search" />
          <input v-model="query" ref="searchBox" aria-label="搜索功能" placeholder="试试「退款」「海报」「预约」">
          <button type="button" @click="closeSearch">关闭</button>
        </form>
        <div class="finder-list">
          <button v-for="entry in results" :key="entry.id" @click="choose(entry.id)">
            <UiIcon :name="entry.icon"/><span>{{ entry.title }}<small>{{ entry.hint }}</small></span><UiIcon name="chevron" :size="15"/>
          </button>
          <p v-if="!results.length">当前身份下没有匹配的功能，换个关键词试试。</p>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>

<style scoped>
.finder-trigger{width:100%;color:#63534e;background:#faf8f6;border:1px solid var(--border);font-size:13px;justify-content:flex-start;padding:10px 12px;flex:none}
kbd{margin-left:auto;background:#fff;color:#765e58;font:11px system-ui;border:1px solid var(--border);border-radius:5px;padding:2px 5px}
.task-nav{margin:15px 0 20px}
.task-nav button.nav-button{font-size:14px;gap:12px;margin:0 0 3px;padding:12px 14px;border-radius:11px}
.task-nav button.active{color:#962f46;background:#f9e9e9;font-weight:650}
.task-nav .nav-count{background:#ac4254;color:white;line-height:19px;min-width:19px;text-align:center;font-size:11px}
.primary-links{padding-bottom:12px;border-bottom:1px solid var(--border);margin-bottom:7px}
.task-nav .nav-group summary{font-size:13px;color:#675857;padding:12px 14px;align-items:center}
.task-nav .nav-group button{font-size:13px;padding:10px 14px}
.feature-finder{width:min(528px,92vw);max-height:82dvh;margin:10vh auto auto;border:0;padding:0;background:white;border-radius:18px;box-shadow:0 18px 100px #39262038;color:var(--color-text)}
.feature-finder::backdrop{background:#331c214f;backdrop-filter:blur(5px)}
.finder-panel form{display:flex;padding:12px 16px;align-items:center;border-bottom:1px solid var(--border)}
.finder-panel input{flex:1;border:0;font-size:16px;outline:0}
.finder-panel button{background:transparent;color:#633d39;padding:8px}
.finder-list{padding:8px;max-height:60dvh;overflow:auto}
.finder-list button{display:flex;gap:14px;width:100%;padding:12px 14px;text-align:left;justify-content:flex-start}
.finder-list button:hover,.finder-list button:focus-visible{background:#f9efeb}
.finder-list button span{flex:1}
.finder-list small{display:block;margin-top:4px}
.finder-list p{padding:20px}
.finder-trigger{border-color:var(--qiyu-line);background:var(--qiyu-surface-soft);color:var(--qiyu-muted);border-radius:var(--qiyu-radius-sm);min-height:40px}
.finder-trigger:hover{background:var(--qiyu-surface);border-color:#d6bcc4;filter:none}
.task-nav{margin:14px 0 18px}
.task-nav button.nav-button{min-height:44px;border-radius:12px;color:var(--qiyu-muted);font-weight:550;transition:background .16s,color .16s,transform .16s}
.task-nav button.nav-button:hover{background:var(--qiyu-rose-soft);color:var(--qiyu-rose);filter:none;transform:translateX(2px)}
.task-nav button.active{background:var(--qiyu-rose-soft);color:var(--qiyu-rose);box-shadow:inset 0 0 0 1px rgba(146,59,81,.08)}
.task-nav .nav-group{border-top:1px solid rgba(230,223,225,.7)}
.task-nav .nav-group summary{min-height:42px;color:var(--qiyu-muted);border-radius:10px;transition:background .16s,color .16s}
.task-nav .nav-group summary:hover{background:var(--qiyu-surface-soft);color:var(--qiyu-rose)}
.task-nav .nav-group button{min-height:40px;border-radius:10px;color:#7c7476}
.task-nav .nav-count{background:var(--qiyu-rose);border-radius:999px;min-width:22px;line-height:22px}
@media(max-width:750px){
 .task-nav button.nav-button{min-height:46px;font-size:14px}
 .task-nav .nav-group summary{min-height:46px}
}
</style>
