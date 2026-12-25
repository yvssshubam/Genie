import { goTo } from '../navigation.js'
import CartButton from '../pieces/CartButton.jsx'
import { Offline } from '../pieces/SmallPieces.jsx'
import { TopBar } from '../pieces/Table.jsx'

// The plain white pages: Browse, food rules, orders. They feel different from the menu on purpose.
export default function PlainPage({ side, isNarrow, cart, minutes, onTrack, children }) {
  return (
    <div className="plain">
      <TopBar
        side={side}
        onMenu={() => goTo('/')}
        onBrowse={() => goTo('/restaurants')}
        onAccount={() => goTo('/food-rules')}
        minutes={minutes}
        onTrack={onTrack}
      />
      <main className="plain-page">
        <div className={isNarrow ? 'plain-inner is-narrow' : 'plain-inner'}>{children}</div>
      </main>
      {cart && <CartButton place="on-browse" {...cart} onClick={() => goTo('/cart')} />}
    </div>
  )
}

// The two tabs behind "You" in the top bar.
export function YouTabs({ current }) {
  const tabs = [
    ['Food rules', '/food-rules'],
    ['Orders', '/orders'],
  ]
  return (
    <div className="tabs" role="group" aria-label="You">
      {tabs.map(([name, path]) => (
        <button key={name} aria-pressed={name === current} onClick={() => goTo(path)}>
          {name}
        </button>
      ))}
    </div>
  )
}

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

export function Problem({ problem }) {
  return (
    problem && (
      <p className="warning" role="alert">
        {problem.message}
      </p>
    )
  )
}

export function PictureNote() {
  return <p className="picture-note">Pictures show the type of dish, not the restaurant’s own food.</p>
}
