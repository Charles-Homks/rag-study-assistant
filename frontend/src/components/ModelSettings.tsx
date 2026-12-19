import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Loader2, X } from 'lucide-react'
import { useState } from 'react'
import { api, type Status } from '../lib/api'

const LABELS: Record<string, string> = {
  gemini: 'Google Gemini (free tier available)',
  groq: 'Groq (free tier available)',
  openrouter: 'OpenRouter (free models available)',
  ollama: 'Ollama (runs offline on this computer)',
  openai: 'OpenAI',
  anthropic: 'Anthropic Claude',
  none: 'No model (search only)',
}

export function ModelSettings({ status, onClose }: { status: Status; onClose: () => void }) {
  const qc = useQueryClient()
  const [provider, setProvider] = useState(status.llm.configured ? status.llm.provider : 'gemini')
  const [model, setModel] = useState('')
  const [key, setKey] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const spec = status.providers[provider]

  const save = useMutation({
    mutationFn: async () => {
      // Strip anything pasted around the key, e.g. "set OPENAI_API_KEY=sk-..."
      const cleaned = key.trim().replace(/^(set |export )?[A-Z_]+=/, '').replace(/^["']|["']$/g, '')
      await api.setLLM({ provider, model: model || undefined, api_key: cleaned || undefined, base_url: baseUrl || undefined })
      if (provider === 'none') return { ok: true, reply: '' }
      return api.testLLM()
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['status'] }),
  })

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-slate-900/30 p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-semibold text-slate-900">Language model</h2>
          <button type="button" onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100" aria-label="Close">
            <X className="size-4" />
          </button>
        </div>
        <div className="space-y-3 text-sm">
          <label className="block">
            <span className="text-slate-600">Provider</span>
            <select value={provider} onChange={(e) => setProvider(e.target.value)} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1.5">
              {[...Object.keys(status.providers), 'none'].map((p) => (
                <option key={p} value={p}>
                  {LABELS[p] ?? p}
                </option>
              ))}
            </select>
          </label>
          {provider !== 'none' && (
            <>
              <label className="block">
                <span className="text-slate-600">Model</span>
                <input value={model} onChange={(e) => setModel(e.target.value)} placeholder={spec?.default_model} className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1.5" />
              </label>
              {spec?.needs_key ? (
                <label className="block">
                  <span className="text-slate-600">API key</span>
                  <input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Paste only the key" className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1.5 font-mono" />
                  <span className="mt-1 block text-xs text-slate-400">Held in server memory only. Use .env to keep it across restarts.</span>
                </label>
              ) : (
                <label className="block">
                  <span className="text-slate-600">Server URL</span>
                  <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="http://localhost:11434/v1" className="mt-1 w-full rounded-md border border-slate-200 px-2 py-1.5" />
                </label>
              )}
            </>
          )}
        </div>
        {save.isSuccess && (
          <p className="mt-3 flex items-center gap-1.5 rounded-md bg-emerald-50 p-2 text-sm text-emerald-700">
            <CheckCircle2 className="size-4" /> {provider === 'none' ? 'Saved. Search still works without a model.' : 'Connected. The model replied.'}
          </p>
        )}
        {save.isError && <p className="mt-3 rounded-md bg-rose-50 p-2 text-sm text-rose-700">{(save.error as Error).message}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100">
            Close
          </button>
          <button
            type="button"
            onClick={() => save.mutate()}
            disabled={save.isPending}
            className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-60"
          >
            {save.isPending && <Loader2 className="size-3.5 animate-spin" />}
            {provider === 'none' ? 'Save' : 'Save and test'}
          </button>
        </div>
      </div>
    </div>
  )
}
