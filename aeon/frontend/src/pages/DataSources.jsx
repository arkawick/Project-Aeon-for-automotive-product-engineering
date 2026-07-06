import { useState, useEffect, useRef, useCallback } from 'react'
import {
  getMemoryStatus, seedMemory, importFailuresCsv,
  startFeed, stopFeed, getFeedStatus, getIngestLog, importFromJira,
} from '../lib/api.js'
import {
  PlugZap, Database, Upload, Sprout, Loader2, Play, Square,
  Radio, Terminal, Copy, Check, FileText, Webhook, Ticket,
} from 'lucide-react'

const CURL_EXAMPLE = `curl -X POST http://localhost:8000/api/ingest/claim \\
  -H "Content-Type: application/json" \\
  -d '{
    "component": "radiator",
    "subsystem": "thermal",
    "failure_mode": "radiator_fin_erosion",
    "description": "Radiator fin erosion from road debris in fleet vehicles",
    "root_cause": "Fin density increased without debris screen, front module redesign",
    "corrective_action": "Debris screen reinstated in front module",
    "severity": "medium",
    "platform": "P290 SUV",
    "claims": 18,
    "warranty_cost_usd": 12400,
    "miles_at_failure": 22000
  }'`

const SOURCE_STYLE = {
  webhook:   { label: 'API webhook', cls: 'bg-green-500/10 text-green-400' },
  csv:       { label: 'CSV import',  cls: 'bg-amber-500/10 text-amber-400' },
  live_feed: { label: 'Live feed',   cls: 'bg-cyan-400/10 text-cyan-300' },
  jira:      { label: 'JIRA',        cls: 'bg-blue-500/10 text-blue-400' },
}

export default function DataSources() {
  const [memory, setMemory] = useState(null)
  const [feedStat, setFeedStat] = useState({ running: false, emitted: 0, pool_size: 8 })
  const [log, setLog] = useState([])
  const [seeding, setSeeding] = useState(false)
  const [seedResult, setSeedResult] = useState(null)
  const [importing, setImporting] = useState(false)
  const [importResult, setImportResult] = useState(null)
  const [jiraBusy, setJiraBusy] = useState(false)
  const [jiraResult, setJiraResult] = useState(null)
  const [copied, setCopied] = useState(false)
  const [apiOnline, setApiOnline] = useState(null)   // null = checking, true/false = known
  const fileRef = useRef(null)

  const refresh = useCallback(() => {
    getMemoryStatus().then(setMemory).catch(() => {})
    // The feed-status poll doubles as the ingestion-API health check:
    // if this endpoint answers, external systems can POST /api/ingest/claim.
    getFeedStatus()
      .then(s => { setFeedStat(s); setApiOnline(true) })
      .catch(() => setApiOnline(false))
    getIngestLog().then(setLog).catch(() => {})
  }, [])

  // Poll while the page is open so webhook/curl and feed events appear live
  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 2000)
    return () => clearInterval(t)
  }, [refresh])

  async function seed() {
    setSeeding(true); setSeedResult(null)
    try { setSeedResult(await seedMemory()); refresh() }
    catch { setSeedResult({ error: true }) }
    finally { setSeeding(false) }
  }

  async function importCsv(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setImporting(true); setImportResult(null)
    try { setImportResult(await importFailuresCsv(file)); refresh() }
    catch (err) { setImportResult({ error: err.response?.data?.detail || 'Import failed' }) }
    finally { setImporting(false) }
  }

  async function jiraImport() {
    setJiraBusy(true); setJiraResult(null)
    try { setJiraResult(await importFromJira(10)); refresh() }
    catch { setJiraResult({ error: true }) }
    finally { setJiraBusy(false) }
  }

  async function toggleFeed() {
    try {
      setFeedStat(feedStat.running ? await stopFeed() : await startFeed())
    } catch { /* backend down */ }
  }

  function copyCurl() {
    navigator.clipboard?.writeText(CURL_EXAMPLE).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }

  const recordCount = memory?.chromadb?.record_count ?? '—'

  return (
    <div className="max-w-4xl mx-auto space-y-4">
      <div>
        <div className="flex items-center gap-2 flex-wrap">
          <PlugZap size={20} className="text-aeon-cyan" />
          <h1 className="text-white text-lg font-bold">Data Sources</h1>
          {/* Ingestion API health — live, derived from the 2s poll actually succeeding */}
          <span className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium ${
            apiOnline === null ? 'border-aeon-border text-slate-500'
            : apiOnline ? 'border-green-500/30 bg-green-500/10 text-green-400'
            : 'border-red-500/30 bg-red-500/10 text-red-400'}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${
              apiOnline === null ? 'bg-slate-500'
              : apiOnline ? 'bg-green-400 animate-pulse'
              : 'bg-red-400'}`} />
            {apiOnline === null ? 'Checking ingestion API…'
              : apiOnline ? 'Ingestion API online — accepting claims'
              : 'Ingestion API offline'}
          </span>
        </div>
        <p className="text-slate-500 text-sm mt-1">
          Four ways data enters failure memory: batch seed, file import, JIRA issue import,
          and the live ingestion API that external systems (warranty / problem-management) push to.
        </p>
      </div>

      {/* Record counter */}
      <div className="flex items-center gap-3 bg-aeon-surface border border-aeon-border rounded-xl px-4 py-3">
        <Database size={16} className="text-aeon-cyan" />
        <span className="text-sm text-slate-300">Records in failure memory</span>
        <span className="ml-auto text-xl font-bold font-mono text-white">{recordCount}</span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {/* Source 1: seed */}
        <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-1.5">
            <Sprout size={14} className="text-green-400" />
            <span className="text-sm font-semibold text-white">Batch seed</span>
          </div>
          <p className="text-xs text-slate-500 leading-relaxed flex-1">
            16 curated historical failure / warranty RCA records. Idempotent upserts.
          </p>
          <button onClick={seed} disabled={seeding}
            className="mt-3 flex items-center justify-center gap-2 bg-aeon-primary/90 hover:bg-aeon-primary text-white rounded-lg px-3 py-2 text-xs font-medium transition-colors disabled:opacity-40">
            {seeding ? <Loader2 size={12} className="animate-spin" /> : <Sprout size={12} />} Seed memory
          </button>
          {seedResult && !seedResult.error && (
            <p className="text-xs text-green-400 mt-1.5">Seeded {seedResult.seeded} (neo4j {seedResult.neo4j_stored})</p>
          )}
          {seedResult?.error && <p className="text-xs text-red-400 mt-1.5">Failed — backend up?</p>}
        </div>

        {/* Source 2: CSV */}
        <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-1.5">
            <FileText size={14} className="text-amber-400" />
            <span className="text-sm font-semibold text-white">CSV import</span>
          </div>
          <p className="text-xs text-slate-500 leading-relaxed flex-1">
            Warranty-claims export upload. Required: component, description, root_cause.
            Try <span className="font-mono text-slate-400">sample_data/warranty_claims.csv</span>.
          </p>
          <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={importCsv} className="hidden" />
          <button onClick={() => fileRef.current?.click()} disabled={importing}
            className="mt-3 flex items-center justify-center gap-2 bg-amber-400/10 hover:bg-amber-400/20 border border-amber-400/30 text-amber-400 rounded-lg px-3 py-2 text-xs font-medium transition-colors disabled:opacity-40">
            {importing ? <Loader2 size={12} className="animate-spin" /> : <Upload size={12} />} Upload CSV
          </button>
          {importResult && !importResult.error && (
            <p className="text-xs text-amber-400 mt-1.5">Imported {importResult.imported} claim(s)</p>
          )}
          {importResult?.error && <p className="text-xs text-red-400 mt-1.5">{importResult.error}</p>}
        </div>

        {/* Source 3: JIRA import */}
        <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex flex-col">
          <div className="flex items-center gap-2 mb-1.5">
            <Ticket size={14} className="text-blue-400" />
            <span className="text-sm font-semibold text-white">JIRA import</span>
          </div>
          <p className="text-xs text-slate-500 leading-relaxed flex-1">
            Pull quality issues from the JIRA project into failure memory.
            Mock issues without credentials.
          </p>
          <button onClick={jiraImport} disabled={jiraBusy}
            className="mt-3 flex items-center justify-center gap-2 bg-blue-500/10 hover:bg-blue-500/20 border border-blue-500/30 text-blue-400 rounded-lg px-3 py-2 text-xs font-medium transition-colors disabled:opacity-40">
            {jiraBusy ? <Loader2 size={12} className="animate-spin" /> : <Ticket size={12} />} Import from JIRA
          </button>
          {jiraResult && !jiraResult.error && (
            <p className="text-xs text-blue-400 mt-1.5">
              Imported {jiraResult.imported} issue(s){jiraResult.mock ? ' (mock)' : ''}
            </p>
          )}
          {jiraResult?.error && <p className="text-xs text-red-400 mt-1.5">Import failed</p>}
        </div>

        {/* Source 4: live feed */}
        <div className={`border rounded-xl p-4 flex flex-col transition-colors ${feedStat.running ? 'bg-cyan-400/5 border-cyan-400/40' : 'bg-aeon-surface border-aeon-border'}`}>
          <div className="flex items-center gap-2 mb-1.5">
            <Radio size={14} className={feedStat.running ? 'text-cyan-300 animate-pulse' : 'text-cyan-300'} />
            <span className="text-sm font-semibold text-white">Live feed</span>
            {feedStat.running && <span className="text-xs text-cyan-300 ml-auto">{feedStat.emitted}/{feedStat.pool_size}</span>}
          </div>
          <p className="text-xs text-slate-500 leading-relaxed flex-1">
            Simulated external system pushing one claim every {feedStat.interval_seconds || 4}s to the
            ingestion API — stand-in for the problem-management system's webhook.
          </p>
          <button onClick={toggleFeed}
            className={`mt-3 flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition-colors border ${
              feedStat.running
                ? 'bg-red-500/10 hover:bg-red-500/20 border-red-500/30 text-red-400'
                : 'bg-cyan-400/10 hover:bg-cyan-400/20 border-cyan-400/30 text-cyan-300'}`}>
            {feedStat.running ? <><Square size={12} /> Stop feed</> : <><Play size={12} /> Start feed</>}
          </button>
        </div>
      </div>

      {/* Webhook doc */}
      <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4">
        <div className="flex items-center gap-2 mb-2">
          <Webhook size={14} className="text-green-400" />
          <span className="text-sm font-semibold text-white">Ingestion API</span>
          <span className="text-xs text-slate-500 font-mono">POST /api/ingest/claim</span>
          <button onClick={copyCurl}
            className="ml-auto flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-aeon-border text-xs text-slate-400 hover:text-white transition-colors">
            {copied ? <><Check size={11} className="text-green-400" /> Copied</> : <><Copy size={11} /> Copy curl</>}
          </button>
        </div>
        <p className="text-xs text-slate-500 mb-2 leading-relaxed">
          The endpoint an external claims / problem-management system calls in production.
          Run this from any terminal — the claim appears in the log below within 2 seconds.
        </p>
        <pre className="bg-aeon-dark border border-aeon-border rounded-lg p-3 text-xs text-slate-300 overflow-x-auto font-mono leading-relaxed">
          <Terminal size={11} className="inline mr-1.5 text-slate-600" />{CURL_EXAMPLE}
        </pre>
      </div>

      {/* Ingest log */}
      <div className="bg-aeon-surface border border-aeon-border rounded-xl overflow-hidden">
        <div className="px-4 py-2 border-b border-aeon-border flex items-center gap-2">
          <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider">Ingest log</span>
          <span className="text-xs text-slate-600">(auto-refreshes)</span>
        </div>
        {log.length === 0 ? (
          <p className="text-xs text-slate-600 text-center py-8">
            No ingest events yet — start the feed, upload a CSV, or curl the API.
          </p>
        ) : (
          <div className="max-h-72 overflow-y-auto divide-y divide-aeon-border/40">
            {log.map((e, i) => {
              const s = SOURCE_STYLE[e.source] || SOURCE_STYLE.webhook
              return (
                <div key={`${e.record_id}-${e.ts}-${i}`} className="px-4 py-2 flex items-center gap-2 text-xs">
                  <span className={`shrink-0 px-1.5 py-0.5 rounded font-medium ${s.cls}`}>{s.label}</span>
                  <span className="font-mono text-cyan-300 shrink-0">{e.record_id}</span>
                  <span className="font-mono text-slate-500 shrink-0">{e.component}</span>
                  <span className="text-slate-400 truncate">{e.description}</span>
                  <span className="ml-auto shrink-0 text-slate-600 font-mono">{(e.ts || '').slice(11, 19)}</span>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
