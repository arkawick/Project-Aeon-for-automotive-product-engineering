import { useState, useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { getIntegrationsStatus, getMemoryStatus, seedMemory, importFailuresCsv } from '../lib/api.js'
import {
  LayoutDashboard, Bot, Zap, Link2, AlertTriangle, Network,
  Database, Loader2, CheckCircle2, CircleOff, Sprout, Upload,
} from 'lucide-react'

const FEATURES = [
  { to: '/design',    icon: Bot,           title: 'Design Analysis',
    desc: 'Describe a design change — the agent predicts failure modes with a risk score and cites matching warranty history.' },
  { to: '/impact',    icon: Zap,           title: 'Change Impact',
    desc: 'Map which components a change reaches, the failure modes history predicts, and the warranty cost at stake.' },
  { to: '/cofailure', icon: Link2,         title: 'Co-Failure Coupling',
    desc: 'Components that fail together in warranty data — hidden coupling the BOM doesn\'t show.' },
  { to: '/failures',  icon: AlertTriangle, title: 'Failure Records',
    desc: 'Browse and semantically search the historical failure / warranty RCA memory.' },
  { to: '/graph',     icon: Network,       title: 'Knowledge Graph',
    desc: 'The full component–failure–fix graph the AI reasons over.' },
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
  const [seeding, setSeeding] = useState(false)
  const [seedResult, setSeedResult] = useState(null)
  const [importing, setImporting] = useState(false)
  const [importResult, setImportResult] = useState(null)
  const fileRef = useRef(null)

  function refresh() {
    getIntegrationsStatus().then(setIntegrations).catch(() => setIntegrations(null))
    getMemoryStatus().then(setMemory).catch(() => setMemory(null))
  }
  useEffect(() => { refresh() }, [])

  async function seed() {
    setSeeding(true)
    setSeedResult(null)
    try {
      setSeedResult(await seedMemory())
      refresh()
    } catch {
      setSeedResult({ error: true })
    } finally {
      setSeeding(false)
    }
  }

  async function importCsv(e) {
    const file = e.target.files?.[0]
    e.target.value = ''  // allow re-selecting the same file
    if (!file) return
    setImporting(true)
    setImportResult(null)
    try {
      setImportResult(await importFailuresCsv(file))
      refresh()
    } catch (err) {
      setImportResult({ error: err.response?.data?.detail || 'Import failed — is the backend up?' })
    } finally {
      setImporting(false)
    }
  }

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
        <StatusPill label="ChromaDB (failure memory)"
          live={integrations?.chromadb?.status === 'live'}
          detail={integrations?.chromadb?.records !== undefined ? `${integrations.chromadb.records} records` : ''} />
        <StatusPill label="Neo4j (failure graph)"
          live={integrations?.neo4j?.status === 'live'} />
        <StatusPill label="Claude API"
          live={integrations?.claude_api?.status === 'live'}
          detail={integrations?.claude_api?.model || ''} />
      </div>

      {/* Seed memory */}
      <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex flex-wrap items-center gap-3">
        <Database size={16} className="text-aeon-cyan shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-sm text-white">Failure memory</p>
          <p className="text-xs text-slate-500">
            {memory?.chromadb?.record_count
              ? `${memory.chromadb.record_count} records in ChromaDB`
              : 'Empty — seed the historical failure / warranty RCA records to enable memory recall.'}
          </p>
        </div>
        <button onClick={seed} disabled={seeding}
          className="flex items-center gap-2 bg-aeon-primary/90 hover:bg-aeon-primary text-white rounded-lg px-4 py-2 text-xs font-medium transition-colors disabled:opacity-40">
          {seeding ? <Loader2 size={13} className="animate-spin" /> : <Sprout size={13} />}
          Seed memory
        </button>
        <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={importCsv} className="hidden" />
        <button onClick={() => fileRef.current?.click()} disabled={importing}
          className="flex items-center gap-2 bg-aeon-cyan/10 hover:bg-aeon-cyan/20 border border-aeon-cyan/30 text-aeon-cyan rounded-lg px-4 py-2 text-xs font-medium transition-colors disabled:opacity-40">
          {importing ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
          Import warranty CSV
        </button>
        {seedResult && !seedResult.error && (
          <span className="text-xs text-green-400 w-full sm:w-auto">
            Seeded {seedResult.seeded} records (chroma {seedResult.chromadb_stored}, neo4j {seedResult.neo4j_stored})
          </span>
        )}
        {seedResult?.error && <span className="text-xs text-red-400">Seed failed — is the backend up?</span>}
        {importResult && !importResult.error && (
          <span className="text-xs text-cyan-300 w-full sm:w-auto">
            Imported {importResult.imported} claims (chroma {importResult.chromadb_stored}, neo4j {importResult.neo4j_stored})
            {importResult.errors?.length > 0 && ` · ${importResult.errors.length} row(s) skipped`}
          </span>
        )}
        {importResult?.error && <span className="text-xs text-red-400 w-full sm:w-auto">{importResult.error}</span>}
      </div>

      {/* Feature cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {FEATURES.map(({ to, icon: Icon, title, desc }) => (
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

      {/* Demo script */}
      <div className="bg-aeon-dark border border-aeon-border rounded-xl p-4">
        <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-2">Demo flow</p>
        <ol className="text-xs text-slate-400 space-y-1 list-decimal list-inside">
          <li>Seed memory (button above)</li>
          <li>Change Impact → coolant_pump → "Increase impeller speed by 15%" — watch the memory recall fire on wf_seed_004</li>
          <li>Design Analysis → same query in deep-review mode for the full risk report</li>
          <li>Co-Failure → subsystem "powertrain" to show the schema generalizes beyond thermal</li>
        </ol>
      </div>
    </div>
  )
}
