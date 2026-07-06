import { useState, useRef, useEffect, useCallback } from 'react'
import { streamChat, resetChat } from '../lib/api.js'
import { MessageSquare, Send, Loader2, Brain, RotateCcw, Bot, User, Sparkles, Network } from 'lucide-react'

const EXAMPLES = [
  'What do we know about coolant pump failures?',
  'Which components have cost us the most warranty money?',
  'Has anything like radiator tank cracking happened on the P290?',
  'What should we validate before increasing fast-charge power on the E120?',
]

export default function Assistant() {
  const [messages, setMessages] = useState([])   // {role, content, sources?}
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const sessionRef = useRef(crypto.randomUUID())
  const esRef = useRef(null)
  const scrollRef = useRef(null)

  const abort = useCallback(() => {
    if (esRef.current) { esRef.current.close(); esRef.current = null }
  }, [])
  useEffect(() => () => abort(), [abort])

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages])

  function send(text) {
    const message = (text ?? input).trim()
    if (!message || busy) return
    abort()
    setInput('')
    setBusy(true)
    setMessages(prev => [...prev, { role: 'user', content: message }, { role: 'assistant', content: '', sources: [] }])

    const es = streamChat(message, sessionRef.current)
    esRef.current = es
    es.onmessage = (e) => {
      if (e.data === '[DONE]') { setBusy(false); es.close(); return }
      const ev = JSON.parse(e.data)
      setMessages(prev => {
        const next = [...prev]
        const last = { ...next[next.length - 1] }
        if (ev.type === 'sources') { last.sources = ev.sources; last.graph = ev.graph }
        else if (ev.type === 'text_delta') last.content += ev.text
        else if (ev.type === 'error') last.content += `\n\n⚠ ${ev.message}`
        next[next.length - 1] = last
        return next
      })
    }
    es.onerror = () => {
      setBusy(false)
      setMessages(prev => {
        const next = [...prev]
        const last = { ...next[next.length - 1] }
        if (!last.content) last.content = '⚠ Connection lost. Is the backend running?'
        next[next.length - 1] = last
        return next
      })
      es.close()
    }
  }

  async function clear() {
    abort()
    setBusy(false)
    setMessages([])
    try { await resetChat(sessionRef.current) } catch { /* backend down */ }
    sessionRef.current = crypto.randomUUID()
  }

  return (
    <div className="max-w-3xl mx-auto h-full flex flex-col">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquare size={20} className="text-aeon-cyan" />
            <h1 className="text-white text-lg font-bold">Assistant</h1>
          </div>
          <p className="text-slate-500 text-sm mt-1">
            Ask anything about failure history, components, or design risk — answers cite
            records from failure memory.
          </p>
        </div>
        {messages.length > 0 && (
          <button onClick={clear}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-aeon-border text-xs text-slate-400 hover:text-white transition-colors shrink-0">
            <RotateCcw size={11} /> New chat
          </button>
        )}
      </div>

      {/* Messages */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto space-y-3 pb-3">
        {messages.length === 0 && (
          <div className="pt-10 text-center space-y-3">
            <Bot size={40} className="text-slate-700 mx-auto" />
            <p className="text-slate-500 text-sm">Ask the failure memory a question</p>
            <div className="max-w-md mx-auto space-y-1.5 text-left">
              {EXAMPLES.map((ex, i) => (
                <button key={i} onClick={() => send(ex)}
                  className="block w-full text-left text-xs text-slate-500 hover:text-aeon-cyan px-3 py-2 rounded-lg border border-aeon-border/60 hover:border-aeon-cyan/40 transition-colors">
                  <Sparkles size={10} className="inline mr-1.5 text-slate-600" />{ex}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`flex gap-2.5 ${m.role === 'user' ? 'justify-end' : ''}`}>
            {m.role === 'assistant' && (
              <div className="w-7 h-7 rounded-lg bg-aeon-cyan/10 border border-aeon-cyan/30 flex items-center justify-center shrink-0 mt-0.5">
                <Bot size={13} className="text-aeon-cyan" />
              </div>
            )}
            <div className={`max-w-[85%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
              m.role === 'user'
                ? 'bg-aeon-primary/20 border border-aeon-primary/30 text-slate-100'
                : 'bg-aeon-surface border border-aeon-border text-slate-200'}`}>
              {m.content || (busy && i === messages.length - 1
                ? <Loader2 size={13} className="animate-spin text-slate-500" /> : '')}
              {m.role === 'assistant' && m.sources?.length > 0 && (
                <div className="mt-2 pt-2 border-t border-aeon-border/50 flex items-center gap-2 flex-wrap">
                  <Brain size={11} className="text-cyan-300" />
                  {m.sources.map(s => (
                    <span key={s.id} className="text-xs font-mono text-cyan-300">
                      {s.id} <span className="text-slate-500">{Math.round(s.similarity * 100)}%</span>
                    </span>
                  ))}
                </div>
              )}
              {m.role === 'assistant' && m.graph?.failure_modes?.length > 0 && (
                <div className="mt-1.5 flex items-center gap-2 flex-wrap">
                  <Network size={11} className="text-purple-400" />
                  {m.graph.failure_modes.slice(0, 3).map(fm => (
                    <span key={fm.mode} className="text-xs font-mono text-purple-300">
                      {fm.mode} <span className="text-slate-500">×{fm.count}</span>
                    </span>
                  ))}
                  {m.graph.related_records?.length > 0 && (
                    <span className="text-xs text-slate-500">
                      +{m.graph.related_records.length} graph-linked record{m.graph.related_records.length > 1 ? 's' : ''}
                    </span>
                  )}
                  {m.graph.downstream?.length > 0 && (
                    <span className="text-xs text-slate-500">· reaches {m.graph.downstream.length} downstream</span>
                  )}
                </div>
              )}
            </div>
            {m.role === 'user' && (
              <div className="w-7 h-7 rounded-lg bg-white/5 border border-aeon-border flex items-center justify-center shrink-0 mt-0.5">
                <User size={13} className="text-slate-400" />
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Input */}
      <div className="pt-2 pb-1">
        <div className="flex items-end gap-2 bg-aeon-surface border border-aeon-border rounded-xl p-2">
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
            rows={1}
            placeholder="Ask about failures, components, warranty history…"
            className="flex-1 bg-transparent text-sm text-white placeholder-slate-600 focus:outline-none resize-none px-2 py-1.5"
          />
          <button onClick={() => send()} disabled={busy || !input.trim()}
            className="flex items-center gap-1.5 bg-aeon-primary/90 hover:bg-aeon-primary text-white rounded-lg px-4 py-2 text-xs font-medium transition-colors disabled:opacity-40">
            {busy ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
          </button>
        </div>
        <p className="text-xs text-slate-700 mt-1.5 px-1">Enter to send · Shift+Enter for newline · multi-turn within a session</p>
      </div>
    </div>
  )
}
