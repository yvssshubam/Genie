import Icon from './Icon.jsx'
import { Dish, NextPageLine, Stepper } from './Dishes.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'
import { splitName } from './splitName.js'

// The three parts of the order page. Put them in <OpenMenu isTogether isWhole>:
//   left={<OrderDishes />}  right={<OrderSummary />}  phoneNext={<MoreDishes />}
//
// order: { restaurant, cuisine, minutes, arrivesAt, address, allergyLine, lines, total, budgetLine }
// line:  { dish, quantity, price }   more: other dishes from the same restaurant

export function OrderDishes({ order, more, onLess, onMore, onAdd }) {
  const pictures = [...new Set(order.lines.map((line) => dishPicture(line.dish.name)))].slice(0, 3)
  return (
    <div className="order-dishes">
      <div className="order-pictures only-phone">
        {pictures.map((picture) => (
          <img key={picture} src={picture} onError={hidePicture} alt="" />
        ))}
        <div className="small-plate">
          <img src="/table/plate.webp" alt="" />
          <p>
            Arrives in <b>{order.minutes} min</b>
          </p>
        </div>
      </div>
      <h1 className="page-title">Your order</h1>
      <p className="order-from">
        From {order.restaurant}, {order.cuisine}
      </p>
      {order.lines.map((line) => {
        const { name, size } = splitName(line.dish.name)
        return (
          <div className="order-line" key={line.dish.id}>
            <img className="only-laptop" src={dishPicture(line.dish.name)} onError={hidePicture} alt="" />
            <div className="order-line-words">
              <p className="order-line-name">{name}</p>
              <p className="small">
                {size && `${size}, `}Spice&nbsp;{line.dish.spice}
                <span className="only-laptop">, {line.dish.minutes} min</span>
              </p>
              <p className="order-line-price only-laptop">₹{line.price}</p>
            </div>
            <Stepper quantity={line.quantity} onLess={() => onLess(line)} onMore={() => onMore(line)} />
            <span className="order-line-price only-phone">₹{line.price}</span>
          </div>
        )
      })}
      {more.length > 0 && (
        <div className="more-tiles only-laptop">
          <h2>More from {order.restaurant}</h2>
          <div>
            {more.slice(0, 3).map((dish) => (
              <article key={dish.id}>
                <img loading="lazy" src={dishPicture(dish.name)} onError={hidePicture} alt="" />
                <p className="more-name">{splitName(dish.name).name}</p>
                <p className="small">₹{dish.price}</p>
                <button className="add-quiet" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
                  Add
                </button>
              </article>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// isChecking: the cart has just changed, and this order is not checked again yet. It can't be placed.
export function OrderSummary({ order, more, isPlacing, isChecking, onChangeAddress, onPlace, onShowMore, children }) {
  const isOver = Boolean(order.budgetLine)
  const label = isPlacing ? 'Placing your order…' : isChecking ? 'Checking your order…' : isOver ? `Place it for exactly ₹${order.total}` : `Place order: ₹${order.total}`
  return (
    <div className="order-summary">
      <div className="arrival only-laptop">
        <span className="arrival-clock">
          <Icon name="clock" size={44} />
        </span>
        <p>
          Arrives in about <b>{order.minutes} min</b> around {order.arrivesAt}
        </p>
      </div>
      <div className="order-facts">
        <p className="fact only-phone">
          <Icon name="clock" size={21} /> <span>Arrives around {order.arrivesAt}</span>
        </p>
        <p className="fact">
          <Icon name="pin" size={21} /> <span>{order.address}</span>
          <button className="link" onClick={onChangeAddress}>
            Change
          </button>
        </p>
        {order.allergyLine && (
          <p className="fact">
            <Icon name="shield" size={21} /> <span>{order.allergyLine}</span>
          </p>
        )}
        {children}
      </div>
      {more.length > 0 && <NextPageLine label="Add another dish" dishes={more} onClick={onShowMore} />}
      <div className="order-total">
        {order.lines.map((line) => (
          <p className="bill-line only-laptop" key={line.dish.id}>
            <span>
              {line.quantity} × {splitName(line.dish.name).name}
            </span>
            <span>₹{line.price}</span>
          </p>
        ))}
        <p className="total">
          Total <b>₹{order.total}</b>
        </p>
        {isOver && <p className="warning">{order.budgetLine}</p>}
        <button className="main-button" onClick={onPlace} disabled={isPlacing || isChecking}>
          {label}
        </button>
      </div>
    </div>
  )
}

// Phones only: the page after the order page.
export function MoreDishes({ restaurant, dishes, onAdd, onBack }) {
  return (
    <div className="more-dishes">
      <h2 className="page-title">More from {restaurant}</h2>
      {dishes.map((dish) => (
        <Dish key={dish.id} dish={dish} showPlace={false} onAdd={onAdd} />
      ))}
      <button className="second-button" onClick={onBack}>
        Back to your order
      </button>
    </div>
  )
}
