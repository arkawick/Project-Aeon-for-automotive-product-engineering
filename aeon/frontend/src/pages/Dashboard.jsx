import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { getIntegrationsStatus, getMemoryStatus } from '../lib/api.js'
import {
  LayoutDashboard, Bot, Zap, Link2, AlertTriangle, Network,
  Database, CheckCircle2, CircleOff, ClipboardList, PlugZap, ArrowRight,
} from 'lucide-react'

const SECTIONS = [
  {
    label: 'Ingestion',
    features: [
      { to: '/sources', icon: PlugZap, title: 'Data Sources',
        desc: 'Batch seed, warranty CSV import, and the live ingestion API external systems push to — watch memory grow in real time.' },
    ],
  },
  {
    label: 'Engineering',
    features: [
      { to: '/design', icon: Bot, title: 'Design Analysis',
        desc: 'Describe a design change — the agent predicts failure modes with probability distribution, risk score, and a validation roadmap.' },
      { to: '/register', icon: ClipboardList, title: 'Risk Register',
        desc: 'Every analysis ever run, filed automatically — a living DFMEA-style register with risk scores and recommendations.' },
      { to: '/failures', icon: AlertTriangle, title: 'Failure Records',
        desc: 'Browse and semantically search the historical failure / warranty RCA memory.' },
    ],
  },
  {
    label: 'AI Intelligence',
    features: [
      { to: '/impact', icon: Zap, title: 'Change Impact',
        desc: 'Map which components a change reaches, the failure modes history predicts, and the warranty cost at stake.' },
      { to: '/cofailure', icon: Link2, title: 'Co-Failure Coupling',
        desc: 'Components that fail together in warranty data — hidden coupling the BOM doesn\'t show.' },
      { to: '/graph', icon: Network, title: 'Knowledge Graph',
        desc: 'The full component–failure–fix graph the AI reasons over.' },
    ],
  },
]

function StatusPill({ label, live, detail }) {
  return (
    <div className="flex items-center gap-2 bg-aeon-surface border border-aeon-border rounded-lg px-3 py-2">
      {live
        ? <CheckCircle2 size={13} className="text-green-400" />
        : <CircleOff size={13} className="text-slate-500" />}
      <span className="text-xs text-slate-300">{label}</span>
      <span className={`text-xs ml-auto ${live ? 'text-green-400' : 'text-slate-500'}`}>
        {live ? 'live' : 'mock'}{detail ? ` · ${detail}` : ''}
      </span>
    </div>
  )
}

export default function Dashboard() {
  const [integrations, setIntegrations] = useState(null)
  const [memory, setMemory] = useState(null)

  useEffect(() => {
    const refresh = () => {
      getIntegrationsStatus().then(setIntegrations).catch(() => setIntegrations(null))
      getMemoryStatus().then(setMemory).catch(() => setMemory(null))
    }
    refresh()
    const t = setInterval(refresh, 3000)   // live — counts climb while the feed runs
    return () => clearInterval(t)
  }, [])

  const recordCount = memory?.chromadb?.record_count ?? 0

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div>
        <div className="flex items-center gap-2">
          <LayoutDashboard size={20} className="text-aeon-cyan" />
          <h1 className="text-white text-lg font-bold">Aeon — Design Intelligence</h1>
        </div>
        <p className="text-slate-500 text-sm mt-1">
          Predictive engineering intelligence at the design stage. Historical failures,
          warranty RCA, and simulation outputs — for thermal management & powertrain.
        </p>
      </div>

      {/* System status */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <StatusPill label="ChromaDB (vector memory)"
          live={integrations?.chromadb?.status === 'live'}
          detail={integrations?.chromadb?.records !== undefined ? `${integrations.chromadb.records} records` : ''} />
        <StatusPill label="Neo4j (failure graph)"
          live={integrations?.neo4j?.status === 'live'} />
        <StatusPill label="Claude API"
          live={integrations?.claude_api?.status === 'live'}
          detail={integrations?.claude_api?.model || ''} />
      </div>

      {/* Memory summary → actions live on Data Sources */}
      <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex items-center gap-3">
        <Database size={16} className="text-aeon-cyan shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-sm text-white">
            Failure memory · <span className="font-mono font-bold">{recordCount}</span> records
          </p>
          <p className="text-xs text-slate-500">
            {recordCount === 0
              ? 'Empty — seed or ingest data to enable memory recall.'
              : 'Live count — grows as analyses run and claims are ingested.'}
          </p>
        </div>
        <Link to="/sources"
          className="flex items-center gap-1.5 bg-aeon-cyan/10 hover:bg-aeon-cyan/20 border border-aeon-cyan/30 text-aeon-cyan rounded-lg px-4 py-2 text-xs font-medium transition-colors shrink-0">
          Manage data sources <ArrowRight size={12} />
        </Link>
      </div>

      {/* Feature cards, grouped like the sidebar */}
      {SECTIONS.map(section => (
        <div key={section.label}>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-600 mb-2">{section.label}</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {section.features.map(({ to, icon: Icon, title, desc }) => (
              <Link key={to} to={to}
                className="bg-aeon-surface border border-aeon-border rounded-xl p-4 hover:border-aeon-cyan/50 transition-colors group">
                <div className="flex items-center gap-2 mb-1.5">
                  <Icon size={15} className="text-aeon-cyan" />
                  <span className="text-sm font-semibold text-white group-hover:text-aeon-cyan transition-colors">{title}</span>
                </div>
                <p className="text-xs text-slate-500 leading-relaxed">{desc}</p>
              </Link>
            ))}
          </div>
        </div>
      ))}

      {/* Demo script */}
      <div className="bg-aeon-dark border border-aeon-border rounded-xl p-4">
        <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-2">Demo flow</p>
        <ol className="text-xs text-slate-400 space-y-1 list-decimal list-inside">
          <li><Link to="/sources" className="text-aeon-cyan hover:underline">Data Sources</Link> — seed memory, then start the live feed and run the curl to show the ingestion API is real</li>
          <li><Link to="/impact" className="text-aeon-cyan hover:underline">Change Impact</Link> — coolant_pump + "Increase impeller speed by 15%" → memory recall fires on wf_seed_004</li>
          <li><Link to="/design" className="text-aeon-cyan hover:underline">Design Analysis</Link> — same query in deep-review mode → probability distribution + validation roadmap</li>
          <li><Link to="/register" className="text-aeon-cyan hover:underline">Risk Register</Link> — the analysis is already filed: auditable organizational memory</li>
          <li><Link to="/cofailure" className="text-aeon-cyan hover:underline">Co-Failure</Link> — subsystem "powertrain" proves the schema generalizes</li>
        </ol>
      </div>
    </div>
  )
}
