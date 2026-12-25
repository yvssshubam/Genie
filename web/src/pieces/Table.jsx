import Icon, { Leaf } from './Icon.jsx'

// The table everything lies on. `isSet` is for order status: on a phone the picture then shows a set table.
// `ref` is needed to turn pages (see pageTurn.js).
export default function Table({ isSet = false, ref, children }) {
  return (
    <div className="table" ref={ref}>
      <picture className="table-picture">
        <source media="(max-width: 819px)" srcSet={isSet ? '/table/table-set.webp' : '/table/table-phone-light.webp'} />
        <img src="/table/table-wide-light.webp" alt="" />
      </picture>
      {children}
    </div>
  )
}

// The bar on top of every page after login. `side` is "menu" or "browse".
// `minutes` shows the yellow button while an order is on its way and you are on another page.
export function TopBar({ side, onMenu, onBrowse, minutes, onTrack, onAccount }) {
  return (
    <header className="top-bar">
      <button className="brand" onClick={onMenu} aria-label="Twiggy, back to the menu">
        <Leaf />
        <span className="only-laptop">Twiggy</span>
      </button>
      <div className="switch" role="group" aria-label="Choose a view">
        <button onClick={onMenu} aria-pressed={side === 'menu'}>
          <Icon name="book" /> Menu
        </button>
        <button onClick={onBrowse} aria-pressed={side === 'browse'}>
          <Icon name="shop" /> Browse
        </button>
      </div>
      <div className="top-bar-end">
        {minutes != null && (
          <button className="minutes-button" onClick={onTrack} aria-label={`Your order, ${minutes} minutes to go`}>
            <Icon name="clock" /> {minutes} min
          </button>
        )}
        <button className="white-button is-square" onClick={onAccount} aria-label="You: food rules and orders">
          <Icon name="user" size={21} />
        </button>
      </div>
    </header>
  )
}
