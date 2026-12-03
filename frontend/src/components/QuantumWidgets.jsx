import { useState } from 'react'
import { Atom, Loader2 } from 'lucide-react'
import { api } from '../services/api'
import { ErrorBox, Notice, Panel, Select } from './ui'
import { MetricsTable } from './Metrics'
import { fmtNum, fmtPct, fmtUsd } from '../utils/format'

export function QuantumSubnetworkPanel({ accountIds = [] }) {
  const [nQubits, setNQubits] = useState('3')
  const [featureMap, setFeatureMap] = useState('zz')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [res, setRes] = useState(null)

  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const data = await api.post('/api/quantum/subnetwork', {
        account_ids: accountIds,
        n_qubits: Number(nQubits),
        feature_map: featureMap,
        seed: 42,
      })
      setRes(data)
    } catch (e) {
      setErr(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <Notice tone="violet">
        <p className="font-semibold">Experimental Quantum Subnetwork Analysis (Local CPU Simulation)</p>
        <p className="mt-0.5 text-xs text-muted">
          Main graph analytics stay classical. Only the selected {accountIds.length ? `${accountIds.length} visible subnetwork accounts` : 'top-risk subnetwork'} are extracted, reduced via PCA, and evaluated on Classical LR/SVM vs Quantum Kernel SVM & Hybrid circuit models.
        </p>
      </Notice>

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-line bg-ink/40 p-3">
        <label className="text-xs text-muted">
          <span className="mb-1 block">Qubits</span>
          <Select className="h-8 w-24 text-xs" value={nQubits} onChange={setNQubits} options={['2', '3', '4', '5']} />
        </label>
        <label className="text-xs text-muted">
          <span className="mb-1 block">Feature map</span>
          <Select className="h-8 w-44 text-xs" value={featureMap} onChange={setFeatureMap} options={[{ value: 'zz', label: 'ZZ FeatureMap' }, { value: 'z', label: 'Z FeatureMap' }, { value: 'angle', label: 'Angle Encoding (RY)' }]} />
        </label>
        <button className="btn btn-primary h-8 text-xs" onClick={run} disabled={busy}>
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Atom className="h-3.5 w-3.5" />}
          {busy ? 'Running simulation...' : 'Analyze selected subnetwork'}
        </button>
      </div>

      {err && <ErrorBox error={err} />}

      {res && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 rounded-lg border border-line bg-ink/40 p-3 text-xs sm:grid-cols-4">
            <div><p className="text-muted">Accounts</p><p className="font-semibold">{fmtNum(res.subnetwork.account_count)}</p></div>
            <div><p className="text-muted">Subnetwork txns</p><p className="font-semibold">{fmtNum(res.subnetwork.transaction_count)}</p></div>
            <div><p className="text-muted">Suspicious / Normal</p><p className="font-semibold">{res.subnetwork.suspicious_count} / {res.subnetwork.normal_count}</p></div>
            <div><p className="text-muted">PCA variance</p><p className="font-semibold">{res.pca_explained_variance ? fmtPct(res.pca_explained_variance) : '-'}</p></div>
          </div>

          {res.status === 'insufficient_data' ? (
            <Notice tone="amber">{res.reason}</Notice>
          ) : (
            <>
              <Panel title="Subnetwork model comparison" subtitle={`${res.train_samples} train / ${res.test_samples} test · ${res.simulator}`} pad={false}>
                <MetricsTable models={res.models} highlight={res.best_model} />
              </Panel>
              {res.circuit && (
                <Panel title="Quantum circuit used" subtitle={`${res.circuit.feature_map} · ${res.circuit.qubits} qubits · depth ${res.circuit.depth}`}>
                  <pre className="max-h-40 overflow-auto rounded bg-ink p-2.5 text-[10px] text-muted">{res.circuit.text}</pre>
                </Panel>
              )}
            </>
          )}

          {res.subnetwork.nodes?.length > 0 && (
            <Panel title="Extracted subnetwork node features" pad={false}>
              <div className="max-h-56 overflow-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr>
                      {['Account', 'Txns', 'Total USD', 'In / Out', 'Degree', 'Counterparties', 'Vel/day', 'Patterns', 'Risk'].map((h) => (
                        <th key={h} className="th">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {res.subnetwork.nodes.slice(0, 15).map((n) => (
                      <tr key={n.account_id} className="border-t border-line">
                        <td className="td font-medium text-sky">{n.account_id}</td>
                        <td className="td">{n.tx_count}</td>
                        <td className="td">{fmtUsd(n.total_amount_usd, true)}</td>
                        <td className="td text-muted">{fmtUsd(n.in_amount_usd, true)} / {fmtUsd(n.out_amount_usd, true)}</td>
                        <td className="td">{n.network_degree}</td>
                        <td className="td">{n.counterparties}</td>
                        <td className="td">{n.velocity}</td>
                        <td className="td">{n.pattern_count}</td>
                        <td className="td font-semibold">{Math.round(n.risk_score)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}

          <Notice tone="amber">
            <ul className="list-disc space-y-1 pl-4 text-xs">
              {res.limitations?.map((l) => <li key={l}>{l}</li>)}
            </ul>
          </Notice>
        </div>
      )}
    </div>
  )
}

export function QuantumTargetComparePanel({ targetType, targetId }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [data, setData] = useState(null)

  const run = async () => {
    setBusy(true); setErr(null)
    try {
      const res = await api.post('/api/quantum/compare-target', {
        target_type: targetType,
        target_id: targetId,
        n_qubits: 4,
        feature_map: 'zz',
        seed: 42,
      })
      setData(res)
    } catch (e) {
      setErr(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Panel
      title="Optional Quantum ML Comparison (Experimental)"
      subtitle="Compare official Rule-Based Risk & Primary Classical ML against experimental CPU-simulated Quantum models"
      actions={
        <button className="btn h-8 border-violet/40 text-xs text-violet hover:border-violet" onClick={run} disabled={busy}>
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Atom className="h-3.5 w-3.5" />}
          {busy ? 'Simulating...' : data ? 'Re-run Quantum check' : 'Run Quantum comparison'}
        </button>
      }
    >
      {err && <ErrorBox error={err} />}
      {!data && !busy && (
        <p className="text-xs text-muted">
          Quantum inference is optional and experimental. It never modifies or replaces the official Rule-Based Risk Score or primary Classical ML prediction.
        </p>
      )}
      {data && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
            <span>{data.quantum_comparison.simulator}</span>
            <span>Runtime: {data.quantum_comparison.runtime_seconds}s · PCA variance: {fmtPct(data.quantum_comparison.config.pca_explained_variance)}</span>
          </div>

          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full text-xs">
              <thead>
                <tr>
                  <th className="th">Transaction</th>
                  <th className="th">Classical LR (reduced)</th>
                  <th className="th">Classical SVM-RBF</th>
                  <th className="th">Quantum Kernel SVM</th>
                  <th className="th">Hybrid Quantum-Classical</th>
                  <th className="th">Δ QSVM vs LR</th>
                </tr>
              </thead>
              <tbody>
                {data.quantum_comparison.predictions.map((p) => (
                  <tr key={p.transaction_id} className="border-t border-line">
                    <td className="td font-medium text-sky">{p.transaction_id}</td>
                    <td className="td">{p.classical_lr_reduced.toFixed(3)}</td>
                    <td className="td">{p.classical_svm_reduced.toFixed(3)}</td>
                    <td className="td font-medium text-violet">{p.quantum_kernel_svm !== null ? p.quantum_kernel_svm.toFixed(3) : 'Unavailable'}</td>
                    <td className="td font-medium text-mint">{p.hybrid_quantum !== null ? p.hybrid_quantum.toFixed(3) : 'Unavailable'}</td>
                    <td className="td text-muted">{p.diff_qsvm_vs_lr !== null ? `${p.diff_qsvm_vs_lr >= 0 ? '+' : ''}${p.diff_qsvm_vs_lr.toFixed(3)}` : '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <Notice tone="amber">
            <ul className="list-disc space-y-0.5 pl-4 text-xs">
              {data.quantum_comparison.limitations.map((l) => <li key={l}>{l}</li>)}
            </ul>
          </Notice>
        </div>
      )}
    </Panel>
  )
}
