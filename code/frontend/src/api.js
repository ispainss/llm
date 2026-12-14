const API_BASE = import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    })
  } catch {
    throw new Error('无法连接后端服务。请确认项目已启动，再重试。')
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : response.status === 422 ? '输入内容不符合要求，请检查字数和故障明细。' : `接口请求失败 (${response.status})`)
  return body
}

export const api = {
  health: () => request('/api/health'),
  summary: () => request('/api/summary'),
  reports: () => request('/api/reports?limit=100'),
  workOrders: ({ status = '', priority = '' } = {}) => {
    const params = new URLSearchParams({ limit: '100' })
    if (status) params.set('status', status)
    if (priority) params.set('priority', priority)
    return request(`/api/work-orders?${params}`)
  },
  extract: (text, { use_model } = {}) => request('/api/nlp/extract', { method: 'POST', body: JSON.stringify({ text, use_model }) }),
  search: (text, analysis) => request('/api/nlp/search', { method: 'POST', body: JSON.stringify({ text, analysis }) }),
  draft: (payload) => request('/api/nlp/draft', { method: 'POST', body: JSON.stringify(payload) }),
  saveCase: (payload) => request('/api/cases', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkOrderStatus: (id, status) => request(`/api/work-orders/${id}/status`, { method: 'POST', body: JSON.stringify({ status }) }),
}
