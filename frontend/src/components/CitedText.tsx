import Markdown from 'react-markdown'
import type { Citation } from '../lib/api'
import { linkCitations } from '../lib/citations'


interface Props {
  text: string
  citations: Citation[]
  onCite: (c: Citation) => void
  inline?: boolean
}

export function CitedText({ text, citations, onCite, inline = false }: Props) {
  const byN = new Map(citations.map((c) => [c.n, c]))
  return (
    <div className={inline ? 'prose-study inline [&>p]:inline [&>p]:mb-0' : 'prose-study'}>
      <Markdown
        components={{
          a: ({ href, children }) => {
            const n = href?.startsWith('#cite-') ? Number(href.slice(6)) : NaN
            const cite = byN.get(n)
            if (!href?.startsWith('#cite-')) {
              return <a href={href} target="_blank" rel="noreferrer" className="text-indigo-700 underline">{children}</a>
            }
            if (!cite) return null // never show a citation the backend could not verify
            return (
              <button
                type="button"
                onClick={() => onCite(cite)}
                title={`${cite.file_name}, ${cite.locator}`}
                className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-indigo-50 px-1 align-text-top text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-200 transition hover:bg-indigo-600 hover:text-white"
              >
                {n}
              </button>
            )
          },
        }}
      >
        {linkCitations(text)}
      </Markdown>
    </div>
  )
}

export function SourceList({ citations, onCite }: { citations: Citation[]; onCite: (c: Citation) => void }) {
  if (!citations.length) return null
  return (
    <ol className="mt-4 space-y-1 border-t border-slate-200 pt-3 text-sm">
      {citations.map((c) => (
        <li key={`${c.n}-${c.chunk_id}`}>
          <button type="button" onClick={() => onCite(c)} className="group flex w-full gap-2 text-left">
            <span className="mt-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-slate-100 text-[11px] font-semibold text-slate-600 group-hover:bg-indigo-600 group-hover:text-white">
              {c.n}
            </span>
            <span className="text-slate-600 group-hover:text-indigo-700">
              <span className="font-medium text-slate-800">{c.file_name}</span>, {c.locator}
              {c.heading && c.locator !== `§ ${c.heading}` ? <span className="text-slate-400"> · {c.heading}</span> : null}
            </span>
          </button>
        </li>
      ))}
    </ol>
  )
}
