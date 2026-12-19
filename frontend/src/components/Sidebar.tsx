import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { BookOpen, FolderPlus, Loader2, Trash2, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, type DocumentInfo, type Workspace } from '../lib/api'

const TYPE_STYLE: Record<string, string> = {
  pdf: 'bg-rose-50 text-rose-700',
  docx: 'bg-sky-50 text-sky-700',
  pptx: 'bg-orange-50 text-orange-700',
  csv: 'bg-emerald-50 text-emerald-700',
  xlsx: 'bg-emerald-50 text-emerald-700',
  md: 'bg-slate-100 text-slate-600',
  txt: 'bg-slate-100 text-slate-600',
}

interface Props {
  workspaces: Workspace[]
  active: string | null
  onSelect: (id: string) => void
  documents: DocumentInfo[]
  selectedDocs: Set<string>
  onToggleDoc: (id: string) => void
  supportedTypes: string[]
}

export function Sidebar({ workspaces, active, onSelect, documents, selectedDocs, onToggleDoc, supportedTypes }: Props) {
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const [ocr, setOcr] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const input = useRef<HTMLInputElement>(null)

  const create = useMutation({
    mutationFn: (n: string) => api.createWorkspace(n),
    onSuccess: (ws) => {
      setName('')
      qc.invalidateQueries({ queryKey: ['workspaces'] })
      onSelect(ws.id)
    },
  })

  const upload = useMutation({
    mutationFn: (files: File[]) => api.upload(active!, files, ocr),
    onSuccess: (r) => {
      setErrors(r.errors.map((e) => `${e.file_name}: ${e.error}`))
      qc.invalidateQueries({ queryKey: ['documents', active] })
      qc.invalidateQueries({ queryKey: ['workspaces'] })
    },
    onError: (e: Error) => setErrors([e.message]),
  })

  const remove = useMutation({
    mutationFn: (id: string) => api.deleteDocument(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents', active] })
      qc.invalidateQueries({ queryKey: ['workspaces'] })
    },
  })

  const sendFiles = (list: FileList | null) => {
    if (list?.length && active) upload.mutate(Array.from(list))
  }

  const ws = workspaces.find((w) => w.id === active)

  return (
    <nav className="flex h-full w-72 shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center gap-2 px-4 py-4">
        <div className="flex size-8 items-center justify-center rounded-lg bg-indigo-700 text-white">
          <BookOpen className="size-4" />
        </div>
        <div>
          <p className="text-sm font-semibold leading-tight text-slate-900">RAG Study Assistant</p>
          <p className="text-[11px] text-slate-500">An SLAI project</p>
        </div>
      </div>

      <section className="px-3">
        <p className="px-1 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Workspaces</p>
        <ul className="space-y-0.5">
          {workspaces.map((w) => (
            <li key={w.id}>
              <button
                type="button"
                onClick={() => onSelect(w.id)}
                className={clsx(
                  'flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-sm',
                  w.id === active ? 'bg-indigo-50 font-medium text-indigo-800' : 'text-slate-700 hover:bg-slate-100',
                )}
              >
                <span className="truncate">{w.name}</span>
                <span className="text-xs text-slate-400">{w.n_documents}</span>
              </button>
            </li>
          ))}
        </ul>
        <form
          className="mt-2 flex gap-1"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim()) create.mutate(name.trim())
          }}
        >
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="New workspace, e.g. CPT 515"
            className="min-w-0 flex-1 rounded-md border border-slate-200 px-2 py-1.5 text-sm outline-none focus:border-indigo-400"
          />
          <button type="submit" className="rounded-md bg-slate-900 px-2 text-white hover:bg-slate-700" aria-label="Create workspace">
            <FolderPlus className="size-4" />
          </button>
        </form>
      </section>

      {ws && (
        <section className="mt-5 flex min-h-0 flex-1 flex-col px-3">
          <p className="px-1 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Materials · {ws.n_chunks} chunks
          </p>
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              sendFiles(e.dataTransfer.files)
            }}
            onClick={() => input.current?.click()}
            className={clsx(
              'cursor-pointer rounded-lg border-2 border-dashed px-3 py-4 text-center text-xs transition',
              dragging ? 'border-indigo-400 bg-indigo-50' : 'border-slate-200 hover:border-indigo-300',
            )}
          >
            {upload.isPending ? (
              <span className="inline-flex items-center gap-1 text-indigo-700">
                <Loader2 className="size-3.5 animate-spin" /> Reading and indexing…
              </span>
            ) : (
              <span className="text-slate-500">
                <Upload className="mx-auto mb-1 size-4" />
                Drop files or click to upload
                <br />
                <span className="text-slate-400">PDF, DOCX, PPTX, CSV, XLSX, TXT, MD</span>
              </span>
            )}
            <input
              ref={input}
              type="file"
              multiple
              hidden
              accept={supportedTypes.join(',')}
              onChange={(e) => {
                sendFiles(e.target.files)
                e.target.value = ''
              }}
            />
          </div>
          <label className="mt-1.5 flex items-center gap-1.5 px-1 text-xs text-slate-500">
            <input type="checkbox" checked={ocr} onChange={(e) => setOcr(e.target.checked)} />
            OCR scanned pages (needs Tesseract)
          </label>
          {errors.length > 0 && (
            <ul className="mt-2 space-y-1 rounded-md bg-rose-50 p-2 text-xs text-rose-700">
              {errors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          )}
          <p className="mt-3 px-1 text-[11px] text-slate-400">
            {selectedDocs.size ? `Using ${selectedDocs.size} selected file(s)` : 'Using all files · tick to narrow'}
          </p>
          <ul className="mt-1 min-h-0 flex-1 space-y-0.5 overflow-y-auto pb-3">
            {documents.map((d) => (
              <li key={d.id} className="group flex items-center gap-2 rounded-md px-1 py-1 hover:bg-slate-50">
                <input
                  type="checkbox"
                  checked={selectedDocs.has(d.id)}
                  onChange={() => onToggleDoc(d.id)}
                  aria-label={`Limit to ${d.file_name}`}
                />
                <span className={clsx('rounded px-1 text-[10px] font-semibold uppercase', TYPE_STYLE[d.file_type])}>
                  {d.file_type}
                </span>
                <span className="min-w-0 flex-1 truncate text-sm text-slate-700" title={d.file_name}>
                  {d.file_name}
                </span>
                <button
                  type="button"
                  onClick={() => remove.mutate(d.id)}
                  className="invisible rounded p-0.5 text-slate-400 hover:text-rose-600 group-hover:visible"
                  aria-label={`Remove ${d.file_name}`}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </nav>
  )
}
