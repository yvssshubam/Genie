import { AskDishes } from './Dishes.jsx'

// Dishes to ask for: 6 on a page of their own, 3 or 4 under another dish.
// `phoneTitle` is for phones, where this page comes alone and not next to another one.
export function TryPage({ title, phoneTitle = title, dishes, onAsk }) {
  return (
    <div className="try">
      <h2 className="only-laptop">{title}</h2>
      <h2 className="only-phone">{phoneTitle}</h2>
      <p>Tap a dish and I’ll find you a good one.</p>
      <AskDishes dishes={dishes} onAsk={onAsk} />
    </div>
  )
}

// What was checked for these dishes. The words come from the server, because only the server checks food rules.
// Put it on the left page with className="only-laptop", and on the right page with className="only-phone".
export function Note({ className, children }) {
  return <p className={`note ${className}`}>{children}</p>
}

export function EmptyOrder({ children }) {
  return (
    <div className="empty-order">
      <h1 className="page-title">Nothing in your order yet</h1>
      <p className="only-laptop">Pick a dish, or tell me what you feel like.</p>
      {children}
    </div>
  )
}
