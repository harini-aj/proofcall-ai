import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { analyze, type AnalyzeResponse } from '../api'
import { toWav } from '../wav'

const ESTIMATE = 'Estimated time: 1–3 minutes depending on call length.'

export default function AnalyzeTab() {
  const [file, setFile] = useState<{ blob: Blob; name: string } | null>(null)
  const [callerId, setCallerId] = useState('')
  const [department, setDepartment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<AnalyzeResponse | null>(null)
  const [recording, setRecording] = useState(false)
  const [copied, setCopied] = useState(false)
  const recorder = useRef<MediaRecorder | null>(null)

  useEffect(() => {
    if (!busy) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [busy])

  async function toggleRecording() {
    if (recording) {
      recorder.current?.stop()
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks: Blob[] = []
      const rec = new MediaRecorder(stream)
      rec.ondataavailable = (e) => chunks.push(e.data)
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        setRecording(false)
        try {
          const wav = await toWav(new Blob(chunks, { type: rec.mimeType }))
          setFile({ blob: wav, name: 'recording.wav' })
        } catch {
          setError('Could not process the recording. Please try again.')
        }
      }
      rec.start()
      recorder.current = rec
      setRecording(true)
    } catch {
      setError('Microphone access was denied or is unavailable.')
    }
  }

  // Show status -> run pipeline -> hide status (the finally block).
  async function submit() {
    if (!file) return
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      setResult(await analyze(file.blob, file.name, callerId, department))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  async function copyTranscript() {
    await navigator.clipboard.writeText(result?.transcript ?? '')
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div>
      <section className="card">
        <div className="row">
          <label>
            Audio (upload)
            <input
              type="file"
              accept="audio/*"
              onChange={(e) => {
                const f = e.target.files?.[0]
                setFile(f ? { blob: f, name: f.name } : null)
              }}
            />
          </label>
          <button type="button" onClick={toggleRecording} disabled={busy}>
            {recording ? '■ Stop recording' : '🎙 Record'}
          </button>
        </div>
        {file && <p className="muted">Selected: {file.name}</p>}
        <div className="row">
          <label>
            Caller ID (optional)
            <input value={callerId} onChange={(e) => setCallerId(e.target.value)} />
          </label>
          <label>
            Department (optional)
            <input value={department} onChange={(e) => setDepartment(e.target.value)} />
          </label>
        </div>
        <button className="primary" onClick={submit} disabled={!file || busy || recording}>
          Analyze Call
        </button>
        {busy && (
          <div className="warn" role="status">
            <strong>⏳ Processing…</strong> {ESTIMATE} <strong>Do not refresh or close this page.</strong>
          </div>
        )}
        {error && <p className="error">{error}</p>}
      </section>

      {result && (
        <>
          <section className="card">
            <h2>
              Status: <span className={`badge ${result.status}`}>{result.status.replace(/_/g, ' ')}</span>
            </h2>
            {result.error && <p className="error">{result.error}</p>}
            {result.human_review && (
              <div className="review">
                <strong>Human review required</strong>
                <ul>
                  {result.review_reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
            {(result.pdf_url || result.json_url) && (
              <p>
                {result.pdf_url && (
                  <a href={result.pdf_url} download>
                    Download PDF
                  </a>
                )}
                {result.pdf_url && result.json_url && ' · '}
                {result.json_url && (
                  <a href={result.json_url} download>
                    Download JSON
                  </a>
                )}
              </p>
            )}
          </section>

          {result.transcript && (
            <section className="card">
              <div className="row spread">
                <h2>Transcript</h2>
                <button onClick={copyTranscript}>{copied ? 'Copied!' : 'Copy'}</button>
              </div>
              <textarea className="transcript" rows={15} readOnly value={result.transcript} />
            </section>
          )}

          {(result.summary_md || result.qa_md) && (
            <div className="columns">
              <section className="card">
                <h2>Summary</h2>
                <Markdown>{result.summary_md}</Markdown>
              </section>
              <section className="card">
                <h2>QA</h2>
                <Markdown>{result.qa_md}</Markdown>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  )
}
