import { Component, type ReactNode } from 'react'

import { Button, ErrorMessage } from './ui'

/**
 * Shown when a page breaks, most often because the app was updated and an open tab asks for a
 * file that is gone. Reloading fixes that. It waits for a click, so it can never loop.
 */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="card space-y-4 p-5">
        <ErrorMessage>This part of the page could not be shown. The app may have been updated.</ErrorMessage>
        <Button onClick={() => window.location.reload()}>Reload the page</Button>
      </div>
    )
  }
}
