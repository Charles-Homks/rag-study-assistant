import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { BookOpenCheck, Brain, ListChecks, MessageSquare, Settings2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ChatPanel } from './components/ChatPanel'
import { ModelSettings } from './components/ModelSettings'
import { Sidebar } from './components/Sidebar'
import { SourcePanel } from './components/SourcePanel'
import { ExamPanel, KeyPointsPanel, SummaryPanel } from './components/StudyPanels'
import { api, type Citation } from './lib/api'

const TABS = [
  { id: 'ask', label: 'Ask', icon: MessageSquare },
  { id: 'summary', label: 'Summary', icon: BookOpenCheck },
  { id: 'points', label: 'Key points', icon: ListChecks },
  { id: 'exam', label: 'Exam pack', icon: Brain },
] as const
type Tab = (typeof TABS)[number]['id']

export default function App() {
  const status = useQuery({ queryKey: ['status'], queryFn: api.status })
  const workspaces = useQuery({ queryKey: ['workspaces'], queryFn: api.workspaces })
  const [chosen, setChosen] = useState<string | null>(null)
  const active = chosen ?? workspaces.data?.[0]?.id ?? null
  const [tab, setTab] = useState<Tab>('ask')
  const [cite, setCite] = useState<Citation | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [settingsOpen, setSettingsOpen] = useState(false)

  const documents = useQuery({
    queryKey: ['documents', active],
    queryFn: () => api.documents(active!),
    enabled: !!active,
  })

  const selectWorkspace = (id: string) => {
    setChosen(id)
    setSelected(new Set())
    setCite(null)
  }

  const documentIds = useMemo(() => (selected.size ? [...selected].sort() : null), [selected])
  const llm = status.data?.llm
  const hasDocs = (documents.data?.length ?? 0) > 0

  return (
    <div className="flex h-full">
      <Sidebar
        workspaces={workspaces.data ?? []}
        active={active}
        onSelect={selectWorkspace}
        documents={documents.data ?? []}
        selectedDocs={selected}
        onToggleDoc={(id) =>
          setSelected((s) => {
            const next = new Set(s)
            if (next.has(id)) next.delete(id)
            else next.add(id)
            return next
          })
        }
        supportedTypes={status.data?.supported_types ?? []}
      />
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4">
          <div className="flex" role="tablist">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                role="tab"
                aria-selected={tab === id}
                type="button"
                onClick={() => setTab(id)}
                className={clsx(
                  'flex items-center gap-1.5 border-b-2 px-3 py-3 text-sm',
                  tab === id ? 'border-indigo-700 font-medium text-indigo-800' : 'border-transparent text-slate-500 hover:text-slate-800',
                )}
              >
                <Icon className="size-4" /> {label}
              </button>
            ))}
          </div>
          {llm && (
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className={clsx(
                'flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ring-1',
                llm.configured ? 'bg-emerald-50 text-emerald-800 ring-emerald-200' : 'bg-amber-50 text-amber-800 ring-amber-200',
              )}
            >
              <span className={clsx('size-1.5 rounded-full', llm.configured ? 'bg-emerald-500' : 'bg-amber-500')} />
              {llm.configured ? `${llm.provider} · ${llm.model}` : 'No model: search only'}
              <Settings2 className="size-3.5" />
            </button>
          )}
        </header>

        <div className="flex min-h-0 flex-1">
          <div className="min-w-0 flex-1">
            {!active ? (
              <Empty title="Create a workspace to begin" body="Use one workspace per course, for example “CPT 515 Cryptography”, then upload its notes, slides and past papers." />
            ) : !hasDocs ? (
              <Empty title="Upload your materials" body="Drop PDFs, Word documents, slides or spreadsheets into the panel on the left. They are indexed on your machine and stay there." />
            ) : tab === 'ask' ? (
              <ChatPanel key={active} ws={active} documentIds={documentIds} onCite={setCite} />
            ) : tab === 'summary' ? (
              <SummaryPanel ws={active} documentIds={documentIds} onCite={setCite} />
            ) : tab === 'points' ? (
              <KeyPointsPanel ws={active} documentIds={documentIds} onCite={setCite} />
            ) : (
              <ExamPanel ws={active} documentIds={documentIds} onCite={setCite} />
            )}
          </div>
          {cite && (
            <div className="w-[42%] max-w-2xl min-w-80">
              <SourcePanel cite={cite} onClose={() => setCite(null)} />
            </div>
          )}
        </div>
      </main>
      {settingsOpen && status.data && <ModelSettings status={status.data} onClose={() => setSettingsOpen(false)} />}
    </div>
  )
}

function Empty({ title, body }: { title: string; body: string }) {
  return (
    <div className="flex h-full items-center justify-center p-8">
      <div className="max-w-sm text-center">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        <p className="mt-1 text-sm text-slate-500">{body}</p>
      </div>
    </div>
  )
}
