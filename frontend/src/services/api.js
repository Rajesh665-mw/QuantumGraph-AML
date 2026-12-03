// Thin client for the FastAPI backend. All data in the UI comes through here.
const BASE = import.meta.env.VITE_API_URL || ''

function qs(params) {
  if (!params) return ''
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.append(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function request(path, opts) {
  let res
  try {
    res = await fetch(BASE + path, { headers: { 'Content-Type': 'application/json' }, ...opts })
  } catch {
    throw new Error('Cannot reach the backend. Start it with: uvicorn app.main:app --port 8000 (from backend/).')
  }
  if (!res.ok) {
    let detail
    try { const j = await res.json(); detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch { /* ignore */ }
    throw new Error(detail || `${res.status} ${res.statusText}`)
  }
  return res.json()
}

export const api = {
  get: (path, params) => request(path + qs(params)),
  post: (path, body) => request(path, { method: 'POST', body: JSON.stringify(body || {}) }),
  url: (path, params) => BASE + path + qs(params),
}
