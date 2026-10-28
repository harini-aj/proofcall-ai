import { useCallback, useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import { getDashboard, type Dashboard } from '../api'

// The tab is mounted when selected, so it refreshes automatically on tab click.
export default function ObservabilityTab() {
  const [data, setData] = useState<Dashboard | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await getDashboard())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load dashboard.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  return (
    <div>
      <button onClick={refresh} disabled={loading}>
        {loading ? 'Refreshing…' : 'Refresh'}
      </button>
      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <div className="columns">
            <section className="card">
              <Markdown>{data.metrics_md}</Markdown>
            </section>
            <section className="card">
              <Markdown
                components={{ a: (props) => <a {...props} target="_blank" rel="noreferrer" /> }}
              >
                {data.langsmith_md}
              </Markdown>
            </section>
          </div>
          <section className="card">
            <h2>Recent audit events (latest 20)</h2>
            {data.audit_rows.length === 0 ? (
              <p className="muted">No events yet.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    {data.columns.map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.audit_rows.map((row, i) => (
                    <tr key={i}>
                      {row.map((cell, j) => (
                        <td key={j}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </div>
  )
}
