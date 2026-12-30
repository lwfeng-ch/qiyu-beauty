export function errorMessage(d: any, fallback = '请求未完成，请刷新重试') {
  const detail = d?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  if (Array.isArray(detail)) return detail.map((x: any) => x.msg || x.message || '参数有误').join('；')
  return fallback
}

export async function api(token: string, path: string, body?: any) {
  const r = await fetch('/api' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + token, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const d = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(errorMessage(d))
  return d
}

export async function apiText(token: string, path: string, body?: any) {
  const r = await fetch('/api' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { Authorization: 'Bearer ' + token, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) {
    const d = await r.json().catch(() => ({}))
    throw new Error(errorMessage(d))
  }
  return { text: await r.text(), type: r.headers.get('content-type') || '' }
}

export function newKey(prefix = 'ui') {
  return prefix + '-' + (crypto.randomUUID ? crypto.randomUUID() : Date.now() + '-' + Math.random().toString(16).slice(2))
}

export function fen(value: any) {
  const n = Number(value || 0)
  return (n / 100).toFixed(n % 100 ? 2 : 0)
}
