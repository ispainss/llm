const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : response.status === 422 ? '输入内容不符合要求，请检查长度。' : `接口请求失败 (${response.status})`)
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
  extract: (text) => request('/api/nlp/extract', { method: 'POST', body: JSON.stringify({ text }) }),
  search: (text) => request('/api/nlp/search', { method: 'POST', body: JSON.stringify({ text }) }),
  draft: (text, related_report_id, priority) => request('/api/nlp/draft', { method: 'POST', body: JSON.stringify({ text, related_report_id, priority }) }),
  saveCase: (payload) => request('/api/cases', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkOrderStatus: (id, status) => request(`/api/work-orders/${id}/status`, { method: 'POST', body: JSON.stringify({ status }) }),
}
