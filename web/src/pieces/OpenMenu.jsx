import { Leaf } from './Icon.jsx'

// The open menu. On a laptop you see two pages side by side. On a phone you see one page at a time.
//
// left, right      the two pages
// phoneNext        only for checkout: a page that phones show instead of a part of the left page
// isTogether       phones show left and right under each other, as one page (dishes for a wish, checkout)
// isTurned         phones show the next page: `right`, or `phoneNext` when there is one
// isWhole          the talk box sits under the menu and does not cover it (checkout)
// bookmarks        the cuisines that have dishes for this user, for example ['North Indian', 'Desserts']
export default function OpenMenu({ left, right, phoneNext, isTogether, isTurned, isWhole, bookmarks, current = '', onBookmark }) {
  const classes = ['menu', isTogether && 'is-together', isTurned && 'is-turned', isWhole && 'is-whole'].filter(Boolean).join(' ')
  return (
    <div className={classes}>
      <nav className="bookmarks" aria-label="Bookmarks">
        {['', ...bookmarks].map((name) => (
          <button
            key={name}
            onClick={() => onBookmark(name)}
            aria-label={name ? `${name} dishes` : 'First page'}
            aria-current={name === current ? 'page' : undefined}
          >
            {name ? <span>{name}</span> : <Leaf size={18} />}
          </button>
        ))}
      </nav>
      <main className="pages">
        <div className="page-list">
          <section className="page page-left">{left}</section>
          <section className="page page-right">{right}</section>
          {phoneNext && <section className="page page-next">{phoneNext}</section>}
        </div>
      </main>
    </div>
  )
}
