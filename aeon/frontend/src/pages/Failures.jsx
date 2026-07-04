import { useState, useEffect } from 'react'
import { getFailures, searchFailures } from '../lib/api.js'
import { AlertTriangle, Search, Loader2, Brain } from 'lucide-react'

const SEVERITY_STYLE = {
  critical: 'bg-red-500/10 text-red-400 border-red-500/30',
  high:     'bg-orange-500/10 text-orange-400 border-orange-500/30',
  medium:   'bg-amber-500/10 text-amber-400 border-amber-500/30',
  low:      'bg-slate-500/10 text-slate-400 border-slate-500/30',
}

export default function Failures() {
  const [subsystem, setSubsystem] = useState('')
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  const [searchResults, setSearchResults] = useState(null)
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    setLoading(true)
    getFailures(subsystem)
      .then(setRecords)
      .catch(() => setRecords([]))
      .finally(() => setLoading(false))
  }, [subsystem])

  async function runSearch() {
    if (!q.trim()) { setSearchResults(null); return }
    setSearching(true)
    try {
      setSearchResults(await searchFailures(q.trim()))
    } catch {
      setSearchResults([])
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="max-w-5xl mx-auto space-y-4">
      <div>
        <div className="flex items-center gap-2">
          <AlertTriangle size={20} className="text-aeon-warn" />
          <h1 className="text-white text-lg font-bold">Failure Records</h1>
        </div>
        <p className="text-slate-500 text-sm mt-1">
          Historical failures and warranty RCA — the memory the AI reasons from.
        </p>
      </div>

      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={subsystem}
          onChange={e => setSubsystem(e.target.value)}
          className="bg-aeon-surface border border-aeon-border rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-aeon-cyan font-mono"
        >
          <option value="">all subsystems</option>
          <option value="thermal">thermal</option>
          <option value="powertrain">powertrain</option>
        </select>
        <div className="flex-1 min-w-64 flex items-center gap-2">
          <input
            value={q}
            onChange={e => setQ(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && runSearch()}
            placeholder="Semantic search: 'coolant loss with white smoke'..."
            className="flex-1 bg-aeon-surface border border-aeon-border rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-aeon-cyan"
          />
          <button onClick={runSearch}
            className="flex items-center gap-1.5 bg-aeon-cyan/10 hover:bg-aeon-cyan/20 border border-aeon-cyan/30 text-aeon-cyan rounded-lg px-3 py-2 text-xs transition-colors">
            {searching ? <Loader2 size={12} className="animate-spin" /> : <Search size={12} />} Search
          </button>
        </div>
      </div>

      {/* Semantic search results */}
      {searchResults && (
        <div className="rounded-xl border border-cyan-400/30 bg-cyan-400/5 p-4 space-y-2">
          <div className="flex items-center gap-2">
            <Brain size={13} className="text-cyan-300" />
            <span className="text-xs font-bold uppercase tracking-wide text-cyan-300">Memory search</span>
            <button onClick={() => setSearchResults(null)} className="ml-auto text-xs text-slate-500 hover:text-white">clear</button>
          </div>
          {searchResults.length === 0 && <p className="text-xs text-slate-400">No matches (is memory seeded?).</p>}
          {searchResults.map((m, i) => (
            <div key={i} className="text-xs text-slate-300">
              <span className="font-mono text-cyan-300">{m.id}</span>
              <span className="text-slate-500"> · {Math.round((m.similarity || 0) * 100)}% match</span>
              {m.metadata?.root_cause && <span className="text-slate-400"> — {m.metadata.root_cause}</span>}
            </div>
          ))}
        </div>
      )}

      {/* Records */}
      {loading ? (
        <div className="flex items-center gap-2 text-slate-500 text-sm py-8 justify-center">
          <Loader2 size={16} className="animate-spin" /> Loading records…
        </div>
      ) : (
        <div className="space-y-2">
          {records.map((r) => (
            <div key={r.id} className="bg-aeon-surface border border-aeon-border rounded-xl p-4">
              <div className="flex flex-wrap items-center gap-2 mb-1.5">
                <span className="font-mono text-xs text-cyan-300">{r.id}</span>
                <span className={`text-xs px-2 py-0.5 rounded border ${SEVERITY_STYLE[r.severity] || SEVERITY_STYLE.low}`}>
                  {r.severity}
                </span>
                <span className="text-xs text-slate-500 font-mono">{r.component}</span>
                <span className="text-xs text-slate-600">{r.subsystem}</span>
                {r.platform && <span className="text-xs text-slate-600">· {r.platform}</span>}
                {r.claims !== undefined && (
                  <span className="ml-auto text-xs text-slate-500">
                    {r.claims} claims · <span className="text-red-400">${(r.warranty_cost_usd || 0).toLocaleString()}</span>
                  </span>
                )}
              </div>
              <p className="text-sm text-white mb-1">{r.description || r.title}</p>
              {r.root_cause && (
                <p className="text-xs text-slate-400 leading-relaxed">
                  <span className="text-slate-500">Root cause:</span> {r.root_cause}
                </p>
              )}
              {r.corrective_action && (
                <p className="text-xs text-green-400/80 leading-relaxed mt-0.5">
                  <span className="text-slate-500">Fix:</span> {r.corrective_action}
                </p>
              )}
            </div>
          ))}
          {records.length === 0 && (
            <p className="text-slate-500 text-sm text-center py-8">No records. Seed memory from the Dashboard.</p>
          )}
        </div>
      )}
    </div>
  )
}
