import { Component } from 'react'

/** Shows a way out when a page crashes, instead of an empty screen. */
export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  render() {
    if (!this.state.error) return this.props.children
    // After a new release, an open tab may ask for a file that no longer exists
    const outdated = /dynamically imported module|Importing a module|preload/i.test(this.state.error.message)
    return (
      <main className="mx-auto max-w-md px-4 py-24">
        <h1>{outdated ? 'A new version is available' : 'This page stopped working'}</h1>
        <p className="mt-2 text-soft">{outdated ? 'Reload to continue with the latest version.' : 'Your data is safe. Reload the page to try again.'}</p>
        <div className="mt-6 flex gap-2">
          <button className="btn btn-primary" onClick={() => window.location.reload()}>Reload</button>
          <a className="btn btn-quiet" href="/dashboard">Go to overview</a>
        </div>
      </main>
    )
  }
}
