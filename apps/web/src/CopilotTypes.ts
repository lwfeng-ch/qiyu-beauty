export type Mode = 'live' | 'local'

export interface Home {
  greeting: string
  mode: Mode
  model: string
  opportunities: { title: string; detail: string; prompt: string }[]
  examples: string[]
}

export interface Action {
  id: string
  kind: string
  title: string
  detail: string
  fields?: { key: string; label: string; value: string; multiline?: boolean }[]
  button: string
  target?: string
  expired?: boolean
  dismissed?: boolean
  receipt?: Receipt
}

export interface Receipt {
  message: string
  target?: string
  taskId?: string
  actions?: Action[]
  media?: { poster?: string; video?: string; caption?: string }
}

export interface Turn {
  threadId: string
  text: string
  mode: Mode
  answer: string
  evidence: string[]
  actions: Action[]
  suggestions: string[]
  tools: string[]
}

export function messageFor(error: unknown) {
  if (error instanceof TypeError) return '暂时无法连接栖屿，请检查网络后重试。'
  return error instanceof Error ? error.message : '暂时无法获取结果，请重试。'
}
