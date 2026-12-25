import { goTo } from '../navigation.js'
import { Offline } from './SmallPieces.jsx'

// One sentence and one button, for example "This page is not here".
export function Message({ title, text, button, to }) {
  return (
    <div className="plain">
      <main className="offline">
        <h1>{title}</h1>
        <p>{text}</p>
        <button className="main-button" onClick={() => goTo(to)}>
          {button}
        </button>
      </main>
    </div>
  )
}

// Nothing could be loaded at all.
export function OfflinePage({ problem }) {
  const retry = () => window.location.reload()
  if (problem.code === 'NO_CONNECTION') {
    return (
      <div className="plain">
        <Offline onRetry={retry} />
      </div>
    )
  }
  return (
    <div className="plain">
      <main className="offline">
        <h1>That didn’t work</h1>
        <p>{problem.message}</p>
        <button className="main-button" onClick={retry}>
          Try again
        </button>
      </main>
    </div>
  )
}
