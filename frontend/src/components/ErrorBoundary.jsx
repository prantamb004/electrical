import React from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    if (typeof console !== 'undefined') {
      console.error('Portal page crashed', error, info)
    }
  }

  reset = () => {
    this.setState({ error: null })
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="card" style={{ margin: 24, padding: 32, textAlign: 'center' }}>
        <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 12, color: 'var(--danger)' }}>
          <AlertTriangle size={32} />
        </div>
        <h2 style={{ marginBottom: 8 }}>This page ran into a problem</h2>
        <p style={{ color: 'var(--ink-2)', marginBottom: 18 }}>
          {this.state.error.message || 'An unexpected rendering error occurred.'}
        </p>
        <div style={{ display: 'flex', justifyContent: 'center', gap: 10, flexWrap: 'wrap' }}>
          <button className="btn btn-primary" onClick={this.reset}>
            <RefreshCw size={15} /> Try again
          </button>
          <button className="btn btn-ghost" onClick={() => window.location.assign('/')}>
            Go to dashboard
          </button>
        </div>
      </div>
    )
  }
}
