import { useState, useRef, useCallback, useEffect } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import { streamImpact, getComponents } from '../lib/api.js'
import {
  Zap, Loader2, AlertCircle, X, ChevronRight, Brain,
  Cog, Thermometer, Gauge, Cpu, CircleDot, Cable, Database, Box,
  AlertTriangle, CheckCircle, ShieldAlert, Info, FlaskConical, GitCommitHorizontal,
} from 'lucide-react'

const NODE_META = {
  DesignChange:  { icon: GitCommitHorizontal, label: 'Design Change' },
  Actuator:      { icon: Cog,          label: 'Actuator' },
  HeatExchanger: { icon: Thermometer,  label: 'Heat Exchanger' },
  Sensor:        { icon: Gauge,        label: 'Sensor' },
  Controller:    { icon: Cpu,          label: 'Controller' },
  Valve:         { icon: CircleDot,    label: 'Valve' },
  Conduit:       { icon: Cable,        label: 'Hose / Conduit' },
  Reservoir:     { icon: Database,     label: 'Reservoir' },
  Structure:     { icon: Box,          label: 'Structure' },
  FailureMode:   { icon: AlertTriangle, label: 'Failure Mode' },
  FailureRecord: { icon: Brain,         label: 'Warranty Record' },
  Simulation:    { icon: FlaskConical,  label: 'Simulation' },
}

const RISK_STYLES = {
  HIGH:    { bg: 'bg-red-500/10',    border: 'border-red-500/30',    text: 'text-red-400',    icon: ShieldAlert },
  MEDIUM:  { bg: 'bg-amber-500/10',  border: 'border-amber-500/30',  text: 'text-amber-400',  icon: AlertTriangle },
  LOW:     { bg: 'bg-green-500/10',  border: 'border-green-500/30',  text: 'text-green-400',  icon: CheckCircle },
  UNKNOWN: { bg: 'bg-slate-500/10',  border: 'border-slate-500/30',  text: 'text-slate-400',  icon: Info },
}

const EXAMPLE_CHANGES = [
  { component: 'coolant_pump', change: 'Increase impeller speed by 15% to improve coolant flow' },
  { component: 'radiator',     change: 'Reduce end-tank wall thickness by 0.5mm for cost savings' },
  { component: 'egr_cooler',   change: 'Switch fin brazing alloy to lower-cost variant' },
  { component: 'battery_plate', change: 'Increase fast-charge power target to 200kW' },
]

export default function ImpactAnalysis() {
  const [components, setComponents] = useState([])
  const [component, setComponent] = useState('coolant_pump')
  const [change, setChange]     = useState('')
  const [status, setStatus]     = useState('idle')
  const [steps, setSteps]       = useState([])
  const [graphData, setGraphData] = useState({ nodes: [], links: [] })
  const [stats, setStats]       = useState(null)
  const [risk, setRisk]         = useState(null)
  const [memory, setMemory]     = useState(null)
  const [selected, setSelected] = useState(null)
  const [error, setError]       = useState('')

  const esRef = useRef(null)

  useEffect(() => {
    getComponents().then(setComponents).catch(() => setComponents([]))
  }, [])

  const abort = useCallback(() => {
    if (esRef.current) { esRef.current.close(); esRef.current = null }
  }, [])
  useEffect(() => () => abort(), [abort])

  function analyze() {
    if (!component || !change.trim()) return
    abort()
    setStatus('loading')
    setSteps([])
    setGraphData({ nodes: [], links: [] })
    setStats(null)
    setRisk(null)
    setMemory(null)
    setSelected(null)
    setError('')

    const es = streamImpact(component, change.trim())
    esRef.current = es

    es.onmessage = (e) => {
      if (e.data === '[DONE]') { es.close(); return }
      const event = JSON.parse(e.data)
      if (event.type === 'step') {
        setSteps(prev => [...prev, event.message])
        if (event.step === 'memory_recall' && event.matches?.length) {
          setMemory(event.matches)
        }
      } else if (event.type === 'result') {
        setGraphData({ nodes: event.nodes, links: event.edges })
        setStats(event.stats)
        setRisk(event.risk)
        setStatus('done')
        es.close()
      } else if (event.type === 'error') {
        setError(event.message)
        setStatus('error')
        es.close()
      }
    }
    es.onerror = () => {
      setError('Connection lost. Is the Aeon backend running?')
      setStatus('error')
      es.close()
    }
  }

  const paintNode = useCallback((node, ctx, globalScale) => {
    const isSelected = selected?.id === node.id
    const color = node.color || '#64748b'
    const size = node.type === 'DesignChange' ? 12 : node.type === 'FailureMode' ? 9 : 8

    if (node.type === 'DesignChange') {
      ctx.beginPath()
      ctx.arc(node.x, node.y, size + 8, 0, 2 * Math.PI)
      ctx.fillStyle = `${color}15`
      ctx.fill()
    }

    ctx.beginPath()
    ctx.arc(node.x, node.y, size, 0, 2 * Math.PI)
    ctx.fillStyle = isSelected ? '#ffffff' : color
    ctx.fill()
    ctx.strokeStyle = isSelected ? color : `${color}88`
    ctx.lineWidth   = isSelected ? 2.5 : 1.5
    ctx.stroke()

    if (globalScale >= 0.9 || node.type === 'DesignChange') {
      const label = node.label || node.id
      const fs = Math.max(10 / globalScale, 4.5)
      ctx.font      = `${node.type === 'DesignChange' ? 700 : 400} ${fs}px "Fira Code", monospace`
      ctx.fillStyle = isSelected ? color : '#cbd5e1'
      ctx.textAlign = 'center'
      ctx.fillText(label, node.x, node.y + size + fs + 1)
    }
  }, [selected])

  const riskStyle = RISK_STYLES[risk?.risk_level || 'UNKNOWN']
  const RiskIcon  = riskStyle.icon

  return (
    <div className="flex h-full">

      {/* ── Left panel ──────────────────────────────────────────────── */}
      <div className="w-72 shrink-0 flex flex-col border-r border-aeon-border bg-aeon-surface">
        <div className="flex-1 overflow-y-auto flex flex-col">

          <div className="p-4 border-b border-aeon-border">
            <div className="flex items-center gap-2 mb-1">
              <Zap size={16} className="text-orange-400" />
              <h2 className="text-white font-semibold text-sm">Change Impact</h2>
            </div>
            <p className="text-slate-500 text-xs leading-relaxed">
              Describe a design change — see which components it reaches, the failure
              modes history predicts, and the warranty cost of getting it wrong.
            </p>
          </div>

          <div className="p-4 space-y-3 border-b border-aeon-border">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Component</label>
              <select
                value={component}
                onChange={e => setComponent(e.target.value)}
                className="w-full bg-aeon-dark border border-aeon-border rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-orange-400 font-mono"
              >
                {components.map(c => (
                  <option key={c.id} value={c.id}>{c.name} ({c.subsystem})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Proposed Change</label>
              <textarea
                value={change}
                onChange={e => setChange(e.target.value)}
                rows={3}
                placeholder="Increase impeller speed by 15%..."
                className="w-full bg-aeon-dark border border-aeon-border rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-orange-400 resize-none"
              />
            </div>
            <button
              onClick={analyze}
              disabled={status === 'loading' || !change.trim()}
              className="w-full flex items-center justify-center gap-2 bg-orange-400/10 hover:bg-orange-400/20 border border-orange-400/30 text-orange-400 rounded-lg px-4 py-2 text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {status === 'loading'
                ? <><Loader2 size={13} className="animate-spin" /> Analyzing…</>
                : <><Zap size={13} /> Analyze Impact</>}
            </button>
          </div>

          {/* Examples */}
          <div className="p-3 border-b border-aeon-border">
            <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-2">Try these</p>
            {EXAMPLE_CHANGES.map((ex, i) => (
              <button key={i} onClick={() => { setComponent(ex.component); setChange(ex.change) }}
                className="w-full text-left flex items-start gap-2 px-2 py-1 rounded text-xs hover:bg-white/5 transition-colors">
                <ChevronRight size={9} className="text-slate-600 shrink-0 mt-1" />
                <span className="text-slate-400">{ex.change}</span>
              </button>
            ))}
          </div>

          {/* Progress */}
          {steps.length > 0 && (
            <div className="p-3 border-b border-aeon-border">
              <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-1.5">Progress</p>
              <div className="space-y-1">
                {steps.map((s, i) => (
                  <div key={i} className="flex items-start gap-2 text-xs">
                    <div className="w-1 h-1 rounded-full bg-orange-400 mt-1.5 shrink-0" />
                    <span className="text-slate-400 leading-relaxed">{s}</span>
                  </div>
                ))}
                {status === 'loading' && (
                  <div className="flex items-center gap-1.5 text-xs text-slate-600 mt-1">
                    <Loader2 size={9} className="animate-spin" /> Working…
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Stats */}
          {stats && (
            <div className="p-3 border-b border-aeon-border">
              <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-2">Impact Stats</p>
              <div className="grid grid-cols-2 gap-1.5">
                <div className="bg-aeon-dark rounded-lg p-2 text-center">
                  <div className="text-base font-bold font-mono text-white">{stats.impacted_components}</div>
                  <div className="text-xs text-slate-600">components</div>
                </div>
                <div className="bg-aeon-dark rounded-lg p-2 text-center">
                  <div className="text-base font-bold font-mono text-white">{stats.failure_records}</div>
                  <div className="text-xs text-slate-600">past failures</div>
                </div>
                <div className="bg-aeon-dark rounded-lg p-2 text-center col-span-2">
                  <div className="text-base font-bold font-mono text-red-400">
                    ${(stats.warranty_cost_usd || 0).toLocaleString()}
                  </div>
                  <div className="text-xs text-slate-600">historical warranty cost at stake</div>
                </div>
                <div className="bg-aeon-dark rounded-lg p-2 text-center col-span-2">
                  <div className="text-base font-bold font-mono">
                    <span className="text-white">{stats.simulations}</span>
                    {stats.failing_simulations > 0 && (
                      <span className="text-red-400"> ({stats.failing_simulations} failing)</span>
                    )}
                  </div>
                  <div className="text-xs text-slate-600">simulations</div>
                </div>
              </div>
            </div>
          )}

          {status === 'error' && (
            <div className="p-3">
              <div className="flex items-start gap-2 p-2.5 bg-red-500/10 border border-red-500/20 rounded-lg">
                <AlertCircle size={13} className="text-red-400 mt-0.5 shrink-0" />
                <p className="text-xs text-red-300 break-words min-w-0">{error}</p>
              </div>
            </div>
          )}

          {/* Legend */}
          <div className="p-3 border-t border-aeon-border mt-auto">
            <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-1.5">Legend</p>
            <div className="space-y-1">
              {Object.entries(NODE_META).map(([type, { icon: Icon, label }]) => (
                <div key={type} className="flex items-center gap-2 text-xs text-slate-500">
                  <Icon size={11} />
                  <span>{label}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* ── Main area ───────────────────────────────────────────────── */}
      <div className="flex-1 flex flex-col overflow-hidden">

        {/* AI Risk banner */}
        {risk && (
          <div className={`shrink-0 border-b border-aeon-border px-5 py-3 ${riskStyle.bg}`}>
            <div className="flex items-start gap-3">
              <div className={`shrink-0 mt-0.5 w-6 h-6 rounded-lg border flex items-center justify-center ${riskStyle.bg} ${riskStyle.border}`}>
                <RiskIcon size={12} className={riskStyle.text} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`text-xs font-bold uppercase tracking-wide ${riskStyle.text}`}>
                    {risk.risk_level} RISK · {risk.risk_score}/100
                  </span>
                  {risk.mock && <span className="text-xs text-slate-500">(mock — no API key)</span>}
                </div>
                {risk.verdict && (
                  <p className="text-sm text-slate-300 leading-relaxed">{risk.verdict}</p>
                )}
                {risk.recommendation && (
                  <p className="text-xs text-slate-400 mt-1">→ {risk.recommendation}</p>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Failure Memory banner — the recall moment */}
        {memory && memory.length > 0 && (
          <div className="shrink-0 border-b border-aeon-border px-5 py-3 bg-cyan-400/5">
            <div className="flex items-start gap-3">
              <div className="shrink-0 mt-0.5 w-6 h-6 rounded-lg border border-cyan-400/30 bg-cyan-400/10 flex items-center justify-center">
                <Brain size={12} className="text-cyan-300" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-bold uppercase tracking-wide text-cyan-300">Failure Memory</span>
                  <span className="text-xs text-slate-400">
                    · {memory.length} related past failure{memory.length > 1 ? 's' : ''} recalled
                  </span>
                </div>
                <div className="space-y-1.5">
                  {memory.map((m, i) => (
                    <div key={m.id || i} className="text-xs text-slate-300 leading-relaxed">
                      <span className="font-mono text-cyan-300">{m.id}</span>
                      <span className="text-slate-500"> · {Math.round((m.similarity || 0) * 100)}% match</span>
                      {m.metadata?.platform && (
                        <span className="text-slate-500"> · {m.metadata.platform}</span>
                      )}
                      {m.metadata?.root_cause && (
                        <span className="text-slate-400"> — {m.metadata.root_cause}</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Graph canvas */}
        <div className="flex-1 relative bg-aeon-dark overflow-hidden">
          {status === 'idle' && (
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="text-center space-y-2">
                <Zap size={44} className="text-slate-700 mx-auto" />
                <p className="text-slate-500 text-sm">Pick a component and describe the design change</p>
                <p className="text-slate-600 text-xs">Click an example on the left to start</p>
              </div>
            </div>
          )}

          {status === 'loading' && graphData.nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="text-center space-y-2">
                <Loader2 size={30} className="text-orange-400 mx-auto animate-spin" />
                <p className="text-slate-400 text-sm">Mapping change impact…</p>
              </div>
            </div>
          )}

          {graphData.nodes.length > 0 && (
            <ForceGraph2D
              graphData={graphData}
              nodeCanvasObject={paintNode}
              nodeCanvasObjectMode={() => 'replace'}
              onNodeClick={node => setSelected(selected?.id === node.id ? null : node)}
              linkColor={l =>
                l.type === 'MODIFIES' ? '#f9741666'
                : l.type === 'RECALLS' ? '#9cdef255'
                : l.type === 'HAS_FAILURE_MODE' ? '#ef444455'
                : '#33415566'}
              linkWidth={l => (l.type === 'MODIFIES' || l.type === 'RECALLS') ? 1.5 : 1}
              linkDirectionalArrowLength={4}
              linkDirectionalArrowRelPos={1}
              linkLabel={l => l.type}
              backgroundColor="#1e2430"
              cooldownTicks={90}
            />
          )}

          {/* Node detail panel */}
          {selected && (
            <div className="absolute top-3 right-3 w-72 bg-aeon-surface border border-aeon-border rounded-xl shadow-2xl overflow-hidden">
              <div className="px-4 py-3 flex items-center justify-between border-b border-aeon-border"
                style={{ borderLeftColor: selected.color, borderLeftWidth: 3 }}>
                <div className="flex items-center gap-2">
                  {(() => { const M = NODE_META[selected.type]; return M ? <M.icon size={13} style={{ color: selected.color }} /> : null })()}
                  <span className="text-xs font-semibold text-slate-300 uppercase tracking-wide">
                    {NODE_META[selected.type]?.label || selected.type}
                  </span>
                </div>
                <button onClick={() => setSelected(null)} className="text-slate-500 hover:text-white transition-colors">
                  <X size={13} />
                </button>
              </div>

              <div className="p-4 space-y-3">
                <p className="text-white font-semibold text-sm">{selected.label}</p>
                <div className="space-y-1.5 text-xs">
                  {selected.subsystem && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Subsystem</span>
                      <span className="text-slate-300">{selected.subsystem}</span>
                    </div>
                  )}
                  {selected.depth !== undefined && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Propagation depth</span>
                      <span className="text-slate-300 font-mono">{selected.depth}</span>
                    </div>
                  )}
                  {selected.platform && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Platform</span>
                      <span className="text-slate-300">{selected.platform}</span>
                    </div>
                  )}
                  {selected.cost !== undefined && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Warranty cost</span>
                      <span className="text-red-400 font-mono">${selected.cost.toLocaleString()}</span>
                    </div>
                  )}
                  {selected.status && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Sim status</span>
                      <span className={selected.status === 'fail' ? 'text-red-400' : selected.status === 'marginal' ? 'text-amber-400' : 'text-green-400'}>
                        {selected.status}
                      </span>
                    </div>
                  )}
                  {selected.similarity !== undefined && (
                    <div className="flex justify-between">
                      <span className="text-slate-500">Memory match</span>
                      <span className="text-cyan-300 font-mono">{Math.round(selected.similarity * 100)}%</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {status === 'done' && !selected && (
            <div className="absolute bottom-4 left-1/2 -translate-x-1/2 bg-aeon-surface/90 border border-aeon-border rounded-lg px-4 py-2 pointer-events-none">
              <p className="text-xs text-slate-400">Click any node for details · red edges show failure-mode links</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
