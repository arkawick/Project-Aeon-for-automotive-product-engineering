import { Fragment, useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { getRiskRegister, createJiraTicket } from '../lib/api.js'
import { ClipboardList, Loader2, RefreshCw, ArrowDownWideNarrow, Clock, Ticket } from 'lucide-react'

const LEVEL_STYLE = {
  HIGH:     'bg-red-500/10 text-red-400 border-red-500/30',
  CRITICAL: 'bg-red-500/10 text-red-400 border-red-500/30',
  MEDIUM:   'bg-amber-500/10 text-amber-400 border-amber-500/30',
  LOW:      'bg-green-500/10 text-green-400 border-green-500/30',
}

function scoreColor(score) {
  return score >= 70 ? 'text-red-400' : score >= 40 ? 'text-amber-400' : 'text-green-400'
}

export default function RiskRegister() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [sort, setSort] = useState('date') // 'date' | 'risk'
  const [expanded, setExpanded] = useState(null)
  const [jira, setJira] = useState({})   // record_id -> 'busy' | {key, url, mock}

  async function fileTicket(r) {
    if (jira[r.id]) return
    setJira(prev => ({ ...prev, [r.id]: 'busy' }))
    try {
      const res = await createJiraTicket({
        summary: `[${r.risk_level} ${r.risk_score}/100] ${r.query || r.id}`.slice(0, 250),
        description:
          `${r.summary || ''}\n\nRecommendations:\n${r.recommendations || 'n/a'}\n\n` +
          `Component: ${r.component} (${r.subsystem}) · Failure mode: ${r.failure_mode}\n` +
          `Filed from the Aeon Risk Register (${r.id}).`,
        risk_level: r.risk_level || 'MEDIUM',
        record_id: r.id,
      })
      setJira(prev => ({ ...prev, [r.id]: res }))
    } catch {
      setJira(prev => { const n = { ...prev }; delete n[r.id]; return n })
    }
  }

  function load() {
    setLoading(true)
    getRiskRegister()
      .then(setRows)
      .catch(() => setRows([]))
      .finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [])

  const sorted = [...rows].sort((a, b) =>
    sort === 'risk' ? b.risk_score - a.risk_score : (a.created_at < b.created_at ? 1 : -1)
  )

  return (
    <div className="max-w-5xl mx-auto space-y-4">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-2">
            <ClipboardList size={20} className="text-aeon-cyan" />
            <h1 className="text-white text-lg font-bold">Design Risk Register</h1>
          </div>
          <p className="text-slate-500 text-sm mt-1">
            Every design analysis Aeon has run — a living, auditable DFMEA-style register.
            It fills itself as engineers use the tool.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-aeon-border overflow-hidden text-xs">
            <button onClick={() => setSort('date')}
              className={`flex items-center gap-1.5 px-3 py-2 transition-colors ${sort === 'date' ? 'bg-aeon-cyan/10 text-aeon-cyan' : 'text-slate-500 hover:text-slate-300'}`}>
              <Clock size={11} /> Newest
            </button>
            <button onClick={() => setSort('risk')}
              className={`flex items-center gap-1.5 px-3 py-2 transition-colors ${sort === 'risk' ? 'bg-aeon-cyan/10 text-aeon-cyan' : 'text-slate-500 hover:text-slate-300'}`}>
              <ArrowDownWideNarrow size={11} /> Highest risk
            </button>
          </div>
          <button onClick={load}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-aeon-border text-xs text-slate-400 hover:text-white transition-colors">
            <RefreshCw size={11} /> Refresh
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-slate-500 text-sm py-10 justify-center">
          <Loader2 size={16} className="animate-spin" /> Loading register…
        </div>
      ) : sorted.length === 0 ? (
        <div className="text-center py-14 space-y-2">
          <ClipboardList size={40} className="text-slate-700 mx-auto" />
          <p className="text-slate-500 text-sm">The register is empty.</p>
          <p className="text-slate-600 text-xs">
            Run a <Link to="/design" className="text-aeon-cyan hover:underline">Design Analysis</Link> —
            every analysis is stored here automatically.
          </p>
        </div>
      ) : (
        <div className="bg-aeon-surface border border-aeon-border rounded-xl overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-aeon-border text-xs text-slate-500 uppercase tracking-wider">
                <th className="px-4 py-2.5 font-semibold">Analysis</th>
                <th className="px-4 py-2.5 font-semibold">Component</th>
                <th className="px-4 py-2.5 font-semibold">Top failure mode</th>
                <th className="px-4 py-2.5 font-semibold text-center">Risk</th>
                <th className="px-4 py-2.5 font-semibold text-right">Score</th>
                <th className="px-4 py-2.5 font-semibold text-right">Date</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <Fragment key={r.id}>
                  <tr
                    onClick={() => setExpanded(expanded === r.id ? null : r.id)}
                    className="border-b border-aeon-border/40 hover:bg-white/[0.02] cursor-pointer">
                    <td className="px-4 py-2.5">
                      <p className="text-white leading-snug">{r.query || r.id}</p>
                      <p className="text-xs text-slate-600 font-mono">{r.id} · {r.subsystem}</p>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-400">{r.component}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-400">{r.failure_mode}</td>
                    <td className="px-4 py-2.5 text-center">
                      <span className={`text-xs px-2 py-0.5 rounded border ${LEVEL_STYLE[r.risk_level] || LEVEL_STYLE.MEDIUM}`}>
                        {r.risk_level}
                      </span>
                    </td>
                    <td className={`px-4 py-2.5 text-right font-mono font-bold ${scoreColor(r.risk_score)}`}>
                      {r.risk_score}
                    </td>
                    <td className="px-4 py-2.5 text-right text-xs text-slate-500 font-mono whitespace-nowrap">
                      {(r.created_at || '').slice(0, 10)}
                    </td>
                  </tr>
                  {expanded === r.id && (
                    <tr className="border-b border-aeon-border/40 bg-aeon-dark/50">
                      <td colSpan={6} className="px-4 py-3 space-y-1.5">
                        {r.summary && (
                          <p className="text-xs text-slate-300 leading-relaxed">
                            <span className="text-slate-500">Assessment: </span>{r.summary}
                          </p>
                        )}
                        {r.recommendations && (
                          <p className="text-xs text-green-400/80 leading-relaxed">
                            <span className="text-slate-500">Recommendations: </span>{r.recommendations}
                          </p>
                        )}
                        <div className="flex items-center gap-3 pt-1">
                          <p className="text-xs text-slate-600">confidence {r.confidence}%</p>
                          {jira[r.id] && jira[r.id] !== 'busy' ? (
                            <a href={jira[r.id].url} target="_blank" rel="noopener noreferrer"
                              onClick={e => e.stopPropagation()}
                              className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-green-500/30 bg-green-500/10 text-green-400 text-xs font-mono">
                              <Ticket size={11} /> {jira[r.id].key}{jira[r.id].mock ? ' (mock)' : ''} ↗
                            </a>
                          ) : (
                            <button onClick={e => { e.stopPropagation(); fileTicket(r) }}
                              disabled={jira[r.id] === 'busy'}
                              className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-aeon-border text-xs text-slate-400 hover:text-white hover:border-aeon-cyan/50 transition-colors disabled:opacity-40">
                              {jira[r.id] === 'busy' ? <Loader2 size={11} className="animate-spin" /> : <Ticket size={11} />}
                              Create JIRA ticket
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
