import { Component, type ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'

/**
 * Catches render errors in one screen so the rest of the app (sidebar, navigation)
 * keeps working. `resetKey` (the current path) clears the error when the user navigates.
 */
export default class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null })
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="panel mx-auto mt-10 max-w-lg p-6 text-center">
        <AlertTriangle className="mx-auto mb-3 h-8 w-8 text-bad" />
        <h2 className="font-display text-lg font-semibold text-ink">This screen hit an error</h2>
        <p className="mt-1 text-sm text-muted">Your data is safe. Try reloading, or pick another screen from the menu.</p>
        <button className="mt-4 rounded-xl border border-line/20 px-4 py-2 text-sm text-ink hover:bg-line/5" onClick={() => window.location.reload()}>Reload</button>
      </div>
    )
  }
}
