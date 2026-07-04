import { useState, useRef, useEffect, useCallback } from 'react'
import { streamDesignAnalysis, streamDesignResearch } from '../lib/api.js'
import {
  Bot, Loader2, Send, Brain, ShieldAlert, AlertTriangle, CheckCircle,
  Wrench, ListChecks, Sparkles,
} from 'lucide-react'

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
  const esRef  = useRef(null)
  const logRef = useRef(null)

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

          {/* Similar failures */}
          {result.similar_failures?.length > 0 && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <ListChecks size={12} />
              <span>Related records:</span>
              {result.similar_failures.map(id => (
                <span key={id} className="font-mono text-cyan-300">{id}</span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
