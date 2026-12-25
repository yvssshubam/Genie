import DishFacts from '../DishFacts.jsx'
import { dishPicture, hidePicture } from '../dishPicture.js'
import { useIsWide } from '../useIsWide.js'

// The dishes that Genie offers. The number stays, because "the second one" is an answer too.
export default function DishCards({ dishes }) {
  // Three pictures side by side need more room than the laptop layout has at its smallest.
  const Card = useIsWide(1100) ? WideCard : PhoneCard
  return (
    <div className="picks">
      {dishes.map((dish) => (
        <Card key={dish.number} dish={dish} />
      ))}
    </div>
  )
}

function WideCard({ dish }) {
  return (
    <article className="pick">
      <img src={dishPicture(dish.name)} alt="" onError={hidePicture} />
      <Words dish={dish} />
      <div className="pick-end">
        <span className="price">₹{dish.price}</span>
      </div>
    </article>
  )
}

function PhoneCard({ dish }) {
  return (
    <article className="dish">
      <div className="dish-body">
        <Words dish={dish} />
        <p className="price">₹{dish.price}</p>
      </div>
      <div className="dish-side">
        <img src={dishPicture(dish.name)} alt="" onError={hidePicture} />
      </div>
    </article>
  )
}

function Words({ dish }) {
  return (
    <>
      <h2 className="dish-name">
        {dish.number}. {dish.name}
      </h2>
      <p className="small">
        {dish.place}, {dish.cuisine}, rated&nbsp;{dish.placeRating}
      </p>
      <DishFacts
        rating={dish.rating}
        minutes={dish.minutes}
        spice={dish.spice}
        hasEgg={dish.hasEgg}
      />
      {dish.reason && <p className="small">{dish.reason}</p>}
    </>
  )
}
