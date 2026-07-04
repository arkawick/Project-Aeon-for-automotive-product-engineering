import { useState, useRef, useEffect, useCallback } from 'react'
import { streamCoFailure } from '../lib/api.js'
import { Link2, Loader2, Sparkles, AlertCircle } from 'lucide-react'

export default function CoFailure() {
  const [subsystem, setSubsystem] = useState('')
  const [status, setStatus] = useState('idle')
  const [steps, setSteps]   = useState([])
  const [pairs, setPairs]   = useState([])
  const [insight, setInsight] = useState('')
  const [stats, setStats]   = useState(null)
  const [error, setError]   = useState('')
  const esRef = useRef(null)

  const abort = useCallback(() => {
    if (esRef.current) { esRef.current.close(); esRef.current = null }
  }, [])
  useEffect(() => () => abort(), [abort])

  function run(sub = subsystem) {
    abort()
    setStatus('loading')
    setSteps([])
    setPairs([])
    setInsight('')
    setStats(null)
    setError('')

    const es = streamCoFailure(sub)
    esRef.current = es
    es.onmessage = (e) => {
      if (e.data === '[DONE]') { es.close(); return }
      const event = JSON.parse(e.data)
      if (event.type === 'step') {
        setSteps(prev => [...prev, event.message])
      } else if (event.type === 'result') {
        setPairs(event.pairs)
        setInsight(event.insight)
        setStats(event.stats)
        setStatus('done')
        es.close()
      } else if (event.type === 'error') {
        setError(event.message)
        setStatus('error')
        es.close()
      }
    }
    es.onerror = () => {
      setError('Connection lost. Is the backend running?')
      setStatus('error')
      es.close()
    }
  }

  return (
    <div className="max-w-4xl mx-auto space-y-4">
      <div>
        <div className="flex items-center gap-2">
          <Link2 size={20} className="text-aeon-cyan" />
          <h1 className="text-white text-lg font-bold">Co-Failure Coupling</h1>
        </div>
        <p className="text-slate-500 text-sm mt-1">
          Components that fail together in warranty data — same platform, same mileage band.
          Coupling the BOM doesn't show.
        </p>
      </div>

      <div className="bg-aeon-surface border border-aeon-border rounded-xl p-4 flex items-center gap-3">
        <label className="text-xs text-slate-400">Subsystem</label>
        <select
          value={subsystem}
          onChange={e => setSubsystem(e.target.value)}
          className="bg-aeon-dark border border-aeon-border rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-aeon-cyan font-mono"
        >
          <option value="">all</option>
          <option value="thermal">thermal</option>
          <option value="powertrain">powertrain</option>
        </select>
        <button
          onClick={() => run()}
          disabled={status === 'loading'}
          className="flex items-center gap-2 bg-aeon-primary/90 hover:bg-aeon-primary text-white rounded-lg px-4 py-2 text-xs font-medium transition-colors disabled:opacity-40"
        >
          {status === 'loading'
            ? <><Loader2 size={13} className="animate-spin" /> Mining…</>
            : <><Link2 size={13} /> Mine Couplings</>}
        </button>
        {stats && (
          <span className="ml-auto text-xs text-slate-500">
            {stats.records_analyzed} records → {stats.coupled_pairs} coupled pairs
          </span>
        )}
      </div>

      {steps.length > 0 && status === 'loading' && (
        <div className="text-xs text-slate-500 font-mono space-y-1">
          {steps.map((s, i) => <div key={i}>· {s}</div>)}
        </div>
      )}

      {error && (
        <div className="flex items-start gap-2 p-3 bg-red-500/10 border border-red-500/20 rounded-lg">
          <AlertCircle size={14} className="text-red-400 mt-0.5 shrink-0" />
          <p className="text-xs text-red-300">{error}</p>
        </div>
      )}

      {insight && (
        <div className="rounded-xl border border-cyan-400/30 bg-cyan-400/5 p-4">
          <div className="flex items-center gap-2 mb-1.5">
            <Sparkles size={13} className="text-cyan-300" />
            <span className="text-xs font-bold uppercase tracking-wide text-cyan-300">AI coupling insight</span>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">{insight}</p>
        </div>
      )}

      {pairs.length > 0 && (
        <div className="bg-aeon-surface border border-aeon-border rounded-xl overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-aeon-border text-xs text-slate-500 uppercase tracking-wider">
                <th className="px-4 py-2.5 font-semibold">Component pair</th>
                <th className="px-4 py-2.5 font-semibold text-right">Co-occurrences</th>
                <th className="px-4 py-2.5 font-semibold w-1/3">Coupling</th>
              </tr>
            </thead>
            <tbody>
              {pairs.map((p, i) => (
                <tr key={i} className="border-b border-aeon-border/40 hover:bg-white/[0.02]">
                  <td className="px-4 py-2.5">
                    <span className="text-white">{p.name_a}</span>
                    <span className="text-slate-600 mx-1.5">↔</span>
                    <span className="text-white">{p.name_b}</span>
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-slate-400">{p.co_occurrences}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-1.5 rounded bg-aeon-dark overflow-hidden">
                        <div
                          className={`h-full rounded ${p.coupling >= 0.8 ? 'bg-red-400' : p.coupling >= 0.5 ? 'bg-amber-400' : 'bg-aeon-cyan'}`}
                          style={{ width: `${Math.round(p.coupling * 100)}%` }}
                        />
                      </div>
                      <span className="font-mono text-xs text-slate-400 w-10 text-right">
                        {Math.round(p.coupling * 100)}%
                      </span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
