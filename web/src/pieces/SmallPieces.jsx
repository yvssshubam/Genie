import Icon from './Icon.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'

// One order in "Your orders". `isLive` means it is still on its way.
export function PastOrder({ order, onTrack }) {
  return (
    <article className="past-order">
      <img src={dishPicture(order.firstDish)} onError={hidePicture} alt="" />
      <div>
        <h2>{order.label}</h2>
        <p className="small">{order.restaurant}</p>
        <p className="past-order-state">
          <b>₹{order.total}</b>
          <span className={order.isLive ? 'is-live' : ''}>{order.status}</span>
        </p>
      </div>
      {order.isLive && (
        <button className="add-quiet" onClick={onTrack}>
          Track
        </button>
      )}
    </article>
  )
}

// A small window with one question. On the Menu side Twiggy asks in the talk box instead.
export function AskWindow({ title, text, yes, no, onYes, onNo }) {
  return (
    <div className="window-shade">
      <div className="window" role="dialog" aria-modal="true" aria-label={title}>
        <h2>{title}</h2>
        <p>{text}</p>
        <button className="main-button" onClick={onYes} autoFocus>
          {yes}
        </button>
        <button className="second-button" onClick={onNo}>
          {no}
        </button>
      </div>
    </div>
  )
}

export function Offline({ onRetry }) {
  return (
    <main className="offline">
      <span className="offline-icon">
        <Icon name="offline" size={36} />
      </span>
      <h1>You’re offline</h1>
      <p>Your cart is safe. Check your internet and try again.</p>
      <button className="main-button" onClick={onRetry}>
        Try again
      </button>
    </main>
  )
}
