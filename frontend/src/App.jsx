import { Navigate, Route, Routes, useParams } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import Dashboard from './pages/Dashboard'
import NetworkIntelligence from './pages/NetworkIntelligence'
import RiskAnalysis from './pages/RiskAnalysis'
import QuantumLab from './pages/QuantumLab'

function RedirectTx() {
  const { txId } = useParams()
  return <Navigate to={txId ? `/network?tx=${txId}` : '/network'} replace />
}

function RedirectAccount() {
  const { accountId } = useParams()
  return <Navigate to={accountId ? `/network?account=${accountId}` : '/network?tab=accounts'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Dashboard />} />
        <Route path="network" element={<NetworkIntelligence />} />
        <Route path="risk" element={<RiskAnalysis />} />
        <Route path="quantum" element={<QuantumLab />} />

        {/* Legacy route redirects so deep links continue to work */}
        <Route path="transactions" element={<Navigate to="/network?tab=transactions" replace />} />
        <Route path="transactions/:txId" element={<RedirectTx />} />
        <Route path="accounts" element={<Navigate to="/network?tab=accounts" replace />} />
        <Route path="accounts/:accountId" element={<RedirectAccount />} />
        <Route path="graph" element={<Navigate to="/network" replace />} />
        <Route path="patterns" element={<Navigate to="/network?tab=patterns" replace />} />
        <Route path="ml" element={<Navigate to="/risk?tab=ml" replace />} />
        <Route path="explain" element={<Navigate to="/risk?tab=explain" replace />} />
        <Route path="models" element={<Navigate to="/quantum" replace />} />
        <Route path="reports" element={<Navigate to="/network?tab=reports" replace />} />
        <Route path="settings" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
