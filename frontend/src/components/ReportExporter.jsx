import { useState } from 'react'
import { Download, FileText, Loader2 } from 'lucide-react'
import { api } from '../services/api'
import { useApi } from '../hooks/useApi'
import { ErrorBox, Notice, Panel, ReasonList, RiskBadge } from './ui'
import { PATTERN_LABEL, fmtDate, fmtUsd } from '../utils/format'

export default function ReportExporter({ targetType = 'account', targetId = '', compact = false }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [report, setReport] = useState(null)
  const history = useApi('/api/reports')

  const generate = async (type = targetType, id = targetId) => {
    if (!id?.trim()) return
    setBusy(true); setErr(null)
    try {
      const res = await api.post('/api/reports/generate', { target_type: type, target_id: id.trim() })
      setReport(res)
      history.reload()
    } catch (e) {
      setErr(e)
    } finally {
      setBusy(false)
    }
  }

  const openReport = async (rid) => {
    setErr(null)
    try {
      setReport(await api.get(`/api/reports/${rid}`))
    } catch (e) {
      setErr(e)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold">
            {targetId ? `Investigation report for ${targetType} ${targetId}` : 'Contextual Investigation Reports'}
          </p>
          <p className="text-xs text-muted">Self-contained AML evidence package (risk score, patterns, explanation, graph, ML predictions).</p>
        </div>
        {targetId && (
          <button className="btn btn-primary" onClick={() => generate(targetType, targetId)} disabled={busy}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />} Generate report
          </button>
        )}
      </div>

      {err && <ErrorBox error={err} />}

      {report && (
        <Panel
          title={`${report.investigation_id} — ${report.target.type} ${report.target.id}`}
          subtitle={`Generated ${fmtDate(report.generated_at)}`}
          actions={
            <div className="flex flex-wrap gap-1.5">
              {[['pdf', 'PDF'], ['md', 'MD'], ['json', 'JSON']].map(([fmt, label]) => (
                <a key={fmt} className="btn h-8 px-2.5 text-xs" href={api.url(`/api/reports/${report.investigation_id}/download`, { format: fmt })}>
                  <Download className="h-3.5 w-3.5" /> {label}
                </a>
              ))}
            </div>
          }
        >
          {report.dataset?.is_synthetic && (
            <div className="mb-4"><Notice>{report.dataset.label} — {report.dataset.warning}</Notice></div>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <p className="mb-1 text-xs text-muted">Risk assessment</p>
              <div className="flex items-center gap-3">
                <span className="text-2xl font-semibold">{Math.round(report.risk.score)}/100</span>
                <RiskBadge level={report.risk.level} />
              </div>
              <ul className="mt-2 space-y-1 text-xs text-muted">
                {report.risk.components.filter((c) => c.contribution > 0).slice(0, 5).map((c) => (
                  <li key={c.key} className="flex justify-between">
                    <span>{c.label}</span><span className="text-text">{c.contribution.toFixed(1)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-1 text-xs text-muted">Detected patterns ({report.patterns.length})</p>
              {report.patterns.length ? (
                <ul className="space-y-1.5 text-xs">
                  {report.patterns.slice(0, 4).map((p) => (
                    <li key={p.pattern_id} className="rounded border border-line bg-ink/40 p-2">
                      <span className="font-medium text-text">{PATTERN_LABEL[p.pattern_type] || p.pattern_type}</span>{' '}
                      <span className="text-faint">({p.pattern_id} · risk {Math.round(p.risk_score)})</span>
                      <p className="mt-0.5 text-muted">{p.explanation}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-muted">No multi-account patterns detected.</p>
              )}
            </div>
          </div>
          {!compact && (
            <div className="mt-4 border-t border-line pt-4">
              <p className="mb-2 text-xs font-medium text-muted">Explanation</p>
              <ReasonList reasons={report.explanation.map((text) => ({ text }))} empty="No notable risk signals." />
              {report.related_accounts?.length > 0 && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {report.related_accounts.slice(0, 8).map((a) => (
                    <span key={a.account_id} className="inline-flex items-center gap-1.5 rounded border border-line px-2 py-1 text-xs">
                      {a.account_id} <RiskBadge level={a.risk_level} score={a.risk_score} />
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </Panel>
      )}

      {history.data?.length > 0 && (
        <Panel title="Recent generated reports" pad={false}>
          <div className="divide-y divide-line">
            {history.data.slice(0, 6).map((x) => (
              <div key={x.investigation_id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs hover:bg-raised/40">
                <button className="text-left" onClick={() => openReport(x.investigation_id)}>
                  <span className="font-medium text-text">{x.target.type}: {x.target.id}</span>{' '}
                  <span className="text-faint">· {x.investigation_id} · {fmtDate(x.generated_at)}</span>
                </button>
                <div className="flex items-center gap-2">
                  <RiskBadge level={x.risk.level} score={x.risk.score} />
                  {[['pdf', 'PDF'], ['md', 'MD'], ['json', 'JSON']].map(([f, l]) => (
                    <a key={f} className="rounded border border-line px-2 py-0.5 text-muted hover:border-sky hover:text-text" href={api.url(`/api/reports/${x.investigation_id}/download`, { format: f })}>{l}</a>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Panel>
      )}
    </div>
  )
}
