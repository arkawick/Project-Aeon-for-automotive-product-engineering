import { useState, useRef, useEffect, useCallback } from 'react'
import { streamDesignAnalysis, streamDesignResearch, createJiraTicket } from '../lib/api.js'
import {
  Bot, Loader2, Send, Brain, ShieldAlert, AlertTriangle, CheckCircle,
  Wrench, ListChecks, Sparkles, Percent, Info, Map, FlaskConical, Users, Ticket,
} from 'lucide-react'

const PRIORITY_STYLE = {
  HIGH:   'bg-red-500/10 text-red-400',
  MEDIUM: 'bg-amber-500/10 text-amber-400',
  LOW:    'bg-slate-500/10 text-slate-400',
}

const RISK_STYLES = {
  HIGH:   { text: 'text-red-400',   bg: 'bg-red-500/10',   border: 'border-red-500/30' },
  MEDIUM: { text: 'text-amber-400', bg: 'bg-amber-500/10', border: 'border-amber-500/30' },
  LOW:    { text: 'text-green-400', bg: 'bg-green-500/10', border: 'border-green-500/30' },
}

const EXAMPLES = [
  'Assess the risk of increasing coolant pump impeller speed by 15% for better flow',
  'We want to reduce the radiator end-tank wall thickness for cost — what does history say?',
  'Proposed: reuse the P310 thermal ECU gains on the new E120 platform',
  'Increase turbocharger boost pressure for the P310 performance variant',
]

export default function DesignAnalysis() {
  const [query, setQuery]       = useState('')
  const [mode, setMode]         = useState('quick')
  const [status, setStatus]     = useState('idle')
  const [events, setEvents]     = useState([])
  const [liveText, setLiveText] = useState('')
  const [result, setResult]     = useState(null)
  const [jira, setJira]         = useState(null)   // null | 'busy' | {key, url, mock}
  const esRef  = useRef(null)
  const logRef = useRef(null)

  async function fileJiraTicket() {
    if (!result || jira === 'busy') return
    setJira('busy')
    try {
      const modes = (result.predicted_failure_modes || []).map(m => m.mode).join(', ')
      const recs = (result.design_recommendations || []).map((r, i) => `${i + 1}. ${r}`).join('\n')
      setJira(await createJiraTicket({
        summary: `[${result.risk_level} ${result.risk_score}/100] ${query.slice(0, 180)}`,
        description:
          `${result.executive_summary || result.summary}\n\n` +
          `Predicted failure modes: ${modes || 'n/a'}\n\n` +
          `Recommendations:\n${recs || 'n/a'}\n\n` +
          `Similar records: ${(result.similar_failures || []).join(', ') || 'none'}\n` +
          `Filed from Aeon Design Analysis.`,
        risk_level: result.risk_level || 'MEDIUM',
      }))
    } catch {
      setJira(null)
    }
  }

  const abort = useCallback(() => {
    if (esRef.current) { esRef.current.close(); esRef.current = null }
  }, [])
  useEffect(() => () => abort(), [abort])

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [events, liveText])

  function run() {
    if (!query.trim() || status === 'loading') return
    abort()
    setStatus('loading')
    setEvents([])
    setLiveText('')
    setResult(null)

    setJira(null)
    const es = mode === 'research'
      ? streamDesignResearch(query.trim())
      : streamDesignAnalysis(query.trim())
    esRef.current = es

    es.onmessage = (e) => {
      if (e.data === '[DONE]') { setStatus('done'); es.close(); return }
      const event = JSON.parse(e.data)
      if (event.type === 'text_delta') {
        setLiveText(prev => prev + (event.text || ''))
      } else if (event.type === 'result') {
        setResult(event.content)
      } else if (event.type === 'error') {
        setEvents(prev => [...prev, { kind: 'error', message: event.message }])
        setStatus('error')
        es.close()
      } else if (event.message) {
        setEvents(prev => [...prev, { kind: event.type, message: event.message, best: event.best_match }])
      }
    }
    es.onerror = () => {
      setEvents(prev => [...prev, { kind: 'error', message: 'Connection lost. Is the backend running?' }])
      setStatus('error')
      es.close()
    }
  }

  const riskStyle = RISK_STYLES[result?.risk_level] || RISK_STYLES.MEDIUM

  return (
    <div className="max-w-4xl mx-auto space-y-4">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2">
          <Bot size={20} className="text-aeon-cyan" />
          <h1 className="text-white text-lg font-bold">Design Analysis</h1>
        </div>
        <p className="text-slate-500 text-sm mt-1">
          Describe a proposed design or change. The agent searches failure memory, warranty RCA,
          and simulations — then predicts failure modes and recommends improvements.
        </p>
      </div>

      {/* Input */}
      <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 space-y-3">
        <textarea
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); run() } }}
          rows={2}
          placeholder="e.g. Increase coolant pump impeller speed by 15% to improve flow..."
          className="w-full bg-aeon-dark border border-aeon-border rounded-lg px-3 py-2.5 text-sm text-white placeholder-slate-600 focus:outline-none focus:border-aeon-cyan resize-none"
        />
        <div className="flex items-center gap-2">
          <button
            onClick={run}
            disabled={status === 'loading' || !query.trim()}
            className="flex items-center gap-2 bg-aeon-primary/90 hover:bg-aeon-primary text-white rounded-lg px-4 py-2 text-sm font-medium transition-colors disabled:opacity-40"
          >
            {status === 'loading'
              ? <><Loader2 size={14} className="animate-spin" /> Analyzing…</>
              : <><Send size={14} /> Analyze</>}
          </button>
          <div className="flex rounded-lg border border-aeon-border overflow-hidden text-xs">
            {['quick', 'research'].map(m => (
              <button key={m} onClick={() => setMode(m)}
                className={`px-3 py-2 transition-colors ${mode === m ? 'bg-aeon-cyan/10 text-aeon-cyan' : 'text-slate-500 hover:text-slate-300'}`}>
                {m === 'quick' ? 'Quick' : 'Deep review'}
              </button>
            ))}
          </div>
          <div className="ml-auto hidden sm:block text-xs text-slate-600">Enter to run · Shift+Enter for newline</div>
        </div>
        {status === 'idle' && (
          <div className="pt-1 space-y-1">
            {EXAMPLES.map((ex, i) => (
              <button key={i} onClick={() => setQuery(ex)}
                className="block w-full text-left text-xs text-slate-500 hover:text-slate-300 transition-colors">
                <Sparkles size={10} className="inline mr-1.5 text-slate-600" />{ex}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Agent trace */}
      {(events.length > 0 || liveText) && (
        <div className="bg-aeon-surface border border-aeon-border rounded-xl overflow-hidden">
          <div className="px-4 py-2 border-b border-aeon-border text-xs text-slate-500 font-semibold uppercase tracking-wider">
            Agent trace
          </div>
          <div ref={logRef} className="max-h-64 overflow-y-auto p-4 space-y-1.5 font-mono text-xs">
            {events.map((ev, i) => (
              <div key={i} className={`flex items-start gap-2 ${ev.kind === 'error' ? 'text-red-400' : 'text-slate-400'}`}>
                <span className={`mt-1.5 w-1 h-1 rounded-full shrink-0 ${
                  ev.kind === 'memory_results' ? 'bg-cyan-300'
                  : ev.kind === 'memory_written' ? 'bg-green-400'
                  : ev.kind === 'error' ? 'bg-red-400' : 'bg-slate-600'}`} />
                <span className="leading-relaxed">{ev.message}</span>
              </div>
            ))}
            {liveText && (
              <div className="text-slate-300 leading-relaxed whitespace-pre-wrap pt-2 border-t border-aeon-border/50">
                {liveText}
                {status === 'loading' && <span className="animate-pulse">▊</span>}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Result */}
      {result && (
        <div className="space-y-3">
          {/* Risk banner */}
          <div className={`rounded-xl border p-4 ${riskStyle.bg} ${riskStyle.border}`}>
            <div className="flex items-center gap-3 mb-2">
              <ShieldAlert size={18} className={riskStyle.text} />
              <span className={`font-bold ${riskStyle.text}`}>
                {result.risk_level} RISK · {result.risk_score}/100
              </span>
              <span className="text-xs text-slate-500 ml-auto">confidence {result.confidence}%</span>
            </div>
            <p className="text-sm text-slate-200 leading-relaxed">
              {result.executive_summary || result.summary}
            </p>

            {/* Probability distribution — probabilistic, not diagnostic */}
            {result.probability_distribution && Object.keys(result.probability_distribution).length > 0 && (
              <div className="mt-3 space-y-1.5">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <Percent size={11} />
                  <span className="font-semibold uppercase tracking-wide">Failure probability distribution</span>
                </div>
                {Object.entries(result.probability_distribution).map(([cause, pct]) => {
                  const num = parseInt(String(pct)) || 0
                  return (
                    <div key={cause} className="flex items-center gap-2 text-xs">
                      <span className="w-56 truncate font-mono text-slate-300">{cause.replace(/_/g, ' ')}</span>
                      <div className="flex-1 h-1.5 rounded bg-black/30 overflow-hidden">
                        <div className={`h-full rounded ${num >= 50 ? 'bg-red-400' : num >= 25 ? 'bg-amber-400' : 'bg-slate-500'}`}
                          style={{ width: `${Math.min(num, 100)}%` }} />
                      </div>
                      <span className="w-10 text-right font-mono text-slate-400">{pct}</span>
                    </div>
                  )
                })}
              </div>
            )}

            {result.alternative_possibilities?.length > 0 && (
              <div className="mt-2.5 text-xs text-slate-400">
                <span className="text-slate-500">Also consider: </span>
                {result.alternative_possibilities.join(' · ')}
              </div>
            )}

            {result.caveat && (
              <div className="mt-2.5 flex items-start gap-2 text-xs text-slate-500 italic">
                <Info size={12} className="mt-0.5 shrink-0" />
                <span>{result.caveat}</span>
              </div>
            )}
          </div>

          {/* Memory match — the recall moment */}
          {result.memory_match && (
            <div className="rounded-xl border border-cyan-400/30 bg-cyan-400/5 p-4">
              <div className="flex items-center gap-2 mb-1.5">
                <Brain size={14} className="text-cyan-300" />
                <span className="text-xs font-bold uppercase tracking-wide text-cyan-300">Failure memory match</span>
                <span className="text-xs text-slate-400">
                  {result.memory_match.id} · {Math.round((result.memory_match.similarity || 0) * 100)}% · {result.memory_match.time_ago}
                </span>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">{result.memory_match.root_cause}</p>
              {result.memory_match.corrective_action && (
                <p className="text-xs text-slate-400 mt-1">Past fix: {result.memory_match.corrective_action}</p>
              )}
            </div>
          )}

          {/* Predicted failure modes */}
          {result.predicted_failure_modes?.length > 0 && (
            <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4">
              <div className="flex items-center gap-2 mb-3">
                <AlertTriangle size={14} className="text-amber-400" />
                <span className="text-xs font-bold uppercase tracking-wide text-slate-300">Predicted failure modes</span>
              </div>
              <div className="space-y-2.5">
                {result.predicted_failure_modes.map((fm, i) => (
                  <div key={i} className="flex items-start gap-3">
                    <span className={`shrink-0 text-xs px-2 py-0.5 rounded font-mono ${
                      fm.likelihood === 'high' ? 'bg-red-500/10 text-red-400'
                      : fm.likelihood === 'medium' ? 'bg-amber-500/10 text-amber-400'
                      : 'bg-slate-500/10 text-slate-400'}`}>
                      {fm.likelihood}
                    </span>
                    <div className="min-w-0">
                      <p className="text-sm text-white font-mono">{fm.mode}</p>
                      <p className="text-xs text-slate-400 leading-relaxed">{fm.rationale}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Recommendations */}
          {result.design_recommendations?.length > 0 && (
            <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4">
              <div className="flex items-center gap-2 mb-3">
                <Wrench size={14} className="text-green-400" />
                <span className="text-xs font-bold uppercase tracking-wide text-slate-300">Design recommendations</span>
              </div>
              <div className="space-y-1.5">
                {result.design_recommendations.map((rec, i) => (
                  <div key={i} className="flex items-start gap-2 text-sm text-slate-300">
                    <CheckCircle size={13} className="text-green-400 mt-0.5 shrink-0" />
                    <span className="leading-relaxed">{rec}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Validation roadmap (deep-review mode) — where to start before design freeze */}
          {result.validation_roadmap && (
            <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 space-y-4">
              <div className="flex items-center gap-2">
                <Map size={14} className="text-aeon-cyan" />
                <span className="text-xs font-bold uppercase tracking-wide text-slate-300">Validation roadmap — where to start</span>
              </div>

              {result.validation_roadmap.tests_to_perform?.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 font-semibold mb-1.5 flex items-center gap-1.5">
                    <ListChecks size={11} /> Tests to perform
                  </p>
                  <div className="space-y-1.5">
                    {result.validation_roadmap.tests_to_perform.map((t, i) => (
                      <div key={i} className="flex items-start gap-2 text-xs">
                        <span className={`shrink-0 px-1.5 py-0.5 rounded font-mono ${PRIORITY_STYLE[t.priority] || PRIORITY_STYLE.LOW}`}>
                          {t.priority}
                        </span>
                        <div className="min-w-0">
                          <span className="text-slate-200">{t.name}</span>
                          {t.frequency && <span className="text-slate-500"> · {t.frequency}</span>}
                          {t.rationale && <p className="text-slate-500 leading-relaxed">{t.rationale}</p>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {result.validation_roadmap.simulations_to_rerun?.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 font-semibold mb-1.5 flex items-center gap-1.5">
                    <FlaskConical size={11} /> Simulations to re-run
                  </p>
                  <div className="space-y-1.5">
                    {result.validation_roadmap.simulations_to_rerun.map((s, i) => (
                      <div key={i} className="flex items-start gap-2 text-xs">
                        <span className={`shrink-0 px-1.5 py-0.5 rounded font-mono ${PRIORITY_STYLE[s.priority] || PRIORITY_STYLE.LOW}`}>
                          {s.priority}
                        </span>
                        <div className="min-w-0">
                          <span className="text-slate-200 font-mono">{s.name}</span>
                          {s.rationale && <p className="text-slate-500 leading-relaxed">{s.rationale}</p>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {result.validation_roadmap.components_to_review?.length > 0 && (
                <div>
                  <p className="text-xs text-slate-500 font-semibold mb-1.5 flex items-center gap-1.5">
                    <Wrench size={11} /> Components to review
                  </p>
                  <div className="space-y-1">
                    {result.validation_roadmap.components_to_review.map((c, i) => (
                      <div key={i} className="flex items-start gap-2 text-xs">
                        <span className={`shrink-0 px-1.5 py-0.5 rounded font-mono ${PRIORITY_STYLE[c.priority] || PRIORITY_STYLE.LOW}`}>
                          {c.priority}
                        </span>
                        <span className="text-slate-200 font-mono">{c.component}</span>
                        {c.reason && <span className="text-slate-500">— {c.reason}</span>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {result.validation_roadmap.experts_to_consult?.length > 0 && (
                <div className="flex items-start gap-2 text-xs text-slate-400 pt-1 border-t border-aeon-border/50">
                  <Users size={11} className="mt-0.5 shrink-0 text-slate-500" />
                  <span><span className="text-slate-500">Consult: </span>{result.validation_roadmap.experts_to_consult.join(' · ')}</span>
                </div>
              )}
            </div>
          )}

          {/* Similar failures + actions */}
          <div className="flex items-center gap-2 text-xs text-slate-500 flex-wrap">
            {result.similar_failures?.length > 0 && (
              <>
                <ListChecks size={12} />
                <span>Related records:</span>
                {result.similar_failures.map(id => (
                  <span key={id} className="font-mono text-cyan-300">{id}</span>
                ))}
              </>
            )}
            <span className="ml-auto" />
            {jira && jira !== 'busy' ? (
              <a href={jira.url} target="_blank" rel="noopener noreferrer"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-green-500/30 bg-green-500/10 text-green-400 font-mono">
                <Ticket size={12} /> {jira.key}{jira.mock ? ' (mock)' : ''} ↗
              </a>
            ) : (
              <button onClick={fileJiraTicket} disabled={jira === 'busy'}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-aeon-border text-slate-400 hover:text-white hover:border-aeon-cyan/50 transition-colors disabled:opacity-40">
                {jira === 'busy' ? <Loader2 size={12} className="animate-spin" /> : <Ticket size={12} />}
                Create JIRA ticket
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
