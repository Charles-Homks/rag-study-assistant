import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { AlertTriangle, ArrowUp, Loader2, MessageSquarePlus, Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ask, api, type ChatMessage, type Citation } from '../lib/api'
import { CitedText, SourceList } from './CitedText'

interface Turn extends Partial<ChatMessage> {
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  sources?: Citation[]
  query?: string
  pending?: boolean
  error?: string
}

const STARTERS = [
  'Summarise the main argument of these notes in plain English.',
  'What are the key definitions I need to know?',
  'Compare the two approaches covered in the material.',
]

export function ChatPanel({ ws, documentIds, onCite }: { ws: string; documentIds: string[] | null; onCite: (c: Citation) => void }) {
  const qc = useQueryClient()
  const chats = useQuery({ queryKey: ['chats', ws], queryFn: () => api.chats(ws) })
  const [chatId, setChatId] = useState<string | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns])

  const openChat = async (id: string) => {
    setChatId(id)
    const msgs = await api.messages(id)
    setTurns(msgs.map((m) => ({ ...m })))
  }

  const send = async (question: string) => {
    if (!question.trim() || busy) return
    setBusy(true)
    setInput('')
    let id = chatId
    if (!id) {
      id = (await api.createChat(ws)).id
      setChatId(id)
    }
    setTurns((t) => [...t, { role: 'user', content: question, citations: [] }, { role: 'assistant', content: '', citations: [], pending: true }])
    const patch = (fn: (t: Turn) => Turn) => setTurns((all) => [...all.slice(0, -1), fn(all[all.length - 1])])
    try {
      await ask(id, question, documentIds, (e) => {
        if (e.type === 'retrieval') patch((t) => ({ ...t, sources: e.sources, query: e.query }))
        else if (e.type === 'token') patch((t) => ({ ...t, content: t.content + e.text }))
        else if (e.type === 'done') patch((t) => ({ ...t, content: e.answer, citations: e.citations, sources: e.sources, pending: false }))
        else if (e.type === 'error') patch((t) => ({ ...t, error: e.message, pending: false }))
      })
    } catch (err) {
      patch((t) => ({ ...t, error: (err as Error).message, pending: false }))
    } finally {
      setBusy(false)
      qc.invalidateQueries({ queryKey: ['chats', ws] })
    }
  }

  return (
    <div className="flex h-full min-h-0">
      <div className="hidden w-52 shrink-0 flex-col border-r border-slate-200 p-2 lg:flex">
        <button
          type="button"
          onClick={() => {
            setChatId(null)
            setTurns([])
          }}
          className="mb-2 flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm text-slate-700 hover:bg-slate-100"
        >
          <MessageSquarePlus className="size-4" /> New chat
        </button>
        <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto">
          {chats.data?.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => openChat(c.id)}
                className={clsx('w-full truncate rounded-md px-2 py-1.5 text-left text-sm', c.id === chatId ? 'bg-slate-100 text-slate-900' : 'text-slate-600 hover:bg-slate-50')}
              >
                {c.title}
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto max-w-3xl space-y-6">
            {turns.length === 0 && (
              <div className="pt-10 text-center">
                <h2 className="text-xl font-semibold text-slate-900">Ask about your materials</h2>
                <p className="mt-1 text-sm text-slate-500">Every answer is grounded in your uploads and cites the exact page, slide or section.</p>
                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {STARTERS.map((s) => (
                    <button key={s} type="button" onClick={() => send(s)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-600 hover:border-indigo-300 hover:text-indigo-700">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {turns.map((t, i) =>
              t.role === 'user' ? (
                <div key={i} className="flex justify-end">
                  <p className="max-w-[80%] rounded-2xl rounded-br-sm bg-indigo-700 px-4 py-2 text-sm text-white">{t.content}</p>
                </div>
              ) : (
                <div key={i} className="rounded-xl border border-slate-200 bg-white p-5 text-[15px] shadow-sm">
                  {t.query && t.query !== turns[i - 1]?.content && (
                    <p className="mb-2 flex items-center gap-1 text-xs text-slate-400">
                      <Search className="size-3" /> Searched for “{t.query}”
                    </p>
                  )}
                  {t.content ? (
                    <CitedText text={t.content} citations={t.pending ? t.sources ?? [] : t.citations} onCite={onCite} />
                  ) : t.pending ? (
                    <p className="flex items-center gap-2 text-sm text-slate-500">
                      <Loader2 className="size-4 animate-spin" /> {t.sources ? 'Writing a grounded answer…' : 'Searching your materials…'}
                    </p>
                  ) : null}
                  {t.error && (
                    <div className="mt-2 rounded-md bg-amber-50 p-3 text-sm text-amber-800">
                      <p className="flex items-center gap-1.5 font-medium">
                        <AlertTriangle className="size-4" /> {t.error}
                      </p>
                      {!!t.sources?.length && <p className="mt-1 text-amber-700">Here are the most relevant passages instead:</p>}
                    </div>
                  )}
                  <SourceList citations={t.error ? t.sources ?? [] : t.citations} onCite={onCite} />
                </div>
              ),
            )}
            <div ref={end} />
          </div>
        </div>
        <form
          className="border-t border-slate-200 bg-white px-6 py-4"
          onSubmit={(e) => {
            e.preventDefault()
            send(input)
          }}
        >
          <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-xl border border-slate-200 bg-white p-2 focus-within:border-indigo-400">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send(input)
                }
              }}
              rows={1}
              placeholder="Ask a question, or a follow-up…"
              className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none"
            />
            <button type="submit" disabled={busy || !input.trim()} className="rounded-lg bg-indigo-700 p-2 text-white hover:bg-indigo-800 disabled:opacity-40" aria-label="Send">
              {busy ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
