import Empty from './Empty.jsx'
import Link from './Link.jsx'

// For a page that could not be loaded at all. The words come from the server or from api.js.
export default function LoadProblem({ problem }) {
  const isGone = /NOT_FOUND$/.test(problem.code) // trying again would not help
  return (
    <div role="alert">
      <Empty icon={problem.code === 'NO_CONNECTION' ? 'offline' : 'close'} title={problem.message}>
        {isGone ? (
          <Link className="btn" to="/">
            Go to the first page
          </Link>
        ) : (
          <button type="button" className="btn" onClick={() => window.location.reload()}>
            Try again
          </button>
        )}
      </Empty>
    </div>
  )
}
