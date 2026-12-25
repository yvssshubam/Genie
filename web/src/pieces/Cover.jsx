import { land } from '../opening.js'
import Icon, { Leaf } from './Icon.jsx'

// The closed menu. Sign up, log in, and food rules all sit on it: pass your form as `children`.
// `corner` is the button at the top right, for example { label: 'Try the demo', onClick }.
export default function Cover({ title, note, corner, onBrowse, children }) {
  return (
    <>
      <header className="cover-bar">
        <button className="white-button" onClick={onBrowse}>
          <Icon name="shop" /> <span>Browse<span className="only-laptop"> restaurants</span></span>
        </button>
        {corner && (
          <button className="white-button" onClick={corner.onClick}>
            {corner.label}
          </button>
        )}
      </header>
      <main className="cover" ref={land}>
        <div className="cover-page">
          <img className="cover-picture" src="/dishes/cover.webp" alt="" />
          <div className="cover-body">
            <div>
              <h1 className="cover-title">
                {title} <Leaf size={32} />
              </h1>
              {note && <p className="cover-note">{note}</p>}
            </div>
            {children}
          </div>
        </div>
      </main>
    </>
  )
}

// The menu before it opens: while the dishes are on their way, or when they didn't come. index.html
// has the same one, for the time before this code is here: change both together.
export function ClosedMenu({ problem, onRetry }) {
  return (
    <main className="cover" ref={land}>
      <div className="cover-page">
        <img className="cover-picture" src="/dishes/cover.webp" alt="" />
        <div className="cover-body">
          <div>
            <h1 className="cover-title">
              Twiggy <Leaf size={32} />
            </h1>
            <p className="cover-note" role="status">
              {problem ? problem.message : 'Here comes your menu.'}
            </p>
          </div>
          {problem && (
            <button className="main-button" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      </div>
    </main>
  )
}
