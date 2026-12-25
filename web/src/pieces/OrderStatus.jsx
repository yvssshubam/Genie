import Icon from './Icon.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'

// The words are the same as in the rules. Phones show the short name under each icon.
const STEPS = [
  { icon: 'placed', name: 'Order placed', short: 'Placed' },
  { icon: 'accepted', name: 'Restaurant accepted', short: 'Accepted' },
  { icon: 'cooking', name: 'Cooking', short: 'Cooking' },
  { icon: 'onTheWay', name: 'Out for delivery', short: 'On the way' },
  { icon: 'delivered', name: 'Delivered', short: 'Delivered' },
]
const CANCELLED = [STEPS[0], { icon: 'close', name: 'Cancelled', short: 'Cancelled' }]
const RING = 2 * Math.PI * 33

// The set table after ordering: the plate counts the minutes, the card says where the order is.
//
// order: { title, note, step (0 to 4), isCancelled, isLate, minutesLeft, minutesAtStart, arrivesAt,
//          lines: [{ label, price }], total, address, dishName, canCancel }
// otherOrder: { dishName, minutes } when a second order is on its way
export default function OrderStatus({ order, otherOrder, onCancel, onMenu, onAgain, onOtherOrder }) {
  const isDone = order.isCancelled || order.step === 4
  return (
    <main className="status">
      <Plate order={order} />
      <article className={otherOrder ? 'order-card has-other' : 'order-card'} aria-label="Your order">
        <div className="order-card-top">
          <h1 aria-live="polite">{order.title}</h1>
          {order.canCancel && (
            <button className="link is-red only-phone" onClick={onCancel}>
              Cancel order
            </button>
          )}
          <p>{order.note}</p>
        </div>
        <Steps step={order.step} isCancelled={order.isCancelled} />
        {/* Only this list scrolls. Everything else on the card stays still. */}
        <div className="order-list" tabIndex={0} role="region" aria-label="Your dishes and address">
          {order.lines.map((line) => (
            <p className="bill-line" key={line.label}>
              <span>{line.label}</span>
              <span>₹{line.price}</span>
            </p>
          ))}
          <p className="fact">
            <Icon name="pin" /> <span>{order.address}</span>
          </p>
        </div>
        <p className="order-card-total">
          <span>Total</span>
          <span>₹{order.total}</span>
        </p>
        {otherOrder && (
          <button className="other-order" onClick={onOtherOrder}>
            Your other order: {otherOrder.dishName}
            <span>
              {otherOrder.minutes} min <Icon name="right" size={17} />
            </span>
          </button>
        )}
        <div className="order-card-buttons">
          {order.canCancel && (
            <button className="second-button is-red only-laptop" onClick={onCancel}>
              Cancel order
            </button>
          )}
          {isDone ? (
            <button className="main-button" onClick={onAgain}>
              Order again
            </button>
          ) : (
            <button className="second-button" onClick={onMenu}>
              Back to the menu
            </button>
          )}
        </div>
      </article>
    </main>
  )
}

function Plate({ order }) {
  const isServed = order.step === 4 && !order.isCancelled
  const part = order.isLate ? 0.97 : Math.max(0.02, 1 - order.minutesLeft / order.minutesAtStart)
  return (
    <div className="plate-space">
      <div className="plate">
        <img src="/table/plate.webp" alt="" />
        {isServed && <img className="plate-food" src={dishPicture(order.dishName)} onError={hidePicture} alt="" />}
        {!isServed && !order.isCancelled && (
          <svg className="plate-ring" viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="33" />
            <circle cx="50" cy="50" r="33" className="is-done" strokeDasharray={`${RING * part} ${RING}`} />
          </svg>
        )}
        {!isServed && (
          <p className={order.isCancelled || order.isLate ? 'plate-words is-long' : 'plate-words'}>
            {order.isCancelled && <b>Cancelled</b>}
            {!order.isCancelled && order.isLate && <b>Any minute now</b>}
            {!order.isCancelled && !order.isLate && (
              <>
                Arriving in <b>{order.minutesLeft} min</b> around {order.arrivesAt}
              </>
            )}
          </p>
        )}
      </div>
    </div>
  )
}

function Steps({ step, isCancelled }) {
  const steps = isCancelled ? CANCELLED : STEPS
  return (
    <ol className="steps">
      {steps.map((item, index) => {
        const isDone = isCancelled || index < step || step === 4
        const isNow = !isDone && index === step
        const state = item.name === 'Cancelled' ? 'is-cancelled' : isDone ? 'is-done' : isNow ? 'is-now' : ''
        return (
          <li key={item.name} className={state} aria-label={item.name + (isDone ? ', done' : isNow ? ', now' : '')}>
            <span className="step-mark">
              <Icon name={item.icon} />
            </span>
            <span className="step-name is-short">{item.short}</span>
            <span className="step-name is-full">{item.name}</span>
          </li>
        )
      })}
    </ol>
  )
}
