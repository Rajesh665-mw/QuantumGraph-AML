import { useEffect, useState } from 'react'
import { Database, Loader2, RefreshCw } from 'lucide-react'
import { useDataset } from '../context/DatasetContext'
import { api } from '../services/api'
import { Drawer, ErrorBox, Field, Notice, Panel, Select, Spinner } from './ui'
import { fmtDay, fmtNum, fmtPct } from '../utils/format'

export default function SettingsDrawer({ open, onClose }) {
  const { info, error, reload } = useDataset()
  const [form, setForm] = useState({ seed: 42, n_transactions: 10000, n_accounts: 800 })
  const [switchForm, setSwitchForm] = useState({
    mode: 'synthetic',
    sample_size: 50000,
    sampling_strategy: 'positive_preserving',
    neg_pos_ratio: 20,
    seed: 42,
  })
  const [busy, setBusy] = useState(false)
  const [switching, setSwitching] = useState(false)
  const [err, setErr] = useState(null)

  useEffect(() => {
    if (info) {
      setSwitchForm((s) => ({
        ...s,
        mode: info.mode || 'synthetic',
        sample_size: info.sampling_report?.requested_sample_size || s.sample_size,
        sampling_strategy: info.sampling_report?.strategy || s.sampling_strategy,
        seed: info.sampling_report?.seed ?? s.seed,
      }))
    }
  }, [info])

  const switchDataset = async () => {
    setSwitching(true); setErr(null)
    try {
      await api.post('/api/dataset/switch', switchForm)
      reload()
    } catch (e) {
      setErr(e)
    } finally {
      setSwitching(false)
    }
  }

  const regen = async () => {
    if (!window.confirm('Regenerate the synthetic dataset? Trained models, quantum results and reports tied to the old data will be reset.')) return
    setBusy(true); setErr(null)
    try {
      await api.post('/api/dataset/regenerate', form)
      reload()
    } catch (e) {
      setErr(e)
    } finally {
      setBusy(false)
    }
  }

  const row = (k, v) => (
    <div key={k}>
      <dt className="text-xs text-muted">{k}</dt>
      <dd className="mt-0.5 text-sm font-medium">{v}</dd>
    </div>
  )

  const vr = info?.validation_report
  const sr = info?.sampling_report

  return (
    <Drawer open={open} onClose={onClose} title="Settings & Dataset Configuration" width="max-w-2xl">
      {error ? (
        <ErrorBox error={error} onRetry={reload} />
      ) : !info ? (
        <Spinner />
      ) : (
        <div className="space-y-5">
          <Panel title="Dataset Provider Switcher" subtitle="Switch cleanly between Synthetic Demo and IBM AML HI-Small (resets cached models & graphs)">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Dataset provider">
                <Select
                  value={switchForm.mode}
                  onChange={(v) => setSwitchForm({ ...switchForm, mode: v })}
                  options={[
                    { value: 'synthetic', label: 'Synthetic Demo Dataset (10k default)' },
                    {
                      value: 'ibm_aml',
                      label: info.ibm_available ? 'IBM AML HI-Small (5.07M source)' : 'IBM AML HI-Small (CSV missing)',
                    },
                  ]}
                />
              </Field>
              <Field label="Random seed">
                <input
                  className="input"
                  type="number"
                  value={switchForm.seed}
                  onChange={(e) => setSwitchForm({ ...switchForm, seed: Number(e.target.value) })}
                />
              </Field>

              {switchForm.mode === 'ibm_aml' && (
                <>
                  <Field label="Sampling strategy">
                    <Select
                      value={switchForm.sampling_strategy}
                      onChange={(v) => setSwitchForm({ ...switchForm, sampling_strategy: v })}
                      options={[
                        { value: 'positive_preserving', label: 'Positive-preserving (all laundering + neg sample)' },
                        { value: 'stratified', label: 'Stratified (preserves ~0.102% prevalence)' },
                        { value: 'temporal_head', label: 'Temporal head (earliest contiguous window)' },
                        { value: 'negative_downsample', label: 'Negative downsample (ratio-controlled)' },
                      ]}
                    />
                  </Field>
                  <Field label="Working sample size (2,000–200,000)">
                    <Select
                      value={String(switchForm.sample_size)}
                      onChange={(v) => setSwitchForm({ ...switchForm, sample_size: Number(v) })}
                      options={[
                        { value: '10000', label: '10,000 transactions (fast)' },
                        { value: '25000', label: '25,000 transactions' },
                        { value: '50000', label: '50,000 transactions (recommended)' },
                        { value: '100000', label: '100,000 transactions (heavier RAM)' },
                      ]}
                    />
                  </Field>
                </>
              )}
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                className="btn btn-primary"
                onClick={switchDataset}
                disabled={switching || (switchForm.mode === 'ibm_aml' && !info.ibm_available)}
              >
                {switching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Database className="h-4 w-4" />}
                {switching ? 'Streaming & indexing dataset...' : 'Apply dataset configuration'}
              </button>
              {switchForm.mode === 'ibm_aml' && (
                <span className="text-xs text-muted">First load streams 5.07M rows and caches the sampled artifact.</span>
              )}
            </div>
            {err && <div className="mt-3"><ErrorBox error={err} /></div>}
          </Panel>

          <Panel title="Current data source">
            {info.is_synthetic ? (
              <div className="mb-4">
                <Notice>
                  <p className="font-semibold">DEMO MODE — Synthetic Demo Dataset</p>
                  <p className="mt-0.5 text-xs text-muted">Synthetic transactions — not real financial data. {info.warning}.</p>
                </Notice>
              </div>
            ) : (
              <div className="mb-4">
                <Notice tone="sky">
                  <p className="font-semibold">IBM AML HI-Small Active</p>
                  <p className="mt-0.5 text-xs text-muted">
                    Streamed from HI-Small_Trans.csv ({sr ? `${sr.strategy}, ${fmtNum(sr.sample_total_rows)} rows` : 'sampled'}).
                  </p>
                </Notice>
              </div>
            )}
            <dl className="grid grid-cols-2 gap-4">
              {row('Mode', info.mode)}
              {row('Label', info.label)}
              {row('Transactions (active)', fmtNum(info.n_transactions))}
              {row('Accounts (active)', fmtNum(info.n_accounts))}
              {row('Positives / Negatives', `${fmtNum(info.n_suspicious)} / ${fmtNum(info.n_negative)}`)}
              {row('Active prevalence', fmtPct(info.prevalence, 3))}
              {row('Banks', info.n_banks)}
              {row('Patterns detected', fmtNum(info.patterns_detected))}
              {row('Period', `${fmtDay(info.date_start)} to ${fmtDay(info.date_end)}`)}
              {row('Currencies', info.currencies.slice(0, 6).join(', ') + (info.currencies.length > 6 ? ` (+${info.currencies.length - 6})` : ''))}
            </dl>
            {info.dataset_path && <p className="mt-4 break-all text-xs text-faint">File: {info.dataset_path}</p>}
          </Panel>

          {vr && (
            <Panel title="IBM HI-Small validation & sampling audit" subtitle="Computed via chunked streaming validation">
              <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
                {row('Total source rows', fmtNum(vr.total_rows_examined))}
                {row('Valid / Invalid rows', `${fmtNum(vr.valid_rows)} / ${fmtNum(vr.invalid_rows)}`)}
                {row('Exact dup rows', fmtNum(vr.duplicate_rows))}
                {row('Original pos / neg', `${fmtNum(vr.original_positive_count)} / ${fmtNum(vr.original_negative_count)}`)}
                {row('Original prevalence', `${(vr.original_prevalence * 100).toFixed(4)}%`)}
                {row('Imbalance ratio', `${vr.imbalance_ratio}:1`)}
                {row('Duplicate CSV headers', vr.duplicate_columns_detected?.join(', ') || 'None')}
                {row('Accounts CSV unique', fmtNum(vr.accounts_unique))}
                {row('Peak memory / Time', `${vr.memory_peak_mb} MB · ${vr.processing_seconds}s`)}
              </dl>
              {sr?.note && <p className="mt-3 text-xs text-amber">{sr.note}</p>}
            </Panel>
          )}

          <Panel title="System status">
            <dl className="grid grid-cols-2 gap-4">
              {row('Classical models', info.ml_trained ? 'Trained' : 'Not trained')}
              {row('Quantum module', info.quantum.available ? `Available (Qiskit ${info.quantum.versions.qiskit})` : 'Unavailable')}
            </dl>
            {!info.quantum.available && <p className="mt-3 text-xs text-muted">{info.quantum.reason}</p>}
          </Panel>

          {info.can_regenerate && (
            <Panel title="Regenerate synthetic dataset" subtitle="Deterministic for a given random seed">
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Seed">
                  <input className="input" type="number" value={form.seed} onChange={(e) => setForm({ ...form, seed: Number(e.target.value) })} />
                </Field>
                <Field label="Transactions">
                  <input className="input" type="number" min="1000" max="100000" value={form.n_transactions} onChange={(e) => setForm({ ...form, n_transactions: Number(e.target.value) })} />
                </Field>
                <Field label="Accounts">
                  <input className="input" type="number" min="100" max="5000" value={form.n_accounts} onChange={(e) => setForm({ ...form, n_accounts: Number(e.target.value) })} />
                </Field>
              </div>
              <button className="btn btn-primary mt-4" onClick={regen} disabled={busy}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Regenerate dataset
              </button>
            </Panel>
          )}
        </div>
      )}
    </Drawer>
  )
}
