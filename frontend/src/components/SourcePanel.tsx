import { ExternalLink, FileText, X } from 'lucide-react'
import { api, type Citation } from '../lib/api'

export function SourcePanel({ cite, onClose }: { cite: Citation; onClose: () => void }) {
  const isPdf = cite.file_type === 'pdf'
  return (
    <aside className="flex h-full w-full flex-col border-l border-slate-200 bg-white" aria-label="Source viewer">
      <header className="flex items-start gap-2 border-b border-slate-200 px-4 py-3">
        <FileText className="mt-0.5 size-4 shrink-0 text-indigo-600" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-slate-900">{cite.file_name}</p>
          <p className="text-xs text-slate-500">
            {cite.locator}
            {cite.heading && cite.locator !== `§ ${cite.heading}` ? ` · ${cite.heading}` : ''}
          </p>
        </div>
        <a
          href={api.fileUrl(cite.document_id, cite.page)}
          target="_blank"
          rel="noreferrer"
          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          title="Open the original file"
        >
          <ExternalLink className="size-4" />
        </a>
        <button type="button" onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close source">
          <X className="size-4" />
        </button>
      </header>
      <div className="border-b border-slate-200 bg-amber-50/60 px-4 py-3">
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-amber-700">Cited passage</p>
        <p className="max-h-48 overflow-y-auto text-sm leading-relaxed text-slate-800">
          <mark className="bg-amber-100 text-slate-900">{cite.text}</mark>
        </p>
      </div>
      {isPdf ? (
        <iframe
          key={`${cite.document_id}-${cite.page}`}
          title={`${cite.file_name} ${cite.locator}`}
          src={api.fileUrl(cite.document_id, cite.page)}
          className="min-h-0 flex-1"
        />
      ) : (
        <p className="p-4 text-sm text-slate-500">
          The passage above is the exact text the answer was grounded in. Open the original file with the link icon.
        </p>
      )}
    </aside>
  )
}
