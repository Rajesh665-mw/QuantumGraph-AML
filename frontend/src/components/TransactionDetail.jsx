import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Async, ComponentBars, Notice, ReasonList, RiskBadge, StatusPill } from './ui'
import { AXIS, GRID, TOOLTIP } from '../charts/theme'
import { useApi } from '../hooks/useApi'
import { PATTERN_LABEL, fmtAmount, fmtDate, fmtUsd } from '../utils/format'

export function MlPrediction({ ml }) {
  if (!ml) return <p className="text-sm text-muted">Models not trained yet - train them in the Machine Learning Lab.</p>
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted">Scored in the {ml.split} period of the chronological split.</p>
      {ml.models.map((m) => (
        <div key={m.key} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
          <span>{m.name}</span><span className="flex items-center gap-3"><span className="text-muted">p = {m.probability.toFixed(3)}</span>
            <span className={m.predicted_suspicious ? 'text-critical' : 'text-mint'}>{m.predicted_suspicious ? 'Suspicious' : 'Normal'}</span></span>
        </div>
      ))}
    </div>
  )
}

export function Contributions({ items }) {
  if (!items?.length) return <p className="text-sm text-muted">No contributions available (train the models first).</p>
  const data = items.map((i) => ({ ...i, v: i.contribution }))
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, items.length * 30)}>
      <BarChart data={data} layout="vertical" margin={{ left: 30 }}><CartesianGrid {...GRID} horizontal={false} vertical /><XAxis type="number" {...AXIS} /><YAxis type="category" dataKey="label" {...AXIS} width={190} fontSize={10} />
        <Tooltip {...TOOLTIP} formatter={(v, n, p) => [`${v} (value ${p.payload.value})`, 'Contribution']} />
        <Bar dataKey="v" radius={3}>{data.map((d, i) => <Cell key={i} fill={d.v >= 0 ? '#F43F5E' : '#34D399'} />)}</Bar></BarChart>
    </ResponsiveContainer>
  )
}

export default function TransactionDetail({ txId, onNavigate }) {
  const st = useApi(`/api/transactions/${txId}`)
  return (
    <Async state={st}>{(d) => {
      const t = d.transaction
      return (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2"><RiskBadge level={d.risk.risk_level} score={d.risk.risk_score} /><StatusPill suspicious={t.is_suspicious} /></div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            {[['Transaction', t.transaction_id], ['Timestamp', fmtDate(t.timestamp)], ['Amount', fmtAmount(t.amount, t.currency)], ['USD equivalent', fmtUsd(t.amount_usd)], ['Payment method', t.payment_method], ['Banks', `${t.sender_bank} to ${t.receiver_bank}`]].map(([k, v]) => (
              <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="mt-0.5 font-medium">{v}</dd></div>))}
            {[['Sender', d.sender], ['Receiver', d.receiver]].map(([k, a]) => (
              <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="mt-0.5 flex items-center gap-2"><Link className="font-medium text-sky hover:underline" to={`/network?account=${a.account_id}`} onClick={onNavigate}>{a.account_id}</Link><RiskBadge level={a.risk_level} score={a.risk_score} /></dd></div>))}
          </dl>
          <div><h4 className="mb-2 text-sm font-semibold">Why this transaction scores {Math.round(d.risk.risk_score)}</h4><ReasonList reasons={d.reasons} empty="No rule-based risk signals for this transaction." /></div>
          <div><h4 className="mb-2 text-sm font-semibold">Risk components</h4><ComponentBars components={d.risk.components} /></div>
          <div><h4 className="mb-2 text-sm font-semibold">Graph pattern</h4><p className="text-sm text-muted">{d.graph_explanation}</p>
            {d.patterns.map((p) => <p key={p.pattern_id} className="mt-1 text-xs"><Link className="text-sky hover:underline" to={`/network?view=${p.pattern_type}&pattern=${p.pattern_id}`} onClick={onNavigate}>{PATTERN_LABEL[p.pattern_type]} {p.pattern_id}</Link> - risk {Math.round(p.risk_score)}, confidence {p.confidence}</p>)}</div>
          <div><h4 className="mb-2 text-sm font-semibold">ML prediction</h4><MlPrediction ml={d.ml_prediction} /></div>
          <Notice tone="sky">{d.note}</Notice>
          <div className="flex flex-wrap gap-2">
            <Link className="btn" to={`/network?account=${t.sender_account}`} onClick={onNavigate}>Open sender in network</Link>
            <Link className="btn btn-primary" to={`/risk?tx=${t.transaction_id}`} onClick={onNavigate}>Deep risk & ML analysis</Link>
          </div>
        </div>
      )
    }}</Async>
  )
}
