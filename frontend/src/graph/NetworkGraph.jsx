import { useCallback, useEffect, useMemo, useState } from 'react'
import { BaseEdge, Controls, Handle, MarkerType, Position, ReactFlow, ReactFlowProvider, useInternalNode, useReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { RISK_COLOR, fmtUsd } from '../utils/format'

const radiusOf = (n) => Math.round(8 + Math.min(14, Math.sqrt(n.tx_count || 1) * 1.5))

function AcctNode({ data, selected }) {
  const r = data.radius
  const c = RISK_COLOR[data.risk_level]
  const isSelected = selected || data.is_selected || data.is_focus || data.match
  return (
    <div style={{ width: r * 2, height: r * 2, opacity: data.dim ? 0.25 : 1 }}
      className="relative flex items-center justify-center rounded-full transition-opacity">
      <div className="absolute inset-0 rounded-full"
        style={{ background: data.suspicious ? `${c}33` : '#15203A', border: `${isSelected ? 3 : 2}px solid ${data.is_selected || data.match ? '#38BDF8' : c}`, boxShadow: data.is_selected ? '0 0 18px rgba(56,189,248,0.75)' : (data.risk_level === 'CRITICAL' || data.is_focus ? `0 0 16px ${c}66` : 'none') }} />
      {r >= 14 && <span className="relative text-[9px] font-medium text-text">{data.label.replace('ACC', '')}</span>}
      <Handle type="target" position={Position.Top} style={{ opacity: 0, pointerEvents: 'none' }} />
      <Handle type="source" position={Position.Bottom} style={{ opacity: 0, pointerEvents: 'none' }} />
      {data.role && <span className="absolute -bottom-4 whitespace-nowrap text-[9px] text-muted">{data.role}</span>}
    </div>
  )
}

function FlowEdge({ id, source, target, data, markerEnd, style }) {
  const s = useInternalNode(source)
  const t = useInternalNode(target)
  if (!s || !t) return null
  const ctr = (n) => ({ x: n.internals.positionAbsolute.x + (n.measured?.width ?? n.data.radius * 2) / 2, y: n.internals.positionAbsolute.y + (n.measured?.height ?? n.data.radius * 2) / 2 })
  const a = ctr(s), b = ctr(t)
  const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1
  const ux = dx / len, uy = dy / len
  const sx = a.x + ux * (s.data.radius + 1), sy = a.y + uy * (s.data.radius + 1)
  const ex = b.x - ux * (t.data.radius + 4), ey = b.y - uy * (t.data.radius + 4)
  const off = data.bidirectional ? 24 : 0
  const cx = (sx + ex) / 2 - uy * off, cy = (sy + ey) / 2 + ux * off
  return <BaseEdge id={id} path={`M ${sx},${sy} Q ${cx},${cy} ${ex},${ey}`} markerEnd={markerEnd} style={style} interactionWidth={16} className={data.is_suspicious ? 'edge-susp' : ''} />
}

const nodeTypes = { acct: AcctNode }
const edgeTypes = { flow: FlowEdge }

function Inner({ data, onNodeClick, onEdgeClick, highlight, showNormal, height, fitKey, selectedNodeId, selectedEdgeId }) {
  const [hover, setHover] = useState(null)
  const { fitView } = useReactFlow()
  const q = (highlight || '').trim().toLowerCase()

  const visibleEdges = useMemo(() => data.edges.filter((e) => showNormal || e.is_suspicious || e.max_risk_score >= 50 || e.id === selectedEdgeId), [data, showNormal, selectedEdgeId])
  const visibleIds = useMemo(() => new Set(visibleEdges.flatMap((e) => [e.source, e.target])), [visibleEdges])

  const nodes = useMemo(() => data.nodes.filter((n) => visibleIds.has(n.id) || n.is_focus || n.id === selectedNodeId).map((n) => {
    const radius = radiusOf(n)
    const match = q && n.id.toLowerCase().includes(q)
    return { id: n.id, type: 'acct', position: { x: n.x - radius, y: n.y - radius }, width: radius * 2, height: radius * 2, data: { ...n, radius, match, is_selected: n.id === selectedNodeId, dim: !!q && !match } }
  }), [data, visibleIds, q, selectedNodeId])

  const edges = useMemo(() => visibleEdges.map((e) => {
    const isSel = e.id === selectedEdgeId
    const color = isSel ? '#38BDF8' : (e.is_suspicious ? '#F43F5E' : '#4B5C80')
    const baseW = Math.max(1, Math.min(5, 0.6 + Math.log10(Math.max(e.total_amount_usd, 10)) * 0.65))
    return { id: e.id, source: e.source, target: e.target, type: 'flow', data: e, markerEnd: { type: MarkerType.ArrowClosed, color, width: isSel ? 11 : 9, height: isSel ? 11 : 9, markerUnits: 'userSpaceOnUse' },
      style: { stroke: color, strokeWidth: isSel ? Math.max(3, baseW + 1.5) : baseW, opacity: isSel ? 1 : (e.is_suspicious ? 0.95 : 0.55) } }
  }), [visibleEdges, selectedEdgeId])

  useEffect(() => { const t = setTimeout(() => fitView({ padding: 0.18, duration: 250 }), 60); return () => clearTimeout(t) }, [fitKey, data, showNormal, fitView])

  const track = useCallback((e, payload) => setHover(payload ? { ...payload, x: e.clientX, y: e.clientY } : null), [])
  return (
    <div style={{ height }} className="relative overflow-hidden rounded-lg" onMouseLeave={() => setHover(null)}>
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} minZoom={0.15} maxZoom={3} nodesDraggable nodesConnectable={false} proOptions={{ hideAttribution: true }}
        onNodeClick={(_, n) => onNodeClick?.(n.data)} onEdgeClick={(_, e) => onEdgeClick?.(e.data)}
        onNodeMouseEnter={(ev, n) => track(ev, { kind: 'node', d: n.data })} onNodeMouseMove={(ev, n) => track(ev, { kind: 'node', d: n.data })} onNodeMouseLeave={() => setHover(null)}
        onEdgeMouseEnter={(ev, e) => track(ev, { kind: 'edge', d: e.data })} onEdgeMouseMove={(ev, e) => track(ev, { kind: 'edge', d: e.data })} onEdgeMouseLeave={() => setHover(null)}>
        <Controls showInteractive={false} position="bottom-left" />
      </ReactFlow>
      {nodes.length === 0 && <div className="absolute inset-0 flex items-center justify-center text-sm text-muted">No transactions match the current filters.</div>}
      <div className="pointer-events-none absolute bottom-3 right-3 rounded-lg border border-line bg-panel/90 p-2.5 text-[11px] text-muted">
        {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((l) => <span key={l} className="mr-2.5 inline-flex items-center gap-1"><i className="inline-block h-2 w-2 rounded-full" style={{ background: RISK_COLOR[l] }} />{l[0] + l.slice(1).toLowerCase()}</span>)}
        <span className="mt-1 block">Node size = activity, edge width = amount, dashed red = suspicious</span>
      </div>
      {hover && (
        <div className="pointer-events-none fixed z-50 max-w-xs rounded-lg border border-line bg-panel p-3 text-xs shadow-xl" style={{ left: hover.x + 14, top: hover.y + 14 }}>
          {hover.kind === 'node' ? (
            <>
              <p className="text-sm font-semibold">{hover.d.id}</p>
              <p className="text-muted">{hover.d.bank}</p>
              <p className="mt-1">Risk {Math.round(hover.d.risk_score)} ({hover.d.risk_level.toLowerCase()}) - {hover.d.tx_count} transactions</p>
              {hover.d.role && <p className="text-muted">Role: {hover.d.role}</p>}
            </>
          ) : (
            <>
              <p className="text-sm font-semibold">{hover.d.source} to {hover.d.target}</p>
              <p>{hover.d.count} transaction{hover.d.count > 1 ? 's' : ''} - {fmtUsd(hover.d.total_amount_usd)}</p>
              <p className="text-muted">{hover.d.suspicious_count} labelled suspicious - max risk {Math.round(hover.d.max_risk_score)}</p>
            </>
          )}
        </div>
      )}
    </div>
  )
}

export default function NetworkGraph(props) {
  return <ReactFlowProvider><Inner {...props} /></ReactFlowProvider>
}
