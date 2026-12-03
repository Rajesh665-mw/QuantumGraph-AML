export const fmtNum = (n) => (n === null || n === undefined ? '-' : Number(n).toLocaleString('en-US'))
export const fmtUsd = (n, compact = false) => {
  if (n === null || n === undefined) return '-'
  return Number(n).toLocaleString('en-US', compact ? { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 1 } : { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
}
export const fmtAmount = (n, cur) => `${Number(n).toLocaleString('en-US', { maximumFractionDigits: cur === 'JPY' ? 0 : 2 })} ${cur}`
export const fmtPct = (n, d = 1) => (n === null || n === undefined ? '-' : `${(n * 100).toFixed(d)}%`)
export const fmt3 = (n) => (n === null || n === undefined ? '-' : Number(n).toFixed(3))
export const fmtDate = (s) => (s ? new Date(s).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '-')
export const fmtDay = (s) => (s ? new Date(s).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '-')
export const RISK_COLOR = { LOW: '#34D399', MEDIUM: '#FACC15', HIGH: '#FB923C', CRITICAL: '#F43F5E' }
export const PATTERN_LABEL = {
  fan_in: 'Fan-in', fan_out: 'Fan-out', layering: 'Layering', circular: 'Circular flow',
  rapid_movement: 'Rapid movement', burst: 'Transaction burst', structuring: 'Structuring',
}
export const PATTERN_COLOR = { fan_in: '#38BDF8', fan_out: '#8B5CF6', layering: '#FB923C', circular: '#F43F5E', rapid_movement: '#FACC15', burst: '#34D399', structuring: '#94A3B8' }
