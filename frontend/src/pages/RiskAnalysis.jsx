import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowRight, FileText, Loader2, Play, Search } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { Async, ComponentBars, Drawer, ErrorBox, Notice, Pager, PageHeader, Panel, ReasonList, RiskBadge, ScoreBar, Select, StatusPill, Tabs } from '../components/ui'
import { Confusion, MetricsTable } from '../components/Metrics'
import { Contributions, MlPrediction } from '../components/TransactionDetail'
import ReportExporter from '../components/ReportExporter'
import { QuantumTargetComparePanel } from '../components/QuantumWidgets'
import { AXIS, GRID, MODEL_COLORS, TOOLTIP } from '../charts/theme'
import { PATTERN_LABEL, RISK_COLOR, fmtDate, fmtNum, fmtPct, fmtUsd } from '../utils/format'

const curve = (models, kind) => {
  const pts = {}
  models.forEach((m) => {
    const c = m.metrics[kind === 'roc' ? 'roc_curve' : 'pr_curve']
    const [xs, ys] = kind === 'roc' ? [c.fpr, c.tpr] : [c.recall, c.precision]
    xs.forEach((x, i) => { (pts[x] ||= { x })[m.key] = ys[i] })
  })
  return Object.values(pts).sort((a, b) => a.x - b.x)
}

function TransactionRiskPanel({ txId, onSelectAccount, onExportReport }) {
  const st = useApi(`/api/explainability/${txId}`)
  return (
    <Async state={st} label={`Analyzing ${txId}`}>
      {(d) => {
        const t = d.transaction
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <h3 className="text-lg font-semibold">{txId}</h3>
                <RiskBadge level={d.risk.risk_level} score={d.risk.risk_score} />
                <StatusPill suspicious={t.is_suspicious} />
                <span className="text-xs text-muted">{fmtUsd(t.amount_usd)} · {fmtDate(t.timestamp)}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link className="btn h-8 text-xs" to={`/network?tx=${txId}`}>
                  Investigate in Network <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <button className="btn btn-primary h-8 text-xs" onClick={() => onExportReport('transaction', txId)}>
                  <FileText className="h-3.5 w-3.5" /> Export Risk Report
                </button>
              </div>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <Panel title="Rule-Based Risk Score" subtitle="Deterministic engine from computed features and patterns">
                <div className="mb-4 flex items-end gap-3">
                  <span className="text-3xl font-semibold" style={{ color: RISK_COLOR[d.risk.risk_level] }}>{Math.round(d.risk.risk_score)}</span>
                  <span className="pb-1 text-xs text-muted">/ 100 · <RiskBadge level={d.risk.risk_level} /></span>
                </div>
                <p className="mb-2 text-xs font-medium text-muted">Contributing reasons</p>
                <ReasonList reasons={d.reasons} empty="No rule-based risk signals triggered." />
                <div className="mt-4">
                  <p className="mb-2 text-xs font-medium text-muted">Risk factor breakdown</p>
                  <ComponentBars components={d.risk.components} />
                </div>
                {d.patterns.length > 0 && (
                  <div className="mt-4 space-y-1.5 border-t border-line pt-3">
                    <p className="text-xs font-medium text-muted">Detected patterns</p>
                    {d.patterns.map((p) => (
                      <div key={p.pattern_id} className="rounded border border-line bg-ink/40 p-2 text-xs">
                        <span className="font-medium text-sky">{PATTERN_LABEL[p.pattern_type]} {p.pattern_id}</span> · risk {Math.round(p.risk_score)}
                        <p className="mt-0.5 text-muted">{p.explanation}</p>
                      </div>
                    ))}
                  </div>
                )}
              </Panel>

              <Panel title="Machine Learning Prediction" subtitle="Trained classical models (Logistic Regression, Random Forest, Gradient Boosting)">
                <MlPrediction ml={d.ml_prediction} />
                <div className="mt-4 border-t border-line pt-4">
                  <p className="mb-1 text-xs font-medium text-muted">Logistic Regression feature contributions (red raises suspicion)</p>
                  <Contributions items={d.ml_contributions} />
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-3 text-xs">
                  {[['Sender', d.sender], ['Receiver', d.receiver]].map(([k, a]) => (
                    <button key={k} onClick={() => onSelectAccount(a.account_id)} className="rounded-lg border border-line bg-ink/40 p-2.5 text-left hover:border-sky">
                      <p className="text-muted">{k}</p>
                      <p className="font-semibold text-sky">{a.account_id}</p>
                      <div className="mt-1"><RiskBadge level={a.risk_level} score={a.risk_score} /></div>
                    </button>
                  ))}
                </div>
              </Panel>
            </div>

            <QuantumTargetComparePanel targetType="transaction" targetId={txId} />
          </div>
        )
      }}
    </Async>
  )
}

function AccountRiskPanel({ accountId, onSelectTx, onExportReport }) {
  const st = useApi(`/api/explainability/account/${accountId}`)
  const txs = useApi(`/api/accounts/${accountId}/transactions`, { page: 1, page_size: 5 })
  return (
    <Async state={st} label={`Analyzing ${accountId}`}>
      {(d) => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h3 className="text-lg font-semibold">{accountId}</h3>
              <RiskBadge level={d.risk_level} score={d.risk_score} />
            </div>
            <div className="flex flex-wrap gap-2">
              <Link className="btn h-8 text-xs" to={`/network?account=${accountId}`}>
                Investigate in Network <ArrowRight className="h-3.5 w-3.5" />
              </Link>
              <button className="btn btn-primary h-8 text-xs" onClick={() => onExportReport('account', accountId)}>
                <FileText className="h-3.5 w-3.5" /> Export Risk Report
              </button>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Rule-Based Risk Score" subtitle="Deterministic noisy-OR score from graph & behavioural features">
              <div className="mb-4 flex items-end gap-3">
                <span className="text-3xl font-semibold" style={{ color: RISK_COLOR[d.risk_level] }}>{Math.round(d.risk_score)}</span>
                <span className="pb-1 text-xs text-muted">/ 100 · <RiskBadge level={d.risk_level} /></span>
              </div>
              <ReasonList reasons={d.reasons} empty="No notable rule-based risk signals." />
              <div className="mt-4">
                <p className="mb-2 text-xs font-medium text-muted">Factor contributions</p>
                <ComponentBars components={d.components} />
              </div>
            </Panel>

            <div className="space-y-5">
              <Panel title="Account behaviour indicators">
                <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                  {[
                    ['Transactions', d.behaviour.tx_count],
                    ['Velocity / day', d.behaviour.velocity_per_day.toFixed(1)],
                    ['Max in 1 hour', d.behaviour.max_burst_1h],
                    ['Pass-through', `${Math.round(d.behaviour.pass_through * 100)}%`],
                    ['Counterparties', d.behaviour.unique_counterparties],
                    ['PageRank', d.behaviour.pagerank.toFixed(4)],
                  ].map(([k, v]) => (
                    <div key={k} className="rounded-lg border border-line bg-ink/40 p-2.5">
                      <p className="text-[11px] text-muted">{k}</p>
                      <p className="mt-0.5 text-base font-semibold">{v}</p>
                    </div>
                  ))}
                </div>
              </Panel>

              <Panel title="Detected patterns & recent transactions" subtitle="Click a transaction to see ML classification" pad={false}>
                {d.patterns?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 border-b border-line px-4 py-2.5">
                    {d.patterns.map((p) => (
                      <Link key={p.pattern_id} to={`/network?view=${p.pattern_type}&pattern=${p.pattern_id}`} className="rounded border border-line px-2 py-0.5 text-xs text-sky hover:border-sky">
                        {PATTERN_LABEL[p.pattern_type]} · {Math.round(p.risk_score)}
                      </Link>
                    ))}
                  </div>
                )}
                <Async state={txs}>
                  {(t) => (
                    <div className="divide-y divide-line">
                      {t.items.map((x) => (
                        <button key={x.transaction_id} onClick={() => onSelectTx(x.transaction_id)} className="flex w-full items-center justify-between px-4 py-2 text-left text-xs hover:bg-raised/50">
                          <span><strong className="text-sky">{x.transaction_id}</strong> · {fmtUsd(x.amount_usd)} · {fmtDate(x.timestamp)}</span>
                          <RiskBadge level={x.risk_level} score={x.risk_score} />
                        </button>
                      ))}
                    </div>
                  )}
                </Async>
              </Panel>
            </div>
          </div>

          <QuantumTargetComparePanel targetType="account" targetId={accountId} />
        </div>
      )}
    </Async>
  )
}

export default function RiskAnalysis() {
  const [sp, setSp] = useSearchParams()
  const [tab, setTab] = useState(sp.get('tab') || 'scoring')
  const [mode, setMode] = useState(sp.get('tx') ? 'transaction' : 'account')
  const [input, setInput] = useState(sp.get('tx') || sp.get('account') || '')
  const [target, setTarget] = useState(() => (sp.get('tx') ? { kind: 'transaction', id: sp.get('tx') } : sp.get('account') ? { kind: 'account', id: sp.get('account') } : null))

  const [level, setLevel] = useState('')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState(false)
  const [mlErr, setMlErr] = useState(null)
  const [seed, setSeed] = useState('42')
  const [imp, setImp] = useState('random_forest')
  const [reportTarget, setReportTarget] = useState(null)

  const sum = useApi('/api/analysis/summary')
  const list = useApi('/api/accounts', { risk_level: level, sort_by: 'risk_score', page, page_size: 10 })
  const sampleTx = useApi('/api/transactions', { suspicious: 'true', sort_by: 'risk_score', page_size: 4 })
  const mlRes = useApi('/api/ml/results')
  const glob = useApi('/api/explainability/global/importance')

  useEffect(() => {
    const tx = sp.get('tx')
    const acct = sp.get('account')
    const t = sp.get('tab')
    if (t) setTab(t)
    if (tx) { setMode('transaction'); setInput(tx); setTarget({ kind: 'transaction', id: tx }) }
    else if (acct) { setMode('account'); setInput(acct); setTarget({ kind: 'account', id: acct }) }
  }, [sp])

  const inspect = (kind, id) => {
    const cleanId = id.trim().toUpperCase()
    if (!cleanId) return
    setMode(kind)
    setInput(cleanId)
    setTarget({ kind, id: cleanId })
    setSp(kind === 'transaction' ? { tx: cleanId } : { account: cleanId })
  }

  const trainMl = async () => {
    setBusy(true); setMlErr(null)
    try {
      await api.post('/api/ml/train', { seed: Number(seed) || 42 })
      mlRes.reload()
      glob.reload()
    } catch (e) {
      setMlErr(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Risk Analysis"
        subtitle="Rule-based risk scoring, classical ML classification, and feature-grounded explainability in one workflow."
      />

      {/* Investigation Target Bar */}
      <Panel title="Investigate account or transaction" subtitle="Compare deterministic rule-based scores against trained ML predictions">
        <div className="flex flex-wrap items-center gap-3">
          <Tabs
            tabs={[{ value: 'account', label: 'Account' }, { value: 'transaction', label: 'Transaction' }]}
            value={mode}
            onChange={(m) => { setMode(m); setInput('') }}
          />
          <form className="flex flex-1 flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); inspect(mode, input) }}>
            <div className="relative min-w-[220px] flex-1 sm:max-w-xs">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-faint" />
              <input
                className="input pl-9"
                placeholder={mode === 'transaction' ? 'Transaction ID, e.g. TX000123' : 'Account ID, e.g. ACC0042'}
                value={input}
                onChange={(e) => setInput(e.target.value)}
              />
            </div>
            <button className="btn btn-primary">Analyze</button>
          </form>

          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-muted">Quick pick:</span>
            {mode === 'transaction'
              ? sampleTx.data?.items?.map((t) => (
                  <button key={t.transaction_id} onClick={() => inspect('transaction', t.transaction_id)} className="rounded border border-line px-2 py-1 text-sky hover:border-sky">
                    {t.transaction_id}
                  </button>
                ))
              : list.data?.items?.slice(0, 4).map((a) => (
                  <button key={a.account_id} onClick={() => inspect('account', a.account_id)} className="rounded border border-line px-2 py-1 text-sky hover:border-sky">
                    {a.account_id} ({Math.round(a.risk_score)})
                  </button>
                ))}
          </div>
        </div>

        {target && (
          <div className="mt-5 border-t border-line pt-5">
            {target.kind === 'transaction' ? (
              <TransactionRiskPanel
                txId={target.id}
                onSelectAccount={(id) => inspect('account', id)}
                onExportReport={(type, id) => setReportTarget({ type, id })}
              />
            ) : (
              <AccountRiskPanel
                accountId={target.id}
                onSelectTx={(id) => inspect('transaction', id)}
                onExportReport={(type, id) => setReportTarget({ type, id })}
              />
            )}
          </div>
        )}
      </Panel>

      {/* Portfolio Tabs */}
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { value: 'scoring', label: 'Rule-Based Risk Scoring' },
          { value: 'ml', label: 'Classical ML Models' },
          { value: 'explain', label: 'Global Explainability' },
        ]}
      />

      {tab === 'scoring' && (
        <div className="space-y-5">
          <Async state={sum}>
            {(s) => (
              <div className="grid gap-5 lg:grid-cols-3">
                <Panel title="Accounts by risk level">
                  <div className="space-y-2.5">
                    {s.levels.map((l) => (
                      <button
                        key={l.level}
                        onClick={() => { setLevel(level === l.level ? '' : l.level); setPage(1) }}
                        className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left transition-colors ${level === l.level ? 'border-sky bg-raised/70' : 'border-line hover:border-sky/60'}`}
                      >
                        <RiskBadge level={l.level} />
                        <span className="text-lg font-semibold">{l.accounts}</span>
                      </button>
                    ))}
                  </div>
                </Panel>
                <Panel title="Score distribution (0–100)" subtitle="Accounts per 10-point band" className="lg:col-span-2">
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={s.score_histogram}>
                      <CartesianGrid {...GRID} />
                      <XAxis dataKey="bucket" {...AXIS} />
                      <YAxis {...AXIS} width={34} />
                      <Tooltip {...TOOLTIP} />
                      <Bar dataKey="accounts" radius={[3, 3, 0, 0]}>
                        {s.score_histogram.map((_, i) => <Cell key={i} fill={RISK_COLOR[i >= 7 ? 'CRITICAL' : i >= 5 ? 'HIGH' : i >= 2 ? 'MEDIUM' : 'LOW']} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </Panel>
              </div>
            )}
          </Async>

          <Panel
            title="Highest-risk accounts"
            subtitle="Click Analyze to inspect rule-based breakdown and behaviour indicators"
            pad={false}
            actions={
              <Select
                className="h-8 w-36"
                value={level}
                onChange={(v) => { setLevel(v); setPage(1) }}
                options={[{ value: '', label: 'All levels' }, ...['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((l) => ({ value: l, label: l[0] + l.slice(1).toLowerCase() }))]}
              />
            }
          >
            <Async state={list}>
              {(l) => (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead>
                        <tr>
                          <th className="th">Account</th>
                          <th className="th">Bank</th>
                          <th className="th">Score</th>
                          <th className="th">Level</th>
                          <th className="th">Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {l.items.map((a) => (
                          <tr key={a.account_id} className="border-t border-line hover:bg-raised/50">
                            <td className="td font-medium text-sky">{a.account_id}</td>
                            <td className="td text-muted">{a.bank}</td>
                            <td className="td"><ScoreBar score={a.risk_score} level={a.risk_level} /></td>
                            <td className="td"><RiskBadge level={a.risk_level} /></td>
                            <td className="td">
                              <div className="flex gap-1.5">
                                <button className="btn h-7 px-2 text-xs" onClick={() => inspect('account', a.account_id)}>Analyze</button>
                                <Link className="btn h-7 px-2 text-xs" to={`/network?account=${a.account_id}`}>Graph</Link>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <Pager page={l.page} totalPages={l.total_pages} total={l.total} pageSize={l.page_size} onPage={setPage} />
                </>
              )}
            </Async>
          </Panel>
          <Async state={sum}>{(s) => <Notice tone="sky">{s.method}</Notice>}</Async>
        </div>
      )}

      {tab === 'ml' && (
        <div className="space-y-5">
          <Panel
            title="Classical ML training & evaluation"
            subtitle="Logistic Regression, Random Forest & Gradient Boosting on graph-aware features (chronological split)"
            actions={
              <div className="flex items-center gap-2">
                <input className="input h-8 w-20" value={seed} onChange={(e) => setSeed(e.target.value)} aria-label="Random seed" title="Random seed" />
                <button className="btn btn-primary h-8" onClick={trainMl} disabled={busy}>
                  {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />} {busy ? 'Training' : 'Retrain models'}
                </button>
              </div>
            }
          >
            {mlErr && <div className="mb-4"><ErrorBox error={mlErr} /></div>}
            <Async state={mlRes}>
              {(r) => !r.trained ? <Notice tone="sky">{r.message}</Notice> : (
                <div className="space-y-5">
                  {r.is_synthetic && <Notice>Trained on synthetic data — metrics verify pipeline correctness, not real-world fraud detection quality.</Notice>}
                  <div className="grid gap-4 rounded-lg border border-line bg-ink/40 p-3.5 text-sm sm:grid-cols-4">
                    <div><p className="text-xs text-muted">Split</p><p className="font-medium">Test from {fmtDate(r.split.cut_time)}</p></div>
                    <div><p className="text-xs text-muted">Train</p><p className="font-medium">{fmtNum(r.split.train_size)} ({fmtNum(r.split.train_positives)} pos)</p></div>
                    <div><p className="text-xs text-muted">Test</p><p className="font-medium">{fmtNum(r.split.test_size)} ({fmtNum(r.split.test_positives)} pos)</p></div>
                    <div><p className="text-xs text-muted">Test prevalence</p><p className="font-medium">{fmtPct(r.split.test_prevalence)} (PR-AUC prioritised)</p></div>
                  </div>
                  <MetricsTable models={r.models} highlight={r.best_model} />
                </div>
              )}
            </Async>
          </Panel>

          <Async state={mlRes}>
            {(r) => r.trained && (
              <>
                <div className="grid gap-5 lg:grid-cols-2">
                  <Panel title="Precision-Recall curves">
                    <ResponsiveContainer width="100%" height={260}>
                      <LineChart data={curve(r.models, 'pr')}>
                        <CartesianGrid {...GRID} />
                        <XAxis dataKey="x" type="number" domain={[0, 1]} {...AXIS} />
                        <YAxis domain={[0, 1]} {...AXIS} width={34} />
                        <Tooltip {...TOOLTIP} formatter={(v) => Number(v).toFixed(3)} />
                        <Legend verticalAlign="top" />
                        {r.models.map((m, i) => <Line key={m.key} dataKey={m.key} name={m.name} stroke={MODEL_COLORS[i]} dot={false} strokeWidth={2} connectNulls />)}
                      </LineChart>
                    </ResponsiveContainer>
                  </Panel>
                  <Panel title="ROC curves">
                    <ResponsiveContainer width="100%" height={260}>
                      <LineChart data={curve(r.models, 'roc')}>
                        <CartesianGrid {...GRID} />
                        <XAxis dataKey="x" type="number" domain={[0, 1]} {...AXIS} />
                        <YAxis domain={[0, 1]} {...AXIS} width={34} />
                        <Tooltip {...TOOLTIP} formatter={(v) => Number(v).toFixed(3)} />
                        <Legend verticalAlign="top" />
                        {r.models.map((m, i) => <Line key={m.key} dataKey={m.key} name={m.name} stroke={MODEL_COLORS[i]} dot={false} strokeWidth={2} connectNulls />)}
                      </LineChart>
                    </ResponsiveContainer>
                  </Panel>
                </div>

                <Panel title="Confusion matrices" subtitle="At each model's validation-tuned threshold">
                  <div className="grid gap-6 md:grid-cols-3">{r.models.map((m) => <Confusion key={m.key} name={m.name} c={m.metrics.confusion} />)}</div>
                </Panel>

                <Panel title="Limitations">
                  <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
                </Panel>
              </>
            )}
          </Async>
        </div>
      )}

      {tab === 'explain' && (
        <Async state={glob}>
          {(g) => (
            <div className="grid gap-5 lg:grid-cols-2">
              <Panel title="Global risk engine factors" subtitle="Average factor value among accounts scoring 50+ vs all accounts" pad={false}>
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead><tr><th className="th">Factor</th><th className="th">Strength</th><th className="th">Flagged avg</th><th className="th">All avg</th></tr></thead>
                    <tbody>
                      {g.risk_components.map((c) => (
                        <tr key={c.key} className="border-t border-line">
                          <td className="td whitespace-normal">{c.label}</td>
                          <td className="td text-muted">{c.strength}</td>
                          <td className="td font-medium">{c.mean_value_flagged.toFixed(2)}</td>
                          <td className="td text-muted">{c.mean_value_all.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
              <Panel
                title="Global ML feature importance"
                actions={g.ml.length > 0 && <Select className="h-8 w-48" value={imp} onChange={setImp} options={g.ml.map((m) => ({ value: m.key, label: m.name }))} />}
              >
                {!g.ml_trained ? <p className="text-sm text-muted">Train classical ML models first to inspect feature importance.</p> : (
                  <ResponsiveContainer width="100%" height={360}>
                    <BarChart data={(g.ml.find((m) => m.key === imp) || g.ml[0]).importance.slice(0, 12)} layout="vertical" margin={{ left: 40 }}>
                      <CartesianGrid {...GRID} horizontal={false} vertical />
                      <XAxis type="number" {...AXIS} />
                      <YAxis type="category" dataKey="label" width={210} {...AXIS} fontSize={10} />
                      <Tooltip {...TOOLTIP} />
                      <Bar dataKey="value" fill="#8B5CF6" radius={[0, 4, 4, 0]} name="Importance" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </Panel>
            </div>
          )}
        </Async>
      )}

      <Drawer
        open={!!reportTarget}
        onClose={() => setReportTarget(null)}
        title={reportTarget ? `Risk Report (${reportTarget.type} ${reportTarget.id})` : 'Risk Report'}
        width="max-w-2xl"
      >
        {reportTarget && <ReportExporter targetType={reportTarget.type} targetId={reportTarget.id} />}
      </Drawer>
    </div>
  )
}
