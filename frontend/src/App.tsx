import { useState } from 'react'
import AnalyzeTab from './components/AnalyzeTab'
import ObservabilityTab from './components/ObservabilityTab'

export default function App() {
  const [tab, setTab] = useState<'analyze' | 'observability'>('analyze')
  return (
    <main>
      <h1>ProofCall AI</h1>
      <p className="muted">Every assessment backed by evidence.</p>
      <nav>
        <button className={tab === 'analyze' ? 'active' : ''} onClick={() => setTab('analyze')}>
          Analyze Call
        </button>
        <button
          className={tab === 'observability' ? 'active' : ''}
          onClick={() => setTab('observability')}
        >
          Observability
        </button>
      </nav>
      {tab === 'analyze' ? <AnalyzeTab /> : <ObservabilityTab />}
    </main>
  )
}
