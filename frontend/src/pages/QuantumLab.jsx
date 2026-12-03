import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Atom, Download, Eye, History, Loader2, RotateCw, Square, TriangleAlert } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi } from '../hooks/useApi'
import { useDataset } from '../context/DatasetContext'
import { api } from '../services/api'
import { Async, ErrorBox, Field, Notice, PageHeader, Panel, Select } from '../components/ui'
import { Confusion, MetricsTable } from '../components/Metrics'
import { AXIS, GRID, MODEL_COLORS, TOOLTIP } from '../charts/theme'
import { fmt3, fmtDate, fmtNum, fmtPct } from '../utils/format'

const PIPELINE = [
  'Dataset Selection',
  'Feature Selection',
  'Feature Scaling & PCA',
  'Quantum Feature Encoding',
  'Quantum / Hybrid Model',
  'Evaluation & Curves',
  'Classical vs Quantum Comparison',
]

const METRICS = [
  ['precision', 'Precision'],
  ['recall', 'Recall'],
  ['f1', 'F1'],
  ['pr_auc', 'PR-AUC'],
  ['roc_auc', 'ROC-AUC'],
  ['accuracy', 'Accuracy'],
]

const chartData = (models) =>
  METRICS.map(([k, label]) => ({
    metric: label,
    ...Object.fromEntries(models.map((m) => [m.name, m.metrics[k] ?? 0])),
  }))

const curveData = (models, kind) => {
  const pts = {}
  models.forEach((m) => {
    const c = m.metrics[kind === 'roc' ? 'roc_curve' : 'pr_curve']
    if (!c) return
    const [xs, ys] = kind === 'roc' ? [c.fpr, c.tpr] : [c.recall, c.precision]
    xs.forEach((x, i) => { (pts[x] ||= { x })[m.key] = ys[i] })
  })
  return Object.values(pts).sort((a, b) => a.x - b.x)
}

export default function QuantumLab() {
  const { info: ds } = useDataset()
  const st = useApi('/api/quantum/results')
  const cmp = useApi('/api/models/comparison')
  const [cfg, setCfg] = useState(null)
  const [err, setErr] = useState(null)
  const [viewedRun, setViewedRun] = useState(null)
  const running = st.data?.status === 'running'

  useEffect(() => {
    if (st.data && !cfg) setCfg(st.data.defaults)
  }, [st.data, cfg])

  useEffect(() => {
    if (!running) return undefined
    const t = setInterval(() => {
      st.reload()
      cmp.reload()
    }, 1500)
    return () => clearInterval(t)
  }, [running, st.reload, cmp.reload])

  const liveWarnings = useMemo(() => {
    if (!cfg) return []
    const w = []
    if (cfg.n_qubits >= 5) w.push(`${cfg.n_qubits} qubits simulate ${2 ** cfg.n_qubits} statevector amplitudes on CPU; runtime will increase.`)
    if (cfg.train_size >= 180) w.push(`Train size ${cfg.train_size} evaluates a ${cfg.train_size}x${cfg.train_size} quantum kernel matrix.`)
    if (cfg.run_vqc && cfg.vqc_maxiter >= 60) w.push(`VQC with ${cfg.vqc_maxiter} optimizer iterations can take 30–90+ seconds on CPU.`)
    if ((cfg.top_k_features ?? 12) > cfg.n_qubits) w.push(`${cfg.top_k_features ?? 12} selected features are projected via PCA into ${cfg.n_qubits} qubit angles (no silent truncation).`)
    return w
  }, [cfg])

  const run = async (overrideCfg = null) => {
    setErr(null)
    setViewedRun(null)
    try {
      await api.post('/api/quantum/run', overrideCfg || cfg)
      st.reload()
    } catch (e) {
      setErr(e)
    }
  }

  const cancel = async () => {
    setErr(null)
    try {
      await api.post('/api/quantum/cancel', {})
      st.reload()
    } catch (e) {
      setErr(e)
    }
  }

  const openHistoryRun = async (runId) => {
    setErr(null)
    try {
      const item = await api.get(`/api/quantum/history/${runId}`)
      setViewedRun(item)
    } catch (e) {
      setErr(e)
    }
  }

  const num = (k) => (e) => setCfg((c) => ({ ...c, [k]: Number(e.target.value) }))
  const activeResult = viewedRun || (st.data?.status === 'finished' ? st.data.result : null)
  const activeRunId = viewedRun?.run_id || st.data?.result?.experiment_id || ''

  return (
    <div className="space-y-5">
      <PageHeader
        title="Quantum Lab"
        subtitle="Hybrid quantum-classical AML research workbench: Quantum Kernel SVM, VQC, and Quantum-Circuit Hybrid models compared fairly against classical baselines on CPU simulation."
        actions={
          activeResult && (
            <div className="flex flex-wrap gap-2">
              {[['pdf', 'PDF'], ['md', 'MD'], ['json', 'JSON']].map(([fmt, label]) => (
                <a key={fmt} className="btn h-8 text-xs" href={api.url('/api/quantum/export', { format: fmt, run_id: activeRunId || undefined })}>
                  <Download className="h-3.5 w-3.5" /> Export {label}
                </a>
              ))}
            </div>
          )
        }
      />

      {/* Visual Experiment Workflow */}
      <Panel title="Experiment workflow" subtitle="Preprocessing fitted strictly on the training subset to prevent leakage">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {PIPELINE.map((step, i) => (
            <div key={step} className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-ink/60 px-2.5 py-1.5 text-text">
                <span className="flex h-4 w-4 items-center justify-center rounded-full bg-violet/20 text-[10px] font-semibold text-violet">{i + 1}</span>
                {step}
              </span>
              {i < PIPELINE.length - 1 && <span className="text-faint">→</span>}
            </div>
          ))}
        </div>
      </Panel>

      {err && <ErrorBox error={err} />}

      <Async state={st}>
        {(s) => (
          <div className="space-y-5">
            {/* Quantum Transparency */}
            {!s.availability.available ? (
              <Notice tone="red">
                <p className="font-semibold">Quantum Simulation Unavailable</p>
                <p className="mt-1 text-xs text-muted">{s.availability.reason}</p>
                <p className="mt-1 text-xs text-muted">Activate the Python 3.11 environment (`backend\.venv`) to enable Qiskit Aer and Qiskit Machine Learning. Classical AML features remain fully operational.</p>
              </Notice>
            ) : (
              <Notice tone="violet">
                <p className="font-semibold">LOCAL QUANTUM SIMULATION — Qiskit Aer & Statevector Simulator (CPU)</p>
                <p className="mt-0.5 text-xs text-muted">
                  Qiskit {s.availability.versions.qiskit} · Qiskit Aer {s.availability.versions.qiskit_aer} · Qiskit ML {s.availability.versions.qiskit_machine_learning}.
                  All quantum circuits execute on local CPU simulators—not physical IBM Quantum hardware—and no quantum advantage is claimed.
                </p>
              </Notice>
            )}

            {/* Experiment Controls */}
            <Panel
              title="Experiment configuration"
              subtitle={`Active dataset: ${ds?.label || 'Loading...'} (${fmtNum(ds?.n_transactions)} txns${ds?.sampling_report ? `, ${ds.sampling_report.strategy}` : ''}) · ${ds?.is_synthetic ? 'SYNTHETIC DATA — GENERATED FOR DEMONSTRATION AND EXPERIMENTATION' : `IBM HI-Small (${fmtNum(ds?.n_suspicious)} positives, ${(Number(ds?.prevalence || 0) * 100).toFixed(2)}% active prevalence)`}`}
            >
              {cfg && (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
                  <Field label={`Qubits (${s.limits.n_qubits.join('–')})`}>
                    <input className="input" type="number" min={s.limits.n_qubits[0]} max={s.limits.n_qubits[1]} value={cfg.n_qubits} onChange={num('n_qubits')} />
                  </Field>
                  <Field label={`Selected features (${s.limits.top_k_features?.join('–') || '4–24'})`}>
                    <input className="input" type="number" min={s.limits.top_k_features?.[0] || 4} max={s.limits.top_k_features?.[1] || 24} value={cfg.top_k_features ?? 12} onChange={num('top_k_features')} />
                  </Field>
                  <Field label={`Train samples (${s.limits.train_size.join('–')})`}>
                    <input className="input" type="number" min={s.limits.train_size[0]} max={s.limits.train_size[1]} value={cfg.train_size} onChange={num('train_size')} />
                  </Field>
                  <Field label={`Test samples (${s.limits.test_size.join('–')})`}>
                    <input className="input" type="number" min={s.limits.test_size[0]} max={s.limits.test_size[1]} value={cfg.test_size} onChange={num('test_size')} />
                  </Field>
                  <Field label="Positive fraction">
                    <input className="input" type="number" step="0.05" min="0.1" max="0.5" value={cfg.positive_fraction} onChange={num('positive_fraction')} />
                  </Field>
                  <Field label="Random seed">
                    <input className="input" type="number" value={cfg.seed} onChange={num('seed')} />
                  </Field>
                  <Field label="Feature map">
                    <Select
                      value={cfg.feature_map}
                      onChange={(v) => setCfg({ ...cfg, feature_map: v })}
                      options={[
                        { value: 'zz', label: 'ZZ FeatureMap (entangling)' },
                        { value: 'z', label: 'Z FeatureMap (product)' },
                        { value: 'angle', label: 'Angle Encoding (RY)' },
                      ]}
                    />
                  </Field>
                  <Field label="Feature-map reps (1–3)">
                    <input className="input" type="number" min="1" max="3" value={cfg.fm_reps} onChange={num('fm_reps')} />
                  </Field>
                  <Field label="VQC optimizer">
                    <Select
                      value={cfg.optimizer || 'cobyla'}
                      onChange={(v) => setCfg({ ...cfg, optimizer: v })}
                      options={[
                        { value: 'cobyla', label: 'COBYLA' },
                        { value: 'spsa', label: 'SPSA' },
                      ]}
                    />
                  </Field>
                  <Field label="Ansatz reps (1–3)">
                    <input className="input" type="number" min="1" max="3" value={cfg.ansatz_reps} onChange={num('ansatz_reps')} />
                  </Field>
                  <Field label={`VQC maxiter (${s.limits.vqc_maxiter.join('–')})`}>
                    <input className="input" type="number" min={s.limits.vqc_maxiter[0]} max={s.limits.vqc_maxiter[1]} value={cfg.vqc_maxiter} onChange={num('vqc_maxiter')} />
                  </Field>
                  <Field label={`Shots (${s.limits.shots?.join('–') || '64–2048'})`}>
                    <input className="input" type="number" min={s.limits.shots?.[0] || 64} max={s.limits.shots?.[1] || 2048} step="64" value={cfg.shots ?? 256} onChange={num('shots')} />
                  </Field>
                  <Field label="Variational classifier">
                    <label className="flex h-9 cursor-pointer items-center gap-2 text-sm text-text">
                      <input type="checkbox" checked={cfg.run_vqc} onChange={(e) => setCfg({ ...cfg, run_vqc: e.target.checked })} />
                      Run VQC
                    </label>
                  </Field>
                </div>
              )}

              {liveWarnings.length > 0 && (
                <div className="mt-4 rounded-lg border border-amber/30 bg-amber/5 p-3 text-xs text-amber">
                  <div className="flex items-center gap-1.5 font-semibold"><TriangleAlert className="h-3.5 w-3.5" /> Compute & dimensionality notes</div>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-muted">
                    {liveWarnings.map((w) => <li key={w}>{w}</li>)}
                  </ul>
                </div>
              )}

              <div className="mt-4 flex flex-wrap items-center gap-3">
                <button className="btn btn-primary" disabled={running || !s.availability.available} onClick={() => run()}>
                  {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Atom className="h-4 w-4" />}
                  {running ? 'Running local simulation...' : 'Run quantum experiment'}
                </button>
                {running && (
                  <button className="btn border-critical/50 text-critical hover:border-critical" onClick={cancel}>
                    <Square className="h-3.5 w-3.5" /> Cancel
                  </button>
                )}
                <span className="text-xs text-muted">Executes asynchronously in an isolated worker process (10–60s typical).</span>
              </div>
            </Panel>

            {(running || s.progress.length > 0) && (
              <Panel
                title="Execution status & log"
                subtitle={`Status: ${s.status.toUpperCase()}${s.started_at ? ` · Started ${fmtDate(s.started_at)}` : ''}`}
              >
                <ol className="space-y-1 text-xs text-muted">
                  {s.progress.map((p, i) => <li key={i}>{i + 1}. {p.message}</li>)}
                  {running && <li className="flex items-center gap-2 text-text"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Executing quantum circuits on CPU simulator...</li>}
                </ol>
              </Panel>
            )}

            {s.status === 'error' && <ErrorBox error={new Error(s.error)} />}
            {s.status === 'cancelled' && <Notice tone="amber">{s.error}</Notice>}
            {s.status === 'unavailable' && <Notice tone="red">{s.error}</Notice>}

            {activeResult && (
              <>
                {viewedRun && (
                  <Notice tone="sky">
                    Viewing historical experiment <strong>{viewedRun.experiment_id || viewedRun.run_id}</strong> ({fmtDate(viewedRun.finished_at)}).{' '}
                    <button className="ml-2 underline" onClick={() => setViewedRun(null)}>Return to latest run</button>
                  </Notice>
                )}

                {activeResult.failed_models?.length > 0 && (
                  <Notice tone="red">
                    <p className="font-semibold">Some models failed during execution</p>
                    <ul className="mt-1 list-disc pl-4 text-xs">
                      {activeResult.failed_models.map((fm) => <li key={fm.key}>{fm.name}: {fm.error}</li>)}
                    </ul>
                  </Notice>
                )}

                {/* Fair 7-Model Classical vs Quantum Comparison */}
                <Panel
                  title={`Fair 7-Model Comparison — ${activeResult.experiment_id || 'Latest Run'}`}
                  subtitle={`${activeResult.data.test_samples} test samples (${fmtPct(activeResult.data.test_prevalence)} suspicious) · Runtime ${activeResult.runtime_seconds ?? '-'}s · ${activeResult.simulator}`}
                  pad={false}
                >
                  <MetricsTable models={activeResult.models} highlight={activeResult.best_model} />

                  <div className="grid gap-5 border-t border-line p-4 lg:grid-cols-3">
                    <div className="lg:col-span-2">
                      <p className="mb-2 text-xs text-muted">Precision, Recall, F1, PR-AUC, ROC-AUC & Accuracy</p>
                      <ResponsiveContainer width="100%" height={270}>
                        <BarChart data={chartData(activeResult.models)}>
                          <CartesianGrid {...GRID} />
                          <XAxis dataKey="metric" {...AXIS} />
                          <YAxis domain={[0, 1]} {...AXIS} width={34} />
                          <Tooltip {...TOOLTIP} formatter={(v) => Number(v).toFixed(3)} />
                          <Legend />
                          {activeResult.models.map((m, i) => (
                            <Bar key={m.key} dataKey={m.name} fill={MODEL_COLORS[i % 7]} radius={[3, 3, 0, 0]} />
                          ))}
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                    <div>
                      <p className="mb-2 text-xs text-muted">Training vs prediction time (seconds)</p>
                      <ResponsiveContainer width="100%" height={270}>
                        <BarChart
                          data={activeResult.models.map((m) => ({
                            name: m.name.split(' (')[0],
                            train: m.metrics.train_seconds,
                            predict: m.metrics.predict_seconds ?? 0,
                          }))}
                          layout="vertical"
                          margin={{ left: 20 }}
                        >
                          <CartesianGrid {...GRID} horizontal={false} vertical />
                          <XAxis type="number" {...AXIS} />
                          <YAxis type="category" dataKey="name" {...AXIS} width={128} fontSize={10} />
                          <Tooltip {...TOOLTIP} />
                          <Legend />
                          <Bar dataKey="train" fill="#8B5CF6" radius={[0, 3, 3, 0]} name="Train (s)" />
                          <Bar dataKey="predict" fill="#38BDF8" radius={[0, 3, 3, 0]} name="Predict (s)" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* PR and ROC Curves */}
                  {activeResult.models.some((m) => m.metrics.pr_curve) && (
                    <div className="grid gap-5 border-t border-line p-4 lg:grid-cols-2">
                      <div>
                        <p className="mb-2 text-xs font-medium text-muted">Precision-Recall curves (same subsample)</p>
                        <ResponsiveContainer width="100%" height={240}>
                          <LineChart data={curveData(activeResult.models, 'pr')}>
                            <CartesianGrid {...GRID} />
                            <XAxis dataKey="x" type="number" domain={[0, 1]} {...AXIS} />
                            <YAxis domain={[0, 1]} {...AXIS} width={34} />
                            <Tooltip {...TOOLTIP} formatter={(v) => Number(v).toFixed(3)} />
                            <Legend />
                            {activeResult.models.map((m, i) => (
                              <Line key={m.key} dataKey={m.key} name={m.name.split(' (')[0]} stroke={MODEL_COLORS[i % 7]} dot={false} strokeWidth={2} connectNulls />
                            ))}
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                      <div>
                        <p className="mb-2 text-xs font-medium text-muted">ROC curves (same subsample)</p>
                        <ResponsiveContainer width="100%" height={240}>
                          <LineChart data={curveData(activeResult.models, 'roc')}>
                            <CartesianGrid {...GRID} />
                            <XAxis dataKey="x" type="number" domain={[0, 1]} {...AXIS} />
                            <YAxis domain={[0, 1]} {...AXIS} width={34} />
                            <Tooltip {...TOOLTIP} formatter={(v) => Number(v).toFixed(3)} />
                            <Legend />
                            {activeResult.models.map((m, i) => (
                              <Line key={m.key} dataKey={m.key} name={m.name.split(' (')[0]} stroke={MODEL_COLORS[i % 7]} dot={false} strokeWidth={2} connectNulls />
                            ))}
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  {/* Confusion Matrices */}
                  <div className="border-t border-line p-4">
                    <p className="mb-3 text-xs font-medium text-muted">Confusion matrices (all evaluated models)</p>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      {activeResult.models.map((m) => (
                        <Confusion key={m.key} name={m.name} c={m.metrics.confusion} />
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1.5 border-t border-line px-4 py-3 text-xs text-muted">
                    {activeResult.models.filter((m) => m.detail).map((m) => (
                      <p key={m.key}><span className="font-medium text-text">{m.name}:</span> {m.detail}{m.simulator ? ` (${m.simulator})` : ''}</p>
                    ))}
                  </div>
                </Panel>

                {/* Circuit Visualization & Feature Preprocessing Transparency */}
                <div className="grid gap-5 lg:grid-cols-2">
                  <Panel
                    title="Quantum circuit visualization"
                    subtitle={`${activeResult.circuit.feature_map} · ${activeResult.circuit.qubits} qubits · depth ${activeResult.circuit.depth} · ${activeResult.circuit.num_parameters ?? activeResult.circuit.qubits} params · ${activeResult.circuit.measurements ?? activeResult.circuit.qubits} measurements`}
                  >
                    {activeResult.circuit.gates && (
                      <div className="mb-3 flex flex-wrap gap-1.5 text-[11px]">
                        <span className="rounded border border-line bg-ink/50 px-2 py-0.5 text-muted">Total ops: <strong className="text-text">{activeResult.circuit.gate_count}</strong></span>
                        {Object.entries(activeResult.circuit.gates).map(([gate, cnt]) => (
                          <span key={gate} className="rounded border border-line bg-ink/50 px-2 py-0.5 text-sky">{gate}: {cnt}</span>
                        ))}
                      </div>
                    )}
                    <pre className="max-h-60 overflow-auto rounded-lg bg-ink p-3 text-[10px] leading-tight text-muted">{activeResult.circuit.text}</pre>
                  </Panel>

                  <Panel title="Feature selection & PCA reduction" subtitle={activeResult.dimensionality_reduction_note}>
                    <dl className="mb-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                      <div><dt className="text-xs text-muted">Train</dt><dd className="font-medium">{activeResult.data.train_samples} ({activeResult.data.train_positive} pos)</dd></div>
                      <div><dt className="text-xs text-muted">Test</dt><dd className="font-medium">{activeResult.data.test_samples} ({activeResult.data.test_positive} pos)</dd></div>
                      <div><dt className="text-xs text-muted">Test prev.</dt><dd className="font-medium">{fmtPct(activeResult.data.test_prevalence)}</dd></div>
                      <div><dt className="text-xs text-muted">PCA var.</dt><dd className="font-medium">{fmtPct(activeResult.data.pca_explained_variance)}</dd></div>
                    </dl>
                    {activeResult.selected_features?.length > 0 && (
                      <div className="max-h-40 overflow-y-auto rounded-lg border border-line bg-ink/40 p-2.5 text-xs">
                        <p className="mb-1.5 font-medium text-muted">Top {activeResult.selected_features.length} selected features (ANOVA F-score)</p>
                        <div className="grid gap-1 sm:grid-cols-2">
                          {activeResult.selected_features.map((f) => (
                            <div key={f.feature} className="flex justify-between gap-2 text-muted">
                              <span className="truncate text-text" title={f.label}>{f.label}</span>
                              <span className="shrink-0 text-sky">{f.f_score}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </Panel>
                </div>

                <Notice tone="amber">{activeResult.disclaimer}</Notice>
              </>
            )}

            {/* Experiment History */}
            {s.history?.length > 0 && (
              <Panel title="Experiment history" subtitle="Saved quantum-classical experiments on this dataset" pad={false} actions={<History className="h-4 w-4 text-muted" />}>
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead>
                      <tr>
                        <th className="th">Experiment ID</th>
                        <th className="th">Finished</th>
                        <th className="th">Configuration</th>
                        <th className="th">Split (Tr/Te)</th>
                        <th className="th">Best Model (PR-AUC)</th>
                        <th className="th">Runtime</th>
                        <th className="th">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {s.history.map((h) => {
                        const best = h.models?.find((m) => m.key === h.best_model)
                        const rid = h.experiment_id || h.run_id
                        return (
                          <tr key={rid} className={`border-t border-line ${activeRunId === rid ? 'bg-sky/5' : ''}`}>
                            <td className="td font-medium text-sky">{rid}</td>
                            <td className="td text-muted">{fmtDate(h.finished_at)}</td>
                            <td className="td text-xs">
                              {h.config.n_qubits}q · {h.config.feature_map.toUpperCase()} (r={h.config.fm_reps}) · {h.config.top_k_features ?? 12}f · {h.config.run_vqc ? (h.config.optimizer || 'cobyla').toUpperCase() : 'No VQC'}
                            </td>
                            <td className="td text-muted">{h.config.train_size} / {h.config.test_size}</td>
                            <td className="td font-medium text-mint">{best ? `${best.name.split(' (')[0]} (${fmt3(best.metrics.pr_auc)})` : '-'}</td>
                            <td className="td text-muted">{h.runtime_seconds ?? '-'}s</td>
                            <td className="td">
                              <div className="flex flex-wrap gap-1.5">
                                <button className="btn h-7 px-2 text-xs" onClick={() => openHistoryRun(rid)} title="View experiment">
                                  <Eye className="h-3 w-3" /> View
                                </button>
                                <button
                                  className="btn h-7 px-2 text-xs"
                                  disabled={running || !s.availability.available}
                                  onClick={() => { setCfg(h.config); run(h.config) }}
                                  title="Re-run with this configuration"
                                >
                                  <RotateCw className="h-3 w-3" /> Re-run
                                </button>
                                <a className="btn h-7 px-2 text-xs" href={api.url('/api/quantum/export', { format: 'pdf', run_id: rid })}>
                                  PDF
                                </a>
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </Panel>
            )}
          </div>
        )}
      </Async>

      {/* Full Chronological Classical Models Reference */}
      <Async state={cmp}>
        {(c) => (
          <Panel
            title="Full chronological test-set classical models (reference)"
            subtitle={c.classical.available ? `${fmtNum(c.classical.split.test_size)} test transactions (${fmtPct(c.classical.split.test_prevalence)} suspicious)` : 'Not trained yet'}
            pad={false}
            actions={<Link className="btn h-8 text-xs" to="/risk?tab=ml">Manage in Risk Analysis</Link>}
          >
            {c.classical.available ? (
              <>
                <MetricsTable models={c.classical.models} highlight={c.classical.best_model} />
                <div className="border-t border-line px-4 py-3 text-xs text-muted">{c.caveat}</div>
              </>
            ) : (
              <div className="p-4 text-sm text-muted">
                Classical models are not trained yet. <Link className="text-sky hover:underline" to="/risk?tab=ml">Train them in Risk Analysis</Link>.
              </div>
            )}
          </Panel>
        )}
      </Async>
    </div>
  )
}
