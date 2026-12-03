import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, Expand, FileText, Search, ShieldAlert } from 'lucide-react'
import { useApi, useDebounced } from '../hooks/useApi'
import { Async, ComponentBars, Empty, ErrorBox, Notice, Pager, Panel, ReasonList, RiskBadge, ScoreBar, Select, Spinner, Stat, StatusPill } from './ui'
import { MlPrediction } from './TransactionDetail'
import { PATTERN_COLOR, PATTERN_LABEL, RISK_COLOR, fmtAmount, fmtDate, fmtDay, fmtNum, fmtPct, fmtUsd } from '../utils/format'

export function AccountInvestigation({ accountId, onSelectAccount, onSelectTx, onExpandGraph, onHighlightPattern, onExportReport }) {
  const [dir, setDir] = useState('all')
  const [page, setPage] = useState(1)
  const [subTab, setSubTab] = useState('overview')
  const prof = useApi(`/api/accounts/${accountId}`)
  const txs = useApi(`/api/accounts/${accountId}/transactions`, { direction: dir, page, page_size: 8 })

  return (
    <Async state={prof} label={`Loading ${accountId}`}>
      {(a) => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-semibold">{a.account_id}</h3>
                <RiskBadge level={a.risk_level} score={a.risk_score} />
              </div>
              <p className="text-xs text-muted">{a.bank} · Active {fmtDay(a.first_seen)} – {fmtDay(a.last_seen)}</p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button className="btn h-7 px-2 text-xs" onClick={() => onExpandGraph(a.account_id, 1)} title="Focus 1-hop network">
                <Expand className="h-3 w-3" /> 1-hop
              </button>
              <button className="btn h-7 px-2 text-xs" onClick={() => onExpandGraph(a.account_id, 2)} title="Expand 2-hop network">
                2-hop
              </button>
              <Link className="btn h-7 px-2 text-xs" to={`/risk?account=${a.account_id}`}>
                <ShieldAlert className="h-3 w-3" /> Risk Analysis
              </Link>
              <button className="btn btn-primary h-7 px-2 text-xs" onClick={() => onExportReport('account', a.account_id)}>
                <FileText className="h-3 w-3" /> Report
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 rounded-lg border border-line bg-ink/50 p-3 sm:grid-cols-3">
            <Stat label="Incoming / Outgoing" value={`${fmtNum(a.in_count)} / ${fmtNum(a.out_count)}`} />
            <Stat label="Received" value={fmtUsd(a.total_in_usd, true)} />
            <Stat label="Sent" value={fmtUsd(a.total_out_usd, true)} />
            <Stat label="Counterparties" value={fmtNum(a.unique_counterparties)} />
            <Stat label="Suspicious txns" value={fmtNum(a.suspicious_count)} />
            <Stat label="Risk score" value={`${Math.round(a.risk_score)} / 100`} />
          </div>

          <div className="flex gap-1 rounded-lg border border-line bg-ink/50 p-1 text-xs">
            {[['overview', 'Signals & Patterns'], ['history', 'Transactions'], ['counterparties', 'Counterparties']].map(([k, l]) => (
              <button
                key={k}
                onClick={() => setSubTab(k)}
                className={`flex-1 rounded-md py-1.5 font-medium transition-colors ${subTab === k ? 'bg-raised text-text' : 'text-muted hover:text-text'}`}
              >
                {l}
              </button>
            ))}
          </div>

          {subTab === 'overview' && (
            <div className="space-y-4">
              {a.risk.patterns.length > 0 && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-muted">Detected patterns ({a.risk.patterns.length})</p>
                  <div className="flex flex-wrap gap-1.5">
                    {a.risk.patterns.map((p) => (
                      <button
                        key={p.pattern_id}
                        onClick={() => onHighlightPattern(p.pattern_type, p.pattern_id)}
                        className="rounded-md border border-line bg-ink/50 px-2 py-1 text-xs text-sky hover:border-sky"
                      >
                        {PATTERN_LABEL[p.pattern_type]} · {Math.round(p.risk_score)}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">Rule-based explanation</p>
                <ReasonList reasons={a.risk.reasons} empty="No notable risk signals — behaviour is within normal ranges." />
              </div>
              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">Risk components</p>
                <ComponentBars components={a.risk.components.slice(0, 6)} />
              </div>
            </div>
          )}

          {subTab === 'history' && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted">Account transaction history</span>
                <Select
                  className="h-7 w-28 text-xs"
                  value={dir}
                  onChange={(v) => { setDir(v); setPage(1) }}
                  options={[{ value: 'all', label: 'All' }, { value: 'in', label: 'Incoming' }, { value: 'out', label: 'Outgoing' }]}
                />
              </div>
              <Async state={txs}>
                {(t) => (
                  <div className="overflow-hidden rounded-lg border border-line">
                    <div className="divide-y divide-line">
                      {t.items.map((x) => (
                        <button
                          key={x.transaction_id}
                          onClick={() => onSelectTx(x.transaction_id, x.sender_account, x.receiver_account)}
                          className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs hover:bg-raised/50"
                        >
                          <div className="min-w-0">
                            <p className="font-medium text-text">{x.transaction_id} · {x.sender_account} → {x.receiver_account}</p>
                            <p className="text-faint">{fmtDate(x.timestamp)} · {fmtUsd(x.amount_usd)}</p>
                          </div>
                          <RiskBadge level={x.risk_level} score={x.risk_score} />
                        </button>
                      ))}
                      {t.items.length === 0 && <Empty>No transactions.</Empty>}
                    </div>
                    <Pager page={t.page} totalPages={t.total_pages} total={t.total} pageSize={t.page_size} onPage={setPage} />
                  </div>
                )}
              </Async>
            </div>
          )}

          {subTab === 'counterparties' && (
            <div className="max-h-72 overflow-y-auto rounded-lg border border-line">
              <table className="w-full text-xs">
                <thead>
                  <tr>
                    <th className="th">Account</th>
                    <th className="th">Txns</th>
                    <th className="th">Sent / Recv</th>
                    <th className="th">Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {a.counterparties.map((c) => (
                    <tr key={c.account_id} className="cursor-pointer border-t border-line hover:bg-raised/50" onClick={() => onSelectAccount(c.account_id)}>
                      <td className="td font-medium text-sky">{c.account_id}</td>
                      <td className="td">{c.tx_count}</td>
                      <td className="td text-muted">{fmtUsd(c.sent_usd, true)} / {fmtUsd(c.received_usd, true)}</td>
                      <td className="td"><RiskBadge level={c.risk_level} score={c.risk_score} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Async>
  )
}

export function TransactionInvestigation({ txId, edge, onSelectTx, onSelectAccount, onExpandGraph, onHighlightPattern, onExportReport }) {
  const activeId = txId || edge?.transaction_ids?.[0]
  const st = useApi(`/api/transactions/${activeId}`, null, !!activeId)

  if (!activeId) return <p className="text-sm text-muted">No transaction selected.</p>

  return (
    <div className="space-y-4">
      {edge && edge.transaction_ids?.length > 1 && (
        <div className="rounded-lg border border-line bg-ink/50 p-2.5 text-xs">
          <p className="mb-1.5 text-muted">
            Connection {edge.source} → {edge.target} ({edge.count} txns · {fmtUsd(edge.total_amount_usd)})
          </p>
          <div className="flex flex-wrap gap-1">
            {edge.transaction_ids.slice(0, 8).map((id) => (
              <button
                key={id}
                onClick={() => onSelectTx(id, edge.source, edge.target)}
                className={`rounded border px-2 py-0.5 ${id === activeId ? 'border-sky bg-sky/15 text-sky' : 'border-line text-muted hover:text-text'}`}
              >
                {id}
              </button>
            ))}
          </div>
        </div>
      )}

      <Async state={st} label={`Loading ${activeId}`}>
        {(d) => {
          const t = d.transaction
          return (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold">{t.transaction_id}</h3>
                    <RiskBadge level={d.risk.risk_level} score={d.risk.risk_score} />
                    <StatusPill suspicious={t.is_suspicious} />
                  </div>
                  <p className="mt-0.5 text-xs text-muted">{fmtDate(t.timestamp)} · {t.payment_method}</p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button className="btn h-7 px-2 text-xs" onClick={() => onExpandGraph(t.sender_account, 1)}>
                    <Expand className="h-3 w-3" /> Graph
                  </button>
                  <Link className="btn h-7 px-2 text-xs" to={`/risk?tx=${t.transaction_id}`}>
                    <ShieldAlert className="h-3 w-3" /> Risk
                  </Link>
                  <button className="btn btn-primary h-7 px-2 text-xs" onClick={() => onExportReport('transaction', t.transaction_id)}>
                    <FileText className="h-3 w-3" /> Report
                  </button>
                </div>
              </div>

              <dl className="grid grid-cols-2 gap-3 rounded-lg border border-line bg-ink/50 p-3 text-xs">
                <div>
                  <dt className="text-muted">Sender</dt>
                  <dd className="mt-0.5 flex items-center gap-1.5">
                    <button className="font-semibold text-sky hover:underline" onClick={() => onSelectAccount(d.sender.account_id)}>{d.sender.account_id}</button>
                    <RiskBadge level={d.sender.risk_level} score={d.sender.risk_score} />
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Receiver</dt>
                  <dd className="mt-0.5 flex items-center gap-1.5">
                    <button className="font-semibold text-sky hover:underline" onClick={() => onSelectAccount(d.receiver.account_id)}>{d.receiver.account_id}</button>
                    <RiskBadge level={d.receiver.risk_level} score={d.receiver.risk_score} />
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Amount</dt>
                  <dd className="mt-0.5 font-medium text-text">{fmtAmount(t.amount, t.currency)} ({fmtUsd(t.amount_usd)})</dd>
                </div>
                <div>
                  <dt className="text-muted">Banks</dt>
                  <dd className="mt-0.5 font-medium text-text">{t.sender_bank} → {t.receiver_bank}</dd>
                </div>
              </dl>

              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">Explanation</p>
                <ReasonList reasons={d.reasons} empty="No rule-based risk signals for this transaction." />
              </div>

              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">Graph pattern context</p>
                <p className="text-xs text-muted">{d.graph_explanation}</p>
                {d.patterns.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {d.patterns.map((p) => (
                      <button
                        key={p.pattern_id}
                        onClick={() => onHighlightPattern(p.pattern_type, p.pattern_id)}
                        className="rounded border border-line bg-ink/50 px-2 py-0.5 text-xs text-sky hover:border-sky"
                      >
                        {PATTERN_LABEL[p.pattern_type]} {p.pattern_id}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">ML classification</p>
                <MlPrediction ml={d.ml_prediction} />
              </div>
            </div>
          )
        }}
      </Async>
    </div>
  )
}

export function PatternInvestigation({ patternId, onSelectAccount, onSelectTx, onExportReport }) {
  const st = useApi(`/api/patterns/${patternId}`, null, !!patternId)
  if (!patternId) return null

  return (
    <Async state={st} label={`Loading pattern ${patternId}`}>
      {(p) => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <i className="h-2.5 w-2.5 rounded-full" style={{ background: PATTERN_COLOR[p.pattern_type] }} />
                <h3 className="text-base font-semibold">{PATTERN_LABEL[p.pattern_type] || p.pattern_type}</h3>
                <span className="text-xs text-faint">{p.pattern_id}</span>
              </div>
              <p className="mt-0.5 text-xs text-muted">Risk {Math.round(p.risk_score)}/100 · Confidence {p.confidence} · {fmtUsd(p.total_amount_usd)}</p>
            </div>
            {p.accounts?.[0] && (
              <button className="btn btn-primary h-7 px-2 text-xs" onClick={() => onExportReport('account', p.accounts[0])}>
                <FileText className="h-3 w-3" /> Hub Report
              </button>
            )}
          </div>

          <Notice tone="violet">{p.explanation}</Notice>

          <div>
            <p className="mb-1.5 text-xs font-medium text-muted">Involved accounts ({p.accounts.length})</p>
            <div className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto">
              {p.accounts.map((acct) => (
                <button
                  key={acct}
                  onClick={() => onSelectAccount(acct)}
                  className="rounded border border-line bg-ink/50 px-2 py-1 text-xs font-medium text-sky hover:border-sky"
                >
                  {acct}
                </button>
              ))}
            </div>
          </div>

          <div>
            <p className="mb-1.5 text-xs font-medium text-muted">Involved transactions ({p.transactions.length})</p>
            <div className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto">
              {p.transactions.slice(0, 40).map((tx) => (
                <button
                  key={tx}
                  onClick={() => onSelectTx(tx)}
                  className="rounded border border-line bg-ink/50 px-2 py-1 text-xs text-muted hover:border-sky hover:text-text"
                >
                  {tx}
                </button>
              ))}
              {p.transactions.length > 40 && <span className="py-1 text-xs text-faint">+{p.transactions.length - 40} more</span>}
            </div>
          </div>
        </div>
      )}
    </Async>
  )
}

export function TransactionsExplorerTab({ onSelectTx, activeTxId }) {
  const [f, setF] = useState({ q: '', suspicious: 'all', risk_level: '', payment_method: '', currency: '', min_amount: '', max_amount: '', date_from: '', date_to: '' })
  const [sort, setSort] = useState({ by: 'timestamp', dir: 'desc' })
  const [page, setPage] = useState(1)
  const q = useDebounced(f.q)
  const opts = useApi('/api/transactions/filters')
  const list = useApi('/api/transactions', { ...f, q, page, page_size: 15, sort_by: sort.by, sort_dir: sort.dir })
  const set = (k) => (v) => { setF((s) => ({ ...s, [k]: v })); setPage(1) }
  const toggleSort = (by) => { if (!by) return; setSort((s) => (s.by === by ? { by, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { by, dir: 'desc' })); setPage(1) }
  const reset = () => { setF({ q: '', suspicious: 'all', risk_level: '', payment_method: '', currency: '', min_amount: '', max_amount: '', date_from: '', date_to: '' }); setPage(1) }
  const o = opts.data
  const COLS = [['transaction_id', 'Transaction'], ['timestamp', 'Timestamp'], ['sender_account', 'Sender'], ['receiver_account', 'Receiver'], ['amount_usd', 'Amount'], ['currency', 'Currency'], ['payment_method', 'Method'], ['risk_score', 'Risk'], [null, 'Status']]

  return (
    <div className="space-y-3">
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-faint" />
          <input className="input pl-9" placeholder="Search transaction ID or account" value={f.q} onChange={(e) => set('q')(e.target.value)} />
        </div>
        <Select value={f.suspicious} onChange={set('suspicious')} options={[{ value: 'all', label: 'All transactions' }, { value: 'true', label: 'Suspicious only' }, { value: 'false', label: 'Normal only' }]} />
        <Select value={f.risk_level} onChange={set('risk_level')} options={[{ value: '', label: 'Any risk level' }, ...(o?.risk_levels || []).map((l) => ({ value: l, label: l[0] + l.slice(1).toLowerCase() }))]} />
        <Select value={f.payment_method} onChange={set('payment_method')} options={[{ value: '', label: 'Any method' }, ...(o?.payment_methods || [])]} />
        <Select value={f.currency} onChange={set('currency')} options={[{ value: '', label: 'Any currency' }, ...(o?.currencies || [])]} />
        <input className="input" type="number" min="0" placeholder="Min USD" value={f.min_amount} onChange={(e) => set('min_amount')(e.target.value)} />
        <input className="input" type="number" min="0" placeholder="Max USD" value={f.max_amount} onChange={(e) => set('max_amount')(e.target.value)} />
        <input className="input" type="date" min={o?.date_min} max={o?.date_max} value={f.date_from} onChange={(e) => set('date_from')(e.target.value)} aria-label="From date" />
        <div className="flex gap-2">
          <input className="input" type="date" min={o?.date_min} max={o?.date_max} value={f.date_to} onChange={(e) => set('date_to')(e.target.value)} aria-label="To date" />
          <button className="btn shrink-0 px-3" onClick={reset}>Clear</button>
        </div>
      </div>

      <Panel pad={false}>
        {list.error ? <div className="p-4"><ErrorBox error={list.error} onRetry={list.reload} /></div> : !list.data ? <Spinner /> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    {COLS.map(([k, label]) => (
                      <th key={label} className={`th ${k ? 'cursor-pointer select-none hover:text-text' : ''}`} onClick={() => toggleSort(k)}>
                        <span className="inline-flex items-center gap-1">
                          {label}
                          {sort.by === k && (sort.dir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className={list.loading ? 'opacity-60' : ''}>
                  {list.data.items.map((t) => (
                    <tr
                      key={t.transaction_id}
                      onClick={() => onSelectTx(t.transaction_id, t.sender_account, t.receiver_account)}
                      className={`cursor-pointer border-t border-line hover:bg-raised/60 ${activeTxId === t.transaction_id ? 'bg-sky/10' : ''}`}
                    >
                      <td className="td font-medium text-sky">{t.transaction_id}</td>
                      <td className="td text-muted">{fmtDate(t.timestamp)}</td>
                      <td className="td">{t.sender_account}</td>
                      <td className="td">{t.receiver_account}</td>
                      <td className="td"><span title={fmtUsd(t.amount_usd)}>{fmtAmount(t.amount, t.currency).replace(` ${t.currency}`, '')}</span></td>
                      <td className="td text-muted">{t.currency}</td>
                      <td className="td text-muted">{t.payment_method}</td>
                      <td className="td"><RiskBadge level={t.risk_level} score={t.risk_score} /></td>
                      <td className="td"><StatusPill suspicious={t.is_suspicious} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {list.data.items.length === 0 && <Empty>No transactions match these filters.</Empty>}
            </div>
            <Pager page={list.data.page} totalPages={list.data.total_pages} total={list.data.total} pageSize={list.data.page_size} onPage={setPage} />
          </>
        )}
      </Panel>
    </div>
  )
}

export function AccountsDirectoryTab({ onSelectAccount, activeAccountId }) {
  const [q, setQ] = useState('')
  const [level, setLevel] = useState('')
  const [bank, setBank] = useState('')
  const [sort, setSort] = useState('risk_score')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  const banks = useApi('/api/accounts/banks')
  const list = useApi('/api/accounts', { q: dq, risk_level: level, bank, sort_by: sort, page, page_size: 15 })

  return (
    <div className="space-y-3">
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-faint" />
          <input className="input pl-9" placeholder="Search account ID" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        </div>
        <Select value={level} onChange={(v) => { setLevel(v); setPage(1) }} options={[{ value: '', label: 'Any risk level' }, ...['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((l) => ({ value: l, label: l[0] + l.slice(1).toLowerCase() }))]} />
        <Select value={bank} onChange={(v) => { setBank(v); setPage(1) }} options={[{ value: '', label: 'Any bank' }, ...(banks.data || [])]} />
        <Select value={sort} onChange={setSort} options={[{ value: 'risk_score', label: 'Sort: risk score' }, { value: 'tx_count', label: 'Sort: transactions' }, { value: 'suspicious_count', label: 'Sort: suspicious count' }, { value: 'unique_counterparties', label: 'Sort: counterparties' }, { value: 'total_out_usd', label: 'Sort: amount sent' }]} />
      </div>

      <Panel pad={false}>
        {list.error ? <div className="p-4"><ErrorBox error={list.error} onRetry={list.reload} /></div> : !list.data ? <Spinner /> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>{['Account', 'Bank', 'Transactions', 'In / Out', 'Received', 'Sent', 'Counterparties', 'Suspicious', 'Risk', 'Level'].map((h) => <th key={h} className="th">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {list.data.items.map((a) => (
                    <tr
                      key={a.account_id}
                      onClick={() => onSelectAccount(a.account_id)}
                      className={`cursor-pointer border-t border-line hover:bg-raised/60 ${activeAccountId === a.account_id ? 'bg-sky/10' : ''}`}
                    >
                      <td className="td font-medium text-sky">{a.account_id}</td>
                      <td className="td text-muted">{a.bank}</td>
                      <td className="td">{fmtNum(a.tx_count)}</td>
                      <td className="td text-muted">{a.in_count} / {a.out_count}</td>
                      <td className="td">{fmtUsd(a.total_in_usd, true)}</td>
                      <td className="td">{fmtUsd(a.total_out_usd, true)}</td>
                      <td className="td">{a.unique_counterparties}</td>
                      <td className="td">{a.suspicious_count}</td>
                      <td className="td"><ScoreBar score={a.risk_score} level={a.risk_level} /></td>
                      <td className="td"><RiskBadge level={a.risk_level} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {list.data.items.length === 0 && <Empty>No accounts match.</Empty>}
            </div>
            <Pager page={list.data.page} totalPages={list.data.total_pages} total={list.data.total} pageSize={list.data.page_size} onPage={setPage} />
          </>
        )}
      </Panel>
    </div>
  )
}

export function SuspiciousPatternsTab({ onSelectPattern, activePatternId }) {
  const [type, setType] = useState('')
  const [minRisk, setMinRisk] = useState('0')
  const [page, setPage] = useState(1)
  const sum = useApi('/api/patterns/summary')
  const list = useApi('/api/patterns', { type, min_risk: minRisk, page, page_size: 10 })

  return (
    <div className="space-y-4">
      <Async state={sum}>
        {(s) => (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
              {s.types.map((t) => (
                <button
                  key={t.pattern_type}
                  onClick={() => { setType(type === t.pattern_type ? '' : t.pattern_type); setPage(1) }}
                  className={`panel p-3 text-left transition-colors hover:border-sky/60 ${type === t.pattern_type ? 'border-sky bg-raised/60' : ''}`}
                >
                  <div className="flex items-center gap-2">
                    <i className="h-2.5 w-2.5 rounded-full" style={{ background: PATTERN_COLOR[t.pattern_type] }} />
                    <span className="truncate text-xs font-semibold">{PATTERN_LABEL[t.pattern_type]}</span>
                  </div>
                  <p className="mt-1.5 text-xl font-semibold">{t.count}</p>
                  <p className="text-[11px] text-muted">{t.flagged} flagged · {fmtNum(t.transactions)} txns</p>
                </button>
              ))}
            </div>
            {s.ground_truth_check && (
              <Notice tone="sky">
                <span className="font-medium">Synthetic detector check:</span> Flagged patterns (risk {s.flagged_threshold}+) cover {fmtPct(s.ground_truth_check.recall)} of labelled suspicious transactions ({fmtPct(s.ground_truth_check.precision)} precision).
              </Notice>
            )}
          </>
        )}
      </Async>

      <Panel
        title="Detected patterns"
        subtitle="Click any pattern to highlight it on the network graph and inspect involved accounts"
        pad={false}
        actions={
          <div className="flex gap-2">
            <Select className="h-8 w-40" value={type} onChange={(v) => { setType(v); setPage(1) }} options={[{ value: '', label: 'All types' }, ...Object.entries(PATTERN_LABEL).map(([v, l]) => ({ value: v, label: l }))]} />
            <Select className="h-8 w-32" value={minRisk} onChange={(v) => { setMinRisk(v); setPage(1) }} options={[{ value: '0', label: 'Any risk' }, { value: '50', label: 'Risk 50+' }, { value: '75', label: 'Risk 75+' }]} />
          </div>
        }
      >
        <Async state={list}>
          {(l) => (
            <>
              <div className="divide-y divide-line">
                {l.items.map((p) => (
                  <div
                    key={p.pattern_id}
                    onClick={() => onSelectPattern(p.pattern_type, p.pattern_id)}
                    className={`flex cursor-pointer flex-wrap items-center justify-between gap-4 px-4 py-3 hover:bg-raised/50 ${activePatternId === p.pattern_id ? 'bg-sky/10' : ''}`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <i className="h-2.5 w-2.5 rounded-full" style={{ background: PATTERN_COLOR[p.pattern_type] }} />
                        <span className="text-sm font-semibold">{PATTERN_LABEL[p.pattern_type]}</span>
                        <span className="text-xs text-faint">{p.pattern_id}</span>
                      </div>
                      <p className="mt-1 text-xs text-muted">{p.explanation}</p>
                      <p className="mt-1 text-[11px] text-faint">{p.account_count} accounts · {p.transaction_count} txns · {fmtUsd(p.total_amount_usd)}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <RiskBadge level={p.risk_score >= 75 ? 'CRITICAL' : p.risk_score >= 50 ? 'HIGH' : 'MEDIUM'} score={p.risk_score} />
                      <span className="btn h-8 text-xs">Highlight</span>
                    </div>
                  </div>
                ))}
                {l.items.length === 0 && <Empty>No patterns match these filters.</Empty>}
              </div>
              <Pager page={l.page} totalPages={l.total_pages} total={l.total} pageSize={l.page_size} onPage={setPage} />
            </>
          )}
        </Async>
      </Panel>
    </div>
  )
}
