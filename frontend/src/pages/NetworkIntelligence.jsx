import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Atom, Filter, RotateCcw, Search } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { Async, Drawer, PageHeader, Panel, Select, Tabs } from '../components/ui'
import NetworkGraph from '../graph/NetworkGraph'
import ReportExporter from '../components/ReportExporter'
import { QuantumSubnetworkPanel } from '../components/QuantumWidgets'
import {
  AccountInvestigation,
  AccountsDirectoryTab,
  PatternInvestigation,
  SuspiciousPatternsTab,
  TransactionsExplorerTab,
} from '../components/NetworkPanels'
import { PATTERN_LABEL } from '../utils/format'

const VIEWS = [
  ['overview', 'Suspicious Network'],
  ['fan_in', 'Fan-in'],
  ['fan_out', 'Fan-out'],
  ['layering', 'Layering'],
  ['circular', 'Circular'],
  ['rapid_movement', 'Rapid Movement'],
  ['burst', 'Bursts'],
  ['structuring', 'Structuring'],
]

export default function NetworkIntelligence() {
  const [sp, setSp] = useSearchParams()
  const accountParam = sp.get('account') || ''
  const txParam = sp.get('tx') || ''
  const viewParam = sp.get('view') || 'overview'
  const patternParam = sp.get('pattern') || ''

  const [tab, setTab] = useState(sp.get('tab') || 'transactions')
  const [searchInput, setSearchInput] = useState(txParam || accountParam || '')
  const [showNormal, setShowNormal] = useState(!!accountParam)
  const [context, setContext] = useState(false)
  const [depth, setDepth] = useState(1)
  const [highlight, setHighlight] = useState('')
  const [riskFilter, setRiskFilter] = useState('')
  const [minAmount, setMinAmount] = useState('')
  const [maxAmount, setMaxAmount] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [showFilters, setShowFilters] = useState(false)
  const [fitKey, setFitKey] = useState(0)

  // Selection state inside the right-hand Investigation Panel
  const [sel, setSel] = useState(() => {
    if (txParam) return { kind: 'tx', txId: txParam }
    if (accountParam) return { kind: 'account', accountId: accountParam }
    if (patternParam) return { kind: 'pattern', patternId: patternParam }
    return null
  })
  const [reportModal, setReportModal] = useState(null)
  const [quantumOpen, setQuantumOpen] = useState(false)

  const txOpts = useApi('/api/transactions/filters')
  const topAccounts = useApi('/api/accounts', { sort_by: 'risk_score', page_size: 6 })

  // Sync URL ?tx=... by fetching transaction to locate its sender->receiver edge in the graph
  useEffect(() => {
    if (!txParam) return
    let active = true
    api.get(`/api/transactions/${txParam}`).then((d) => {
      if (!active) return
      const t = d.transaction
      setSel({
        kind: 'tx',
        txId: t.transaction_id,
        edge: { id: `${t.sender_account}->${t.receiver_account}`, source: t.sender_account, target: t.receiver_account, transaction_ids: [t.transaction_id] },
      })
      setShowNormal(true)
    }).catch(() => {})
    return () => { active = false }
  }, [txParam])

  const graphAccount = accountParam || (sel?.kind === 'tx' && sel?.edge?.source) || ''
  const isPattern = !graphAccount && viewParam !== 'overview'
  const path = graphAccount ? `/api/graph/account/${graphAccount}` : '/api/graph'
  const graphParams = graphAccount
    ? {
        depth,
        include_normal: showNormal,
        max_edges: 200,
        risk_level: riskFilter,
        min_amount: minAmount,
        max_amount: maxAmount,
        date_from: dateFrom,
        date_to: dateTo,
      }
    : {
        view: viewParam,
        pattern_id: patternParam,
        include_normal: showNormal,
        context,
        top_n: 12,
        max_edges: 220,
        risk_level: riskFilter,
        min_amount: minAmount,
        max_amount: maxAmount,
        date_from: dateFrom,
        date_to: dateTo,
      }

  const g = useApi(path, graphParams)

  const selectAccount = (id, expand = false) => {
    setSel({ kind: 'account', accountId: id })
    setSearchInput(id)
    if (expand) {
      setShowNormal(true)
      setSp({ account: id })
      setFitKey((k) => k + 1)
    }
  }

  const expandGraph = (id, d = 1) => {
    setDepth(d)
    setShowNormal(true)
    setSel({ kind: 'account', accountId: id })
    setSp({ account: id })
    setFitKey((k) => k + 1)
  }

  const selectTx = (txId, sender, receiver) => {
    const edge = sender && receiver ? { id: `${sender}->${receiver}`, source: sender, target: receiver, transaction_ids: [txId] } : undefined
    setSel({ kind: 'tx', txId, edge })
    setSearchInput(txId)
    if (sender) {
      setShowNormal(true)
      setSp({ account: sender, tx: txId })
      setFitKey((k) => k + 1)
    } else {
      setSp({ tx: txId })
    }
  }

  const selectPattern = (patternType, patternId) => {
    setSel({ kind: 'pattern', patternId })
    setSp({ view: patternType, pattern: patternId })
    setFitKey((k) => k + 1)
  }

  const resetGraph = () => {
    setSearchInput('')
    setHighlight('')
    setRiskFilter('')
    setMinAmount('')
    setMaxAmount('')
    setDateFrom('')
    setDateTo('')
    setShowNormal(false)
    setSel(null)
    setSp({})
    setFitKey((k) => k + 1)
  }

  const handleSearch = (e) => {
    e.preventDefault()
    const v = searchInput.trim().toUpperCase()
    if (!v) return
    if (v.startsWith('TX')) {
      api.get(`/api/transactions/${v}`).then((d) => {
        const t = d.transaction
        selectTx(t.transaction_id, t.sender_account, t.receiver_account)
      }).catch(() => {
        setSel({ kind: 'tx', txId: v })
        setSp({ tx: v })
      })
    } else {
      expandGraph(v, 1)
    }
  }

  const activeAccountId = sel?.kind === 'account' ? sel.accountId : (graphAccount || null)
  const activeTxId = sel?.kind === 'tx' ? sel.txId : null
  const activeEdgeId = sel?.kind === 'tx' ? sel.edge?.id : null
  const activePatternId = sel?.kind === 'pattern' ? sel.patternId : (patternParam || g.data?.meta?.pattern_id || null)

  return (
    <div className="space-y-5">
      <PageHeader
        title="Network Intelligence"
        subtitle="Unified AML workspace: inspect transaction flows, investigate accounts, trace suspicious patterns, and export reports."
        actions={
          <form className="flex flex-wrap gap-2" onSubmit={handleSearch}>
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-faint" />
              <input
                className="input w-64 pl-9"
                placeholder="Account or Txn ID (ACC0042 / TX...)"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <button className="btn btn-primary">Investigate</button>
          </form>
        }
      />

      {/* Graph View Switcher & Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-lg border border-line bg-ink/60 p-1">
          {VIEWS.map(([v, l]) => (
            <button
              key={v}
              onClick={() => { setSel(null); setSp(v === 'overview' ? {} : { view: v }); setFitKey((k) => k + 1) }}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${!graphAccount && viewParam === v ? 'bg-raised text-text' : 'text-muted hover:text-text'}`}
            >
              {l}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            className="btn h-8 border-violet/40 text-xs text-violet hover:border-violet"
            onClick={() => setQuantumOpen(true)}
            title="Run experimental quantum comparison on visible subnetwork"
          >
            <Atom className="h-3.5 w-3.5" /> Quantum Subnetwork
          </button>
          <button className={`btn h-8 text-xs ${showFilters ? 'border-sky text-sky' : ''}`} onClick={() => setShowFilters((s) => !s)}>
            <Filter className="h-3.5 w-3.5" /> Graph filters
          </button>
          <button className="btn h-8 text-xs" onClick={resetGraph}>
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </button>
        </div>
      </div>

      {showFilters && (
        <Panel className="py-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <Select
              className="h-8 text-xs"
              value={riskFilter}
              onChange={setRiskFilter}
              options={[
                { value: '', label: 'All risk levels' },
                { value: 'CRITICAL', label: 'Critical only' },
                { value: 'HIGH,CRITICAL', label: 'High & Critical' },
                { value: 'MEDIUM,HIGH,CRITICAL', label: 'Medium+' },
              ]}
            />
            <input className="input h-8 text-xs" type="number" min="0" placeholder="Min USD" value={minAmount} onChange={(e) => setMinAmount(e.target.value)} />
            <input className="input h-8 text-xs" type="number" min="0" placeholder="Max USD" value={maxAmount} onChange={(e) => setMaxAmount(e.target.value)} />
            <input className="input h-8 text-xs" type="date" min={txOpts.data?.date_min} max={txOpts.data?.date_max} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} aria-label="From date" />
            <input className="input h-8 text-xs" type="date" min={txOpts.data?.date_min} max={txOpts.data?.date_max} value={dateTo} onChange={(e) => setDateTo(e.target.value)} aria-label="To date" />
            <input className="input h-8 text-xs" placeholder="Highlight node ID" value={highlight} onChange={(e) => setHighlight(e.target.value)} />
          </div>
        </Panel>
      )}

      {/* Main Workspace: Graph (8 cols) + Investigation Panel (4 cols) */}
      <div className="grid gap-5 xl:grid-cols-12">
        <Panel
          className="xl:col-span-8"
          pad={false}
          title={
            graphAccount
              ? `Network neighbourhood of ${graphAccount}`
              : isPattern
                ? `${PATTERN_LABEL[viewParam] || viewParam} pattern`
                : 'Suspicious transaction network (top-risk cluster)'
          }
          subtitle={g.data?.meta?.description}
          actions={
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <label className="flex cursor-pointer items-center gap-1.5 text-muted">
                <input type="checkbox" checked={showNormal} onChange={(e) => setShowNormal(e.target.checked)} />
                Show normal txns
              </label>
              {graphAccount && (
                <label className="flex items-center gap-1.5 text-muted">
                  Depth
                  <Select className="h-7 w-16 text-xs" value={String(depth)} onChange={(v) => setDepth(Number(v))} options={['1', '2']} />
                </label>
              )}
              {isPattern && (
                <label className="flex cursor-pointer items-center gap-1.5 text-muted">
                  <input type="checkbox" checked={context} onChange={(e) => setContext(e.target.checked)} />
                  Hub context
                </label>
              )}
              {isPattern && g.data?.patterns?.length > 0 && (
                <Select
                  className="h-7 w-48 text-xs"
                  value={g.data.meta.pattern_id}
                  onChange={(v) => selectPattern(viewParam, v)}
                  options={g.data.patterns.map((p) => ({ value: p.pattern_id, label: `${p.pattern_id} (risk ${Math.round(p.risk_score)})` }))}
                />
              )}
            </div>
          }
        >
          {g.data?.meta?.truncated && (
            <div className="border-b border-line bg-amber/5 px-4 py-1.5 text-xs text-amber">
              Bounded sample shown (prioritising suspicious and high-value edges so the graph stays readable).
            </div>
          )}
          <Async state={g} label="Building bounded network graph">
            {(d) => (
              <NetworkGraph
                data={d}
                height={540}
                showNormal={showNormal}
                highlight={highlight}
                fitKey={fitKey}
                selectedNodeId={activeAccountId}
                selectedEdgeId={activeEdgeId}
                onNodeClick={(n) => selectAccount(n.id, false)}
                onEdgeClick={(e) => setSel({ kind: 'tx', txId: e.transaction_ids?.[0], edge: e })}
              />
            )}
          </Async>
        </Panel>

        <Panel
          className="xl:col-span-4"
          title="Investigation Panel"
          subtitle={sel ? 'Live account, transaction, or pattern details' : 'Select a node, edge, transaction, or pattern'}
        >
          {sel?.kind === 'account' && (
            <AccountInvestigation
              accountId={sel.accountId}
              onSelectAccount={(id) => selectAccount(id, true)}
              onSelectTx={selectTx}
              onExpandGraph={expandGraph}
              onHighlightPattern={selectPattern}
              onExportReport={(type, id) => setReportModal({ type, id })}
            />
          )}

          {sel?.kind === 'tx' && (
            <TransactionInvestigation
              txId={sel.txId}
              edge={sel.edge}
              onSelectTx={selectTx}
              onSelectAccount={(id) => selectAccount(id, true)}
              onExpandGraph={expandGraph}
              onHighlightPattern={selectPattern}
              onExportReport={(type, id) => setReportModal({ type, id })}
            />
          )}

          {(sel?.kind === 'pattern' || (!sel && isPattern && activePatternId)) && (
            <PatternInvestigation
              patternId={activePatternId}
              onSelectAccount={(id) => selectAccount(id, true)}
              onSelectTx={(id) => selectTx(id)}
              onExportReport={(type, id) => setReportModal({ type, id })}
            />
          )}

          {!sel && !isPattern && (
            <div className="space-y-4 text-sm">
              <p className="text-muted">
                Click any <strong>node</strong> (account) or <strong>edge</strong> (transaction) in the graph, or select a row from the explorer tabs below.
              </p>
              <div className="rounded-lg border border-line bg-ink/50 p-3 text-xs text-muted">
                <p className="font-semibold text-text">Quick-pick high-risk accounts</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {topAccounts.data?.items?.map((a) => (
                    <button
                      key={a.account_id}
                      onClick={() => selectAccount(a.account_id, true)}
                      className="rounded border border-line bg-panel px-2 py-1 text-sky hover:border-sky"
                    >
                      {a.account_id} ({Math.round(a.risk_score)})
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </Panel>
      </div>

      {/* Bottom Integrated Explorer Tabs */}
      <div className="space-y-3">
        <Tabs
          value={tab}
          onChange={setTab}
          tabs={[
            { value: 'transactions', label: 'Transactions' },
            { value: 'accounts', label: 'Accounts' },
            { value: 'patterns', label: 'Suspicious Patterns' },
            { value: 'reports', label: 'Investigation Reports' },
          ]}
        />

        {tab === 'transactions' && <TransactionsExplorerTab onSelectTx={selectTx} activeTxId={activeTxId} />}
        {tab === 'accounts' && <AccountsDirectoryTab onSelectAccount={(id) => selectAccount(id, true)} activeAccountId={activeAccountId} />}
        {tab === 'patterns' && <SuspiciousPatternsTab onSelectPattern={selectPattern} activePatternId={activePatternId} />}
        {tab === 'reports' && (
          <ReportExporter
            targetType={sel?.kind === 'tx' ? 'transaction' : 'account'}
            targetId={sel?.kind === 'tx' ? sel.txId : activeAccountId || topAccounts.data?.items?.[0]?.account_id || ''}
          />
        )}
      </div>

      <Drawer
        open={!!reportModal}
        onClose={() => setReportModal(null)}
        title={reportModal ? `Export Investigation Report (${reportModal.type} ${reportModal.id})` : 'Investigation Report'}
        width="max-w-2xl"
      >
        {reportModal && <ReportExporter targetType={reportModal.type} targetId={reportModal.id} />}
      </Drawer>

      <Drawer
        open={quantumOpen}
        onClose={() => setQuantumOpen(false)}
        title="Experimental Quantum Subnetwork Analysis"
        width="max-w-3xl"
      >
        <QuantumSubnetworkPanel accountIds={(g.data?.nodes || []).map((n) => n.id)} />
      </Drawer>
    </div>
  )
}
