import { useMutation } from '@tanstack/react-query'
import clsx from 'clsx'
import { ChevronDown, Download, Loader2, RefreshCw, Sparkles } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { api, type Citation, type ExamPack, type KeyPoints, type Summary } from '../lib/api'
import { CitedText, SourceList } from './CitedText'

type Kind = 'summary' | 'key_points' | 'exam_pack'

const scopeKey = (p: Props) => `${p.ws}:${p.documentIds?.join(',') ?? 'all'}`

interface Props {
  ws: string
  documentIds: string[] | null
  onCite: (c: Citation) => void
}

function Shell<T>({
  ws, documentIds, kind, title, blurb, run, render, n,
}: Props & {
  kind: Kind
  title: string
  blurb: string
  n?: number
  run: (refresh: boolean) => Promise<T>
  render: (data: T) => ReactNode
}) {
  const m = useMutation({ mutationFn: run })

  const exportAs = (format: string) => api.export(ws, { kind, format, document_ids: documentIds, n })

  return (
    <div className="h-full overflow-y-auto px-6 py-6">
      <div className="mx-auto max-w-3xl">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
            <p className="text-sm text-slate-500">{blurb}</p>
          </div>
          <div className="flex gap-2">
            {m.data !== undefined && (
              <>
                <button type="button" onClick={() => m.mutate(true)} className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-600 hover:bg-slate-50">
                  <RefreshCw className="size-3.5" /> Regenerate
                </button>
                <ExportMenu kind={kind} onExport={exportAs} />
              </>
            )}
            {m.data === undefined && (
              <button
                type="button"
                onClick={() => m.mutate(false)}
                disabled={m.isPending}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-60"
              >
                {m.isPending ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />} Generate
              </button>
            )}
          </div>
        </div>
        {m.isPending && (
          <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
            Reading every section of the selected materials. The first run on a long document takes a little while; later runs reuse the notes.
          </p>
        )}
        {m.isError && <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-800">{(m.error as Error).message}</p>}
        {m.data !== undefined && !m.isPending && render(m.data)}
      </div>
    </div>
  )
}

function ExportMenu({ kind, onExport }: { kind: Kind; onExport: (f: string) => Promise<void> }) {
  const [open, setOpen] = useState(false)
  const formats: [string, string][] = [['md', 'Markdown'], ['docx', 'Word (.docx)']]
  if (kind === 'exam_pack') formats.push(['anki', 'Anki flashcards (.csv)'])
  return (
    <div className="relative">
      <button type="button" onClick={() => setOpen((o) => !o)} className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-600 hover:bg-slate-50">
        <Download className="size-3.5" /> Export <ChevronDown className="size-3" />
      </button>
      {open && (
        <ul className="absolute right-0 z-10 mt-1 w-48 rounded-md border border-slate-200 bg-white py-1 text-sm shadow-lg">
          {formats.map(([f, label]) => (
            <li key={f}>
              <button type="button" className="w-full px-3 py-1.5 text-left hover:bg-slate-50" onClick={() => { setOpen(false); void onExport(f) }}>
                {label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function SummaryPanel(p: Props) {
  return (
    <Shell<Summary>
      key={scopeKey(p)}
      {...p}
      kind="summary"
      title="Study summary"
      blurb="A structured summary of the whole of the selected materials, not just a sample."
      run={(refresh) => api.summary(p.ws, p.documentIds, refresh)}
      render={(s) => (
        <article className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="text-[15px] font-medium text-slate-800">
            <CitedText text={s.overview} citations={s.citations} onCite={p.onCite} />
          </div>
          {s.sections.map((sec) => (
            <section key={sec.heading} className="mt-4">
              <h3 className="mb-1 font-semibold text-slate-900">{sec.heading}</h3>
              <CitedText text={sec.text} citations={s.citations} onCite={p.onCite} />
            </section>
          ))}
          <SourceList citations={s.citations} onCite={p.onCite} />
          <p className="mt-3 text-xs text-slate-400">Generated with {s.model}</p>
        </article>
      )}
    />
  )
}

const CATEGORY_STYLE: Record<string, string> = {
  definition: 'bg-sky-50 text-sky-700',
  concept: 'bg-indigo-50 text-indigo-700',
  process: 'bg-emerald-50 text-emerald-700',
  formula: 'bg-fuchsia-50 text-fuchsia-700',
  comparison: 'bg-amber-50 text-amber-700',
  example: 'bg-slate-100 text-slate-600',
}

export function KeyPointsPanel(p: Props) {
  return (
    <Shell<KeyPoints>
      key={scopeKey(p)}
      {...p}
      kind="key_points"
      n={10}
      title="Key points"
      blurb="The ten points most worth knowing for an exam, each traceable to its source."
      run={(refresh) => api.keyPoints(p.ws, p.documentIds, 10, refresh)}
      render={(k) => (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <ol className="space-y-3">
            {k.points.map((pt, i) => (
              <li key={i} className="flex gap-3">
                <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">{i + 1}</span>
                <div className="min-w-0 flex-1">
                  <span className={clsx('mb-1 inline-block rounded px-1.5 text-[10px] font-semibold uppercase', CATEGORY_STYLE[pt.category] ?? CATEGORY_STYLE.concept)}>
                    {pt.category}
                  </span>
                  <CitedText text={pt.point} citations={k.citations} onCite={p.onCite} />
                </div>
              </li>
            ))}
          </ol>
          <SourceList citations={k.citations} onCite={p.onCite} />
        </div>
      )}
    />
  )
}

const DIFFICULTY_STYLE = { easy: 'bg-emerald-50 text-emerald-700', medium: 'bg-amber-50 text-amber-700', hard: 'bg-rose-50 text-rose-700' }

export function ExamPanel(p: Props) {
  const [n, setN] = useState(5)
  return (
    <div className="flex h-full flex-col">
      <div className="mx-auto w-full max-w-3xl px-6 pt-4">
        <label className="flex items-center gap-2 text-sm text-slate-500">
          Questions
          <select value={n} onChange={(e) => setN(Number(e.target.value))} className="rounded-md border border-slate-200 bg-white px-1.5 py-0.5">
            {[3, 5, 8, 10].map((v) => <option key={v}>{v}</option>)}
          </select>
        </label>
      </div>
      <div className="min-h-0 flex-1">
        <Shell<ExamPack>
          key={`${scopeKey(p)}:${n}`}
          {...p}
          kind="exam_pack"
          n={n}
          title="Exam pack"
          blurb="Exam-style questions with model answers and marking points. Each answer has its own sources."
          run={(refresh) => api.examPack(p.ws, p.documentIds, n, refresh)}
          render={(e) => (
            <div className="space-y-4">
              {e.questions.map((q, i) => <ExamCard key={i} i={i} q={q} onCite={p.onCite} />)}
            </div>
          )}
        />
      </div>
    </div>
  )
}

function ExamCard({ i, q, onCite }: { i: number; q: ExamPack['questions'][number]; onCite: (c: Citation) => void }) {
  const [show, setShow] = useState(false)
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-semibold text-slate-500">Q{i + 1}</span>
        <span className={clsx('rounded px-1.5 font-semibold capitalize', DIFFICULTY_STYLE[q.difficulty] ?? DIFFICULTY_STYLE.medium)}>{q.difficulty}</span>
        <span className="rounded bg-slate-100 px-1.5 capitalize text-slate-600">{q.type}</span>
        <span className="text-slate-400">{q.marks} marks</span>
      </div>
      <p className="font-medium text-slate-900">{q.question}</p>
      <button type="button" onClick={() => setShow((s) => !s)} className="mt-3 text-sm font-medium text-indigo-700 hover:underline">
        {show ? 'Hide model answer' : 'Try it first, then reveal the model answer'}
      </button>
      {show && (
        <div className="mt-3 border-t border-slate-100 pt-3 text-[15px]">
          <CitedText text={q.answer} citations={q.citations} onCite={onCite} />
          {q.marking_points.length > 0 && (
            <div className="mt-2 rounded-md bg-slate-50 p-3 text-sm">
              <p className="mb-1 font-semibold text-slate-700">Marking points</p>
              <ul className="list-disc space-y-0.5 pl-5 text-slate-600">
                {q.marking_points.map((m) => <li key={m}>{m}</li>)}
              </ul>
            </div>
          )}
          <SourceList citations={q.citations} onCite={onCite} />
        </div>
      )}
    </div>
  )
}
