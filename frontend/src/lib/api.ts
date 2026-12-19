// Typed client for the FastAPI backend.

export interface Workspace {
  id: string
  name: string
  description: string
  created_at: number
  n_documents: number
  n_chunks: number
}

export interface DocumentInfo {
  id: string
  workspace_id: string
  file_name: string
  file_type: string
  size_bytes: number
  n_units: number
  n_chunks: number
  created_at: number
}

export interface Citation {
  n: number
  chunk_id: string
  document_id: string
  file_name: string
  file_type: string
  locator: string
  page: number | null
  heading: string | null
  text: string
  score: number | null
}

export interface Status {
  version: string
  llm: { provider: string; model: string; configured: boolean }
  providers: Record<string, { default_model: string; needs_key: boolean }>
  embedding_model: string
  reranker: string | null
  supported_types: string[]
}

export interface Summary {
  overview: string
  sections: { heading: string; text: string }[]
  citations: Citation[]
  model: string
}

export interface KeyPoints {
  points: { point: string; category: string }[]
  citations: Citation[]
  model: string
}

export interface ExamQuestion {
  question: string
  difficulty: 'easy' | 'medium' | 'hard'
  type: string
  marks: number
  answer: string
  marking_points: string[]
  citations: Citation[]
}

export interface ExamPack {
  questions: ExamQuestion[]
  model: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
}

export class ApiError extends Error {
  status: number
  kind?: string
  constructor(message: string, status: number, kind?: string) {
    super(message)
    this.status = status
    this.kind = kind
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  if (!res.ok) {
    let detail = res.statusText
    let kind: string | undefined
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      kind = body.kind
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail, res.status, kind)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  status: () => request<Status>('/api/status'),
  setLLM: (body: { provider: string; model?: string; api_key?: string; base_url?: string }) =>
    request<Status>('/api/settings/llm', json(body)),
  testLLM: () => request<{ ok: boolean; reply: string }>('/api/settings/llm/test', { method: 'POST' }),

  workspaces: () => request<Workspace[]>('/api/workspaces'),
  createWorkspace: (name: string) => request<Workspace>('/api/workspaces', json({ name })),
  deleteWorkspace: (id: string) => request<void>(`/api/workspaces/${id}`, { method: 'DELETE' }),

  documents: (ws: string) => request<DocumentInfo[]>(`/api/workspaces/${ws}/documents`),
  upload: (ws: string, files: File[], ocr = false) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    form.append('ocr', String(ocr))
    return request<{ added: DocumentInfo[]; errors: { file_name: string; error: string }[] }>(
      `/api/workspaces/${ws}/documents`,
      { method: 'POST', body: form },
    )
  },
  deleteDocument: (id: string) => request<void>(`/api/documents/${id}`, { method: 'DELETE' }),
  fileUrl: (id: string, page?: number | null) =>
    `/api/documents/${id}/file${page ? `#page=${page}` : ''}`,

  chats: (ws: string) =>
    request<{ id: string; title: string; created_at: number }[]>(`/api/workspaces/${ws}/chats`),
  createChat: (ws: string) => request<{ id: string; title: string }>(`/api/workspaces/${ws}/chats`, json({})),
  messages: (chat: string) => request<ChatMessage[]>(`/api/chats/${chat}/messages`),
  deleteChat: (chat: string) => request<void>(`/api/chats/${chat}`, { method: 'DELETE' }),

  summary: (ws: string, document_ids: string[] | null, refresh = false) =>
    request<Summary>(`/api/workspaces/${ws}/summary`, json({ document_ids, refresh })),
  keyPoints: (ws: string, document_ids: string[] | null, n = 10, refresh = false) =>
    request<KeyPoints>(`/api/workspaces/${ws}/key-points`, json({ document_ids, n, refresh })),
  examPack: (ws: string, document_ids: string[] | null, n = 5, refresh = false) =>
    request<ExamPack>(`/api/workspaces/${ws}/exam-pack`, json({ document_ids, n, refresh })),

  async export(
    ws: string,
    body: { kind: string; format: string; document_ids: string[] | null; n?: number },
  ) {
    const res = await fetch(`/api/workspaces/${ws}/export`, json(body))
    if (!res.ok) throw new ApiError((await res.json()).detail ?? 'Export failed', res.status)
    const name =
      /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'export'
    const url = URL.createObjectURL(await res.blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: name })
    a.click()
    URL.revokeObjectURL(url)
  },
}

export type AskEvent =
  | { type: 'retrieval'; query: string; sources: Citation[] }
  | { type: 'token'; text: string }
  | { type: 'done'; answer: string; citations: Citation[]; sources: Citation[]; message_id?: string }
  | { type: 'error'; message: string; sources?: Citation[] }

/** POST a question and parse the Server-Sent Events stream. */
export async function ask(
  chatId: string,
  question: string,
  documentIds: string[] | null,
  onEvent: (e: AskEvent) => void,
  signal?: AbortSignal,
) {
  const res = await fetch(`/api/chats/${chatId}/ask`, { ...json({ question, document_ids: documentIds }), signal })
  if (!res.ok || !res.body) {
    let detail = res.statusText
    try { detail = (await res.json()).detail } catch { /* ignore */ }
    throw new ApiError(detail, res.status)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const frames = buffer.split(/\r?\n\r?\n/)
    buffer = frames.pop() ?? ''
    for (const frame of frames) parseFrame(frame, onEvent)
  }
  if (buffer.trim()) parseFrame(buffer, onEvent)
}

export function parseFrame(frame: string, onEvent: (e: AskEvent) => void) {
  const data = frame
    .split(/\r?\n/)
    .filter((l) => l.startsWith('data:'))
    .map((l) => l.slice(5).trimStart())
    .join('\n')
  if (data) onEvent(JSON.parse(data) as AskEvent)
}
