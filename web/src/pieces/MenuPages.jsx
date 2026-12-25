import Icon from './Icon.jsx'
import { AskDishes, NextPageLine, UsualDish } from './Dishes.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'

// The first page. Someone with past orders sees their usual, a new person sees their food rules.
// usuals: what this person ordered before and can order now. `usualLine` is said above them, and
// `usualNote` is what was checked.
export function WelcomePage({ name, usuals, usualLine, usualNote, foodRules, address, tryDishes, onAdd, onChangeRules, onNext }) {
  const isKnown = Boolean(usualLine)
  const picture = usuals.length > 0 ? usuals[0].name : tryDishes[0].name
  return (
    <div className="welcome">
      <img className="welcome-picture" src={dishPicture(picture)} onError={hidePicture} alt="" />
      <div className="welcome-words">
        <h1>
          {isKnown ? 'Welcome back' : 'Welcome'}, {name}
        </h1>
        <p>{isKnown ? usualLine : 'I’ll only show you food that fits you.'}</p>
        {usuals.map((dish) => (
          <UsualDish key={dish.name} dish={dish} onAdd={onAdd} />
        ))}
        {usuals.length > 0 && usualNote && <p className="usual-note small">{usualNote}</p>}
        {usuals.length === 0 && (
          <div className="welcome-rules">
            <p className="fact">
              <Icon name="shield" /> <span>{foodRules}</span>
            </p>
            <p className="fact">
              <Icon name="pin" /> <span>{address}</span>
            </p>
            <button className="link" onClick={onChangeRules}>
              Change
            </button>
          </div>
        )}
      </div>
      <NextPageLine label={isKnown ? 'Or try something new' : 'See what’s good'} dishes={tryDishes} onClick={onNext} />
    </div>
  )
}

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
