import { useState } from 'react'
import { Outlet, NavLink } from 'react-router-dom'
import { Activity, Atom, LayoutDashboard, PanelLeftClose, PanelLeftOpen, Settings, Share2, ShieldAlert, TriangleAlert } from 'lucide-react'
import { useDataset } from '../context/DatasetContext'
import SettingsDrawer from '../components/SettingsDrawer'
import { fmtNum } from '../utils/format'

const NAV = [
  ['/', 'Dashboard', LayoutDashboard],
  ['/network', 'Network Intelligence', Share2],
  ['/risk', 'Risk Analysis', ShieldAlert],
  ['/quantum', 'Quantum Lab', Atom],
]

function DataSource({ collapsed }) {
  const { info, error } = useDataset()
  if (collapsed) {
    return (
      <div className="flex justify-center py-2" title={info?.is_synthetic ? 'DEMO MODE — Synthetic Demo Dataset' : info?.label || 'Data source'}>
        {error ? <TriangleAlert className="h-4 w-4 text-critical" /> : info?.is_synthetic ? <TriangleAlert className="h-4 w-4 text-amber" /> : <Activity className="h-4 w-4 text-mint" />}
      </div>
    )
  }
  if (error) return <div className="rounded-lg border border-critical/40 bg-critical/10 p-3 text-xs">Backend unreachable</div>
  if (!info) return <div className="h-24 animate-pulse rounded-lg bg-raised" />
  return (
    <div className="rounded-lg border border-line bg-ink/60 p-3 text-xs">
      <div className="flex items-center justify-between">
        <span className={`text-[11px] font-semibold uppercase tracking-wider ${info.is_synthetic ? 'text-amber' : 'text-mint'}`}>
          {info.is_synthetic ? 'DEMO MODE' : 'IBM AML'}
        </span>
        <span className="text-[11px] text-faint">{fmtNum(info.n_transactions)} txns</span>
      </div>
      <p className="mt-1 text-sm font-medium text-text">{info.is_synthetic ? 'Synthetic Demo Dataset' : info.label}</p>
      {info.is_synthetic ? (
        <p className="mt-1.5 flex gap-1.5 text-amber/90">
          <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>Synthetic transactions — not real financial data.</span>
        </p>
      ) : (
        <p className="mt-1 text-muted">
          {fmtNum(info.n_accounts)} accts · {info.sampling_report?.strategy || 'sampled'}
        </p>
      )}
    </div>
  )
}

function ModeBanner({ onOpenSettings }) {
  const { info } = useDataset()
  if (!info) return null
  return info.is_synthetic ? (
    <button onClick={onOpenSettings} className="flex items-center gap-2 rounded-full border border-amber/40 bg-amber/10 px-3 py-1 text-xs font-medium text-amber hover:border-amber">
      <TriangleAlert className="h-3.5 w-3.5 shrink-0" />
      <span>DEMO MODE · Synthetic Demo Dataset</span>
      <span className="hidden text-amber/80 lg:inline">— Synthetic transactions (click to switch)</span>
    </button>
  ) : (
    <button onClick={onOpenSettings} className="flex items-center gap-2 rounded-full border border-mint/40 bg-mint/10 px-3 py-1 text-xs font-medium text-mint hover:border-mint">
      <Activity className="h-3.5 w-3.5 shrink-0" />
      <span>{info.label} · {fmtNum(info.n_transactions)} txns ({info.sampling_report?.strategy})</span>
    </button>
  )
}

export default function AppLayout() {
  const { info } = useDataset()
  const [collapsed, setCollapsed] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const datasetKey = info ? `${info.mode}:${info.n_transactions}:${info.sampling_report?.strategy || ''}:${info.sampling_report?.seed ?? ''}` : 'init'

  return (
    <div className="flex h-full">
      <aside className={`hidden shrink-0 flex-col border-r border-line bg-panel/75 p-3 backdrop-blur transition-all duration-200 md:flex ${collapsed ? 'w-16' : 'w-64'}`}>
        <div className={`mb-6 flex items-center ${collapsed ? 'justify-center' : 'justify-between'} px-1 pt-1`}>
          <div className="flex items-center gap-2.5 overflow-hidden">
            <svg width="28" height="28" viewBox="0 0 32 32" className="shrink-0" aria-hidden>
              <circle cx="9" cy="10" r="4" fill="#34D399" />
              <circle cx="23" cy="9" r="3" fill="#38BDF8" />
              <circle cx="16" cy="23" r="5" fill="#8B5CF6" />
              <path d="M9 10L23 9L16 23Z" stroke="#8A99B8" fill="none" />
            </svg>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold leading-tight">QuantumGraph AML</p>
                <p className="truncate text-[11px] text-muted">Hybrid Intelligence</p>
              </div>
            )}
          </div>
          {!collapsed && (
            <button onClick={() => setCollapsed(true)} className="rounded-md p-1 text-muted hover:bg-raised hover:text-text" title="Collapse sidebar" aria-label="Collapse sidebar">
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {collapsed && (
          <button onClick={() => setCollapsed(false)} className="mb-3 flex items-center justify-center rounded-lg p-2 text-muted hover:bg-raised hover:text-text" title="Expand sidebar" aria-label="Expand sidebar">
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        )}

        <nav className="flex-1 space-y-1">
          {NAV.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                `flex items-center ${collapsed ? 'justify-center px-2' : 'gap-3 px-3'} rounded-lg py-2.5 text-sm font-medium transition-colors ${
                  isActive ? 'bg-raised text-text shadow-[inset_2px_0_0_#38BDF8]' : 'text-muted hover:bg-raised/60 hover:text-text'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="space-y-2.5 pt-3">
          <DataSource collapsed={collapsed} />
          <button
            onClick={() => setSettingsOpen(true)}
            title="Settings & Dataset Configuration"
            aria-label="Settings"
            className={`flex w-full items-center ${collapsed ? 'justify-center px-2' : 'gap-2.5 px-3'} rounded-lg border border-transparent py-2 text-xs text-muted transition-colors hover:border-line hover:bg-raised/60 hover:text-text`}
          >
            <Settings className="h-4 w-4 shrink-0" />
            {!collapsed && <span>Settings</span>}
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-line bg-ink/60 px-4 py-2.5 backdrop-blur lg:px-6">
          <ModeBanner onOpenSettings={() => setSettingsOpen(true)} />
          <div className="flex items-center gap-2">
            <nav className="flex gap-1 overflow-x-auto md:hidden">
              {NAV.map(([to, label]) => (
                <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `whitespace-nowrap rounded-md px-2.5 py-1 text-xs font-medium ${isActive ? 'bg-raised text-text' : 'text-muted'}`}>
                  {label.split(' ')[0]}
                </NavLink>
              ))}
            </nav>
            <button onClick={() => setSettingsOpen(true)} className="rounded-lg border border-line bg-raised/60 p-1.5 text-muted hover:border-sky/60 hover:text-text md:hidden" title="Settings" aria-label="Open settings">
              <Settings className="h-4 w-4" />
            </button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <Outlet key={datasetKey} context={{ openSettings: () => setSettingsOpen(true) }} />
        </main>
      </div>

      <SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </div>
  )
}
