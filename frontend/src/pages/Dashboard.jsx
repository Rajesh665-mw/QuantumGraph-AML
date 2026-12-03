import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, TriangleAlert } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../hooks/useApi'
import { Async, Notice, PageHeader, Panel, RiskBadge, ScoreBar, Select } from '../components/ui'
import { AXIS, C, GRID, TOOLTIP } from '../charts/theme'
import { PATTERN_COLOR, PATTERN_LABEL, RISK_COLOR, fmt3, fmtDate, fmtNum, fmtPct, fmtUsd } from '../utils/format'

const Kpi = ({ label, value, sub, tone }) => (
  <div className="px-4 py-3.5">
    <p className="text-xs text-muted">{label}</p>
    <p className="mt-1 text-2xl font-semibold tracking-tight" style={{ color: tone }}>{value}</p>
    {sub && <p className="mt-0.5 text-[11px] text-faint">{sub}</p>}
  </div>
)

export default function Dashboard() {
  const nav = useNavigate()
  const [bucket, setBucket] = useState('day')
  const ov = useApi('/api/dashboard/overview')
  const ch = useApi('/api/dashboard/transactions', { bucket })
  const cmp = useApi('/api/models/comparison')

  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        subtitle="System-wide overview of transaction activity, suspicious patterns, high-risk accounts, and model performance."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link className="btn" to="/network">Open Network Intelligence</Link>
            <Link className="btn btn-primary" to="/risk">Open Risk Analysis</Link>
          </div>
        }
      />

      <Async state={ov}>
        {(o) => (
          <>
            {o.dataset.is_synthetic ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber/40 bg-amber/10 px-4 py-3 text-sm">
                <div className="flex items-start gap-3">
                  <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber" />
                  <div>
                    <p className="font-semibold text-amber">DEMO MODE — Synthetic Demo Dataset</p>
                    <p className="text-xs text-muted">Synthetic transactions — not real financial data. {o.dataset.warning}.</p>
                  </div>
                </div>
                <span className="rounded-md border border-amber/30 bg-ink/50 px-2.5 py-1 text-xs text-amber">{o.dataset.mode}</span>
              </div>
            ) : (
              <Notice tone="sky">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Active provider: <strong>{o.dataset.label}</strong> ({fmtNum(o.dataset.n_transactions)} sampled txns
                    {o.dataset.validation_report ? ` from ${fmtNum(o.dataset.validation_report.total_rows_examined)} validated source rows · original prevalence ${(o.dataset.validation_report.original_prevalence * 100).toFixed(3)}%` : ''})
                  </span>
                  {o.dataset.sampling_report && (
                    <span className="rounded border border-sky/30 bg-ink/50 px-2 py-0.5 text-xs text-sky">
                      {o.dataset.sampling_report.strategy} · sample prev. {fmtPct(o.dataset.sampling_report.sample_prevalence, 2)}
                    </span>
                  )}
                </div>
              </Notice>
            )}

            <div className="panel grid grid-cols-2 divide-x divide-y divide-line overflow-hidden sm:grid-cols-3 lg:grid-cols-6 lg:divide-y-0">
              <Kpi label="Total Transactions" value={fmtNum(o.kpis.total_transactions)} sub={`${fmtUsd(o.kpis.total_volume_usd, true)} total value`} />
              <Kpi label="Total Accounts" value={fmtNum(o.kpis.total_accounts)} sub={`${fmtNum(o.kpis.suspicious_accounts)} w/ suspicious txns`} />
              <Kpi label="Suspicious Transactions" value={fmtNum(o.kpis.suspicious_transactions)} sub={`${fmtNum(o.kpis.high_risk_transactions)} high-risk (50+)`} tone="#F43F5E" />
              <Kpi label="Suspicious Rate" value={fmtPct(o.kpis.suspicious_rate)} tone="#FB923C" />
              <Kpi label="Total Suspicious Value" value={fmtUsd(o.kpis.suspicious_amount_usd, true)} tone="#8B5CF6" />
              <Kpi label="High-Risk Accounts" value={fmtNum(o.kpis.high_risk_accounts)} sub={`${fmtNum(o.kpis.critical_accounts)} critical (75+)`} tone="#FACC15" />
            </div>
          </>
        )}
      </Async>

      <Async state={ch}>
        {(c) => (
          <div className="grid gap-5 lg:grid-cols-3">
            <Panel
              title="Transaction activity over time"
              subtitle="Normal vs suspicious volume"
              className="lg:col-span-2"
              actions={
                <Select
                  className="h-8 w-28"
                  value={bucket}
                  onChange={setBucket}
                  options={[{ value: 'day', label: 'Daily' }, { value: 'hour', label: 'Hourly' }]}
                />
              }
            >
              <ResponsiveContainer width="100%" height={240}>
                <AreaChart data={c.time_series}>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="bucket" {...AXIS} minTickGap={24} />
                  <YAxis {...AXIS} width={40} />
                  <Tooltip {...TOOLTIP} />
                  <Area type="monotone" dataKey="normal" stackId="1" stroke={C.normal} fill={C.normal} fillOpacity={0.22} name="Normal" />
                  <Area type="monotone" dataKey="suspicious" stackId="1" stroke={C.suspicious} fill={C.suspicious} fillOpacity={0.48} name="Suspicious" />
                  <Legend />
                </AreaChart>
              </ResponsiveContainer>
            </Panel>

            <Panel title="Suspicious vs normal" subtitle="Share of analyzed transactions">
              <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie
                    data={[
                      { name: 'Normal', v: c.time_series.reduce((a, r) => a + r.normal, 0) },
                      { name: 'Suspicious', v: c.time_series.reduce((a, r) => a + r.suspicious, 0) },
                    ]}
                    dataKey="v"
                    nameKey="name"
                    innerRadius={58}
                    outerRadius={86}
                    paddingAngle={2}
                    stroke="none"
                  >
                    <Cell fill={C.normal} />
                    <Cell fill={C.suspicious} />
                  </Pie>
                  <Tooltip {...TOOLTIP} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </Panel>

            <Panel title="Risk distribution" subtitle="Transactions by rule-based risk level">
              <ResponsiveContainer width="100%" height={225}>
                <BarChart data={c.risk_levels}>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="name" {...AXIS} />
                  <YAxis {...AXIS} width={40} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="transactions" radius={[3, 3, 0, 0]} name="Transactions">
                    {c.risk_levels.map((d) => <Cell key={d.name} fill={RISK_COLOR[d.name]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Panel>

            <Panel title="Transaction amount distribution" subtitle="USD-equivalent bins">
              <ResponsiveContainer width="100%" height={225}>
                <BarChart data={c.amount_distribution}>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="range" {...AXIS} interval={1} fontSize={10} />
                  <YAxis {...AXIS} width={40} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="normal" stackId="a" fill={C.normal} name="Normal" />
                  <Bar dataKey="suspicious" stackId="a" fill={C.suspicious} name="Suspicious" radius={[3, 3, 0, 0]} />
                  <Legend />
                </BarChart>
              </ResponsiveContainer>
            </Panel>

            <Panel title="Suspicious pattern distribution" subtitle="Transactions inside flagged patterns">
              <ResponsiveContainer width="100%" height={225}>
                <BarChart data={c.suspicious_by_pattern.map((d) => ({ ...d, label: PATTERN_LABEL[d.name] || d.name }))} layout="vertical" margin={{ left: 16 }}>
                  <CartesianGrid {...GRID} horizontal={false} vertical />
                  <XAxis type="number" {...AXIS} />
                  <YAxis type="category" dataKey="label" {...AXIS} width={108} fontSize={11} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="transactions" radius={[0, 4, 4, 0]}>
                    {c.suspicious_by_pattern.map((d) => <Cell key={d.name} fill={PATTERN_COLOR[d.name] || C.violet} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </Panel>
          </div>
        )}
      </Async>

      <Async state={cmp}>
        {(m) => {
          const bestC = m.classical?.models?.find((x) => x.key === m.classical.best_model)
          const bestQ = m.quantum?.models?.find((x) => x.key === m.quantum.best_model)
          return (
            <Panel
              title="Model performance summary"
              subtitle="Evaluated on chronological test split (PR-AUC prioritized for class imbalance)"
              actions={
                <div className="flex gap-2">
                  <Link className="btn h-8 text-xs" to="/risk?tab=ml">Classical ML</Link>
                  <Link className="btn h-8 text-xs" to="/quantum">Quantum Lab</Link>
                </div>
              }
            >
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-lg border border-line bg-ink/40 p-3.5">
                  <p className="text-xs text-muted">Classical ML (Full Chronological Split)</p>
                  {bestC ? (
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-text">{bestC.name}</p>
                        <p className="text-xs text-muted">
                          PR-AUC <span className="text-mint">{fmt3(bestC.metrics.pr_auc)}</span> · Precision {fmt3(bestC.metrics.precision)} · Recall {fmt3(bestC.metrics.recall)} · F1 {fmt3(bestC.metrics.f1)}
                        </p>
                      </div>
                      <span className="rounded bg-mint/15 px-2 py-0.5 text-[11px] font-medium text-mint">Trained</span>
                    </div>
                  ) : (
                    <p className="mt-1 text-xs text-muted">Models not trained yet. Train in Risk Analysis.</p>
                  )}
                </div>

                <div className="rounded-lg border border-line bg-ink/40 p-3.5">
                  <p className="text-xs text-muted">Quantum Simulation (Enriched Subsample)</p>
                  {bestQ ? (
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-text">{bestQ.name}</p>
                        <p className="text-xs text-muted">
                          PR-AUC <span className="text-violet">{fmt3(bestQ.metrics.pr_auc)}</span> · F1 {fmt3(bestQ.metrics.f1)} · {m.quantum.data?.test_samples} test samples
                        </p>
                      </div>
                      <span className="rounded bg-violet/15 px-2 py-0.5 text-[11px] font-medium text-violet">Completed</span>
                    </div>
                  ) : (
                    <p className="mt-1 text-xs text-muted">
                      {m.quantum?.available ? 'No quantum simulation run yet. Launch an experiment in Quantum Lab.' : 'Quantum simulator unavailable in this Python environment.'}
                    </p>
                  )}
                </div>
              </div>
            </Panel>
          )
        }}
      </Async>

      <Async state={ov}>
        {(o) => (
          <div className="grid gap-5 lg:grid-cols-5">
            <Panel
              title="Recent alerts"
              subtitle="Click an alert to investigate in Network Intelligence or Risk Analysis"
              className="lg:col-span-3"
              pad={false}
            >
              <div className="divide-y divide-line">
                {o.recent_suspicious.map((t) => (
                  <div key={t.transaction_id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-raised/40">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">{t.transaction_id}</span>
                        <span className="text-xs text-muted">{t.sender_account} → {t.receiver_account}</span>
                        <RiskBadge level={t.risk_level} score={t.risk_score} />
                        {t.detected_pattern && (
                          <span className="rounded border border-line bg-ink/60 px-1.5 py-0.5 text-[11px] text-sky">
                            {PATTERN_LABEL[t.detected_pattern] || t.detected_pattern}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 truncate text-xs text-muted">{t.explanation}</p>
                      <p className="mt-0.5 text-[11px] text-faint">{fmtDate(t.timestamp)} · {fmtUsd(t.amount_usd)}</p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button className="btn h-7 px-2.5 text-xs" onClick={() => nav(`/network?tx=${t.transaction_id}`)}>
                        Graph <ArrowRight className="h-3 w-3" />
                      </button>
                      <button className="btn h-7 px-2.5 text-xs" onClick={() => nav(`/risk?tx=${t.transaction_id}`)}>
                        Risk
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Top risk accounts" subtitle="Highest rule-based risk scores" className="lg:col-span-2" pad={false}>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr>
                      <th className="th">Account</th>
                      <th className="th">Bank</th>
                      <th className="th">Risk</th>
                      <th className="th">Level</th>
                    </tr>
                  </thead>
                  <tbody>
                    {o.top_suspicious_accounts.map((a) => (
                      <tr key={a.account_id} className="cursor-pointer border-t border-line hover:bg-raised/50" onClick={() => nav(`/network?account=${a.account_id}`)}>
                        <td className="td font-medium text-sky">{a.account_id}</td>
                        <td className="td text-muted">{a.bank}</td>
                        <td className="td"><ScoreBar score={a.risk_score} level={a.risk_level} /></td>
                        <td className="td"><RiskBadge level={a.risk_level} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>
        )}
      </Async>
    </div>
  )
}
