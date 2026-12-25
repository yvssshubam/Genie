import Icon from './Icon.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'
import { splitName } from './splitName.js'

// `isLater`: loaded when it comes into view, such as on a page that is not open yet.
function Picture({ dish, className, isLater }) {
  return <img className={className} loading={isLater ? 'lazy' : undefined} src={dishPicture(dish.name)} onError={hidePicture} alt="" />
}

export function Facts({ dish }) {
  return (
    <p className="facts">
      <span className="rating">
        <Icon name="star" size={14} /> {dish.rating.toFixed(1)}
      </span>
      <span>{dish.minutes} min</span>
      <span className="spice">Spice {dish.spice}</span>
    </p>
  )
}

// A dish you can add. `look` changes the laptop only, except "alone":
//   "row"    picture beside the words
//   "lead"   the first dish: big picture on top on a laptop, a row on a phone
//   "alone"  big picture on top on both. For a single dish, and for the best dish of a cuisine
export function Dish({ dish, look = 'row', showPlace = true, onAdd }) {
  const { name, size } = splitName(dish.name)
  return (
    <article className={`dish is-${look}`}>
      <Picture dish={dish} className="dish-picture" />
      <div className="dish-words">
        <h2 className="dish-name">
          {name} {size && <span className="size">{size}</span>}
        </h2>
        {showPlace && (
          <p className="small dish-place">
            <span>{dish.restaurant}</span>
            <span>{dish.cuisine}</span>
          </p>
        )}
        <Facts dish={dish} />
      </div>
      <div className="dish-buy">
        <p className="price">
          ₹{dish.price} {size && <span className="size">{size}</span>}
        </p>
        <button className="add-button" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
          Add
        </button>
      </div>
    </article>
  )
}

// "Up for your usual?" One line for each usual dish.
export function UsualDish({ dish, onAdd }) {
  return (
    <div className="usual">
      <div>
        <p className="usual-name">{splitName(dish.name).name}</p>
        <p className="small">
          {dish.restaurant}, {dish.minutes} min
        </p>
      </div>
      <span className="usual-price">₹{dish.price}</span>
      <button className="add-quiet" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
        Add
      </button>
    </div>
  )
}

// Pictures of dishes to ask for. A tap does not add anything: it sends the dish's name to the chat.
export function AskDishes({ dishes, onAsk }) {
  return (
    <div className="ask-dishes">
      {dishes.map((dish) => (
        <button key={dish.name} className="ask-dish" onClick={() => onAsk(dish.name)} aria-label={`Find ${dish.name}`}>
          <Picture dish={dish} isLater />
          <span className="ask-dish-name">{dish.name}</span>
          <span className="small">from ₹{dish.fromPrice}</span>
        </button>
      ))}
    </div>
  )
}

// Phones only: a line at the bottom of a page that turns to the next page.
export function NextPageLine({ label, dishes, onClick }) {
  return (
    <button className="next-page-line only-phone" onClick={onClick}>
      <span>{label}</span>
      <span className="round-pictures">
        {dishes.slice(0, 3).map((dish) => (
          <Picture key={dish.name} dish={dish} />
        ))}
        <Icon name="right" size={18} />
      </span>
    </button>
  )
}

export function Stepper({ quantity, onLess, onMore }) {
  return (
    <span className="stepper">
      <button onClick={onLess} aria-label="One less">
        <Icon name="minus" size={15} />
      </button>
      <b>{quantity}</b>
      <button onClick={onMore} aria-label="One more">
        <Icon name="plus" size={15} />
      </button>
    </span>
  )
}
