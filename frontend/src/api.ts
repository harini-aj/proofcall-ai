export interface AnalyzeResponse {
  status: string
  call_id: string | null
  error: string | null
  human_review: boolean
  review_reasons: string[]
  transcript: string
  summary_md: string
  qa_md: string
  pdf_url: string | null
  json_url: string | null
}

export interface Dashboard {
  metrics_md: string
  langsmith_md: string
  columns: string[]
  audit_rows: string[][]
}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* keep default message */
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export async function analyze(
  audio: Blob,
  filename: string,
  callerId: string,
  department: string,
): Promise<AnalyzeResponse> {
  const form = new FormData()
  form.append('audio', audio, filename)
  if (callerId) form.append('caller_id', callerId)
  if (department) form.append('department', department)
  return parse(await fetch('/api/analyze', { method: 'POST', body: form }))
}

export async function getDashboard(): Promise<Dashboard> {
  return parse(await fetch('/api/observability'))
}
