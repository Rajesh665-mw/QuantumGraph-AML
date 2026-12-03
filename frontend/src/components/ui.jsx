import { AlertTriangle, ChevronLeft, ChevronRight, Loader2, X } from 'lucide-react'
import { RISK_COLOR } from '../utils/format'

export const Panel = ({ title, subtitle, actions, children, className = '', pad = true }) => (
  <section className={`panel ${className}`}>
    {(title || actions) && (
      <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div>
          {title && <h3 className="text-sm font-semibold">{title}</h3>}
          {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </header>
    )}
    <div className={pad ? 'p-4' : ''}>{children}</div>
  </section>
)

export const PageHeader = ({ title, subtitle, actions }) => (
  <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
    <div>
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      {subtitle && <p className="mt-1 max-w-3xl text-sm text-muted">{subtitle}</p>}
    </div>
    {actions && <div className="flex items-center gap-2">{actions}</div>}
  </div>
)

export const Spinner = ({ label = 'Loading' }) => (
  <div className="flex items-center gap-2 p-6 text-sm text-muted"><Loader2 className="h-4 w-4 animate-spin" /> {label}</div>
)

export const ErrorBox = ({ error, onRetry }) => (
  <div className="flex items-start gap-3 rounded-lg border border-critical/40 bg-critical/10 p-4 text-sm">
    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-critical" />
    <div className="flex-1"><p className="font-medium">Something went wrong</p><p className="mt-1 text-muted">{error?.message || String(error)}</p></div>
    {onRetry && <button className="btn" onClick={onRetry}>Retry</button>}
  </div>
)

export const Empty = ({ children }) => <div className="p-8 text-center text-sm text-muted">{children}</div>

export const Async = ({ state, children, label }) =>
  state.loading && !state.data ? <Spinner label={label} /> : state.error ? <ErrorBox error={state.error} onRetry={state.reload} /> : state.data ? children(state.data) : null

export const RiskBadge = ({ level, score }) => (
  <span className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-medium" style={{ background: `${RISK_COLOR[level]}1f`, color: RISK_COLOR[level] }}>
    <span className="h-1.5 w-1.5 rounded-full" style={{ background: RISK_COLOR[level] }} />
    {level[0] + level.slice(1).toLowerCase()}{score !== undefined && <span className="opacity-80">{Math.round(score)}</span>}
  </span>
)

export const StatusPill = ({ suspicious }) => (
  <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${suspicious ? 'bg-critical/15 text-critical' : 'bg-line text-muted'}`}>{suspicious ? 'Suspicious' : 'Normal'}</span>
)

export const ScoreBar = ({ score, level }) => (
  <div className="flex items-center gap-2">
    <div className="h-1.5 w-20 overflow-hidden rounded-full bg-line"><div className="h-full rounded-full" style={{ width: `${score}%`, background: RISK_COLOR[level] }} /></div>
    <span className="w-8 text-right text-xs text-muted">{Math.round(score)}</span>
  </div>
)

export const Pager = ({ page, totalPages, total, onPage, pageSize }) => (
  <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-xs text-muted">
    <span>{total === 0 ? 'No results' : `${(page - 1) * pageSize + 1}-${Math.min(page * pageSize, total)} of ${total.toLocaleString('en-US')}`}</span>
    <div className="flex items-center gap-1">
      <button className="btn h-8 px-2" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
      <span className="px-2">Page {page} of {totalPages}</span>
      <button className="btn h-8 px-2" disabled={page >= totalPages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
    </div>
  </div>
)

export const Field = ({ label, children, hint }) => (
  <label className="block text-xs text-muted">
    <span className="mb-1 block">{label}</span>{children}{hint && <span className="mt-1 block text-faint">{hint}</span>}
  </label>
)

export const Select = ({ value, onChange, options, className = '' }) => (
  <select className={`input ${className}`} value={value} onChange={(e) => onChange(e.target.value)}>
    {options.map((o) => (typeof o === 'string' ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value}>{o.label}</option>))}
  </select>
)

export const Tabs = ({ tabs, value, onChange }) => (
  <div className="flex flex-wrap gap-1 rounded-lg border border-line bg-ink/60 p-1">
    {tabs.map((t) => {
      const v = t.value ?? t
      return <button key={v} onClick={() => onChange(v)} className={`rounded-md px-3 py-1.5 text-sm transition-colors ${value === v ? 'bg-raised text-text' : 'text-muted hover:text-text'}`}>{t.label ?? t}</button>
    })}
  </div>
)

export const Drawer = ({ open, onClose, title, children, width = 'max-w-xl' }) =>
  !open ? null : (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/50" onClick={onClose}>
      <aside className={`h-full w-full ${width} overflow-y-auto border-l border-line bg-panel shadow-2xl`} onClick={(e) => e.stopPropagation()}>
        <header className="sticky top-0 z-10 flex items-center justify-between border-b border-line bg-panel px-5 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          <button className="btn h-8 px-2" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </header>
        <div className="p-5">{children}</div>
      </aside>
    </div>
  )

export const Notice = ({ tone = 'amber', children }) => {
  const c = { amber: 'border-amber/40 bg-amber/10', sky: 'border-sky/40 bg-sky/10', violet: 'border-violet/40 bg-violet/10', red: 'border-critical/40 bg-critical/10' }[tone]
  return <div className={`rounded-lg border p-3 text-sm ${c}`}>{children}</div>
}

export const Stat = ({ label, value, sub }) => (
  <div><p className="text-xs text-muted">{label}</p><p className="mt-1 text-lg font-semibold">{value}</p>{sub && <p className="text-xs text-faint">{sub}</p>}</div>
)

export const ReasonList = ({ reasons, empty = 'No rule-based reasons triggered.' }) =>
  reasons?.length ? (
    <ol className="space-y-2">
      {reasons.map((r, i) => (
        <li key={i} className="flex gap-3 text-sm">
          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-raised text-xs text-muted">{i + 1}</span>
          <span>{r.text}</span>
        </li>
      ))}
    </ol>
  ) : <p className="text-sm text-muted">{empty}</p>

export const ComponentBars = ({ components }) => (
  <div className="space-y-2.5">
    {components.filter((c) => c.contribution > 0).length === 0 && <p className="text-sm text-muted">No risk signals above zero.</p>}
    {components.filter((c) => c.contribution > 0).map((c) => (
      <div key={c.key}>
        <div className="mb-1 flex justify-between text-xs"><span className="text-text">{c.label}</span><span className="text-muted">{c.contribution.toFixed(1)}</span></div>
        <div className="h-1.5 overflow-hidden rounded-full bg-line"><div className="h-full rounded-full bg-sky" style={{ width: `${Math.min(100, c.contribution * 1.2)}%` }} /></div>
      </div>
    ))}
  </div>
)
