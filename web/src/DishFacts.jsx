import Icon from './Icon.jsx'

// The small line under a dish's name: rating, time and spice.
export default function DishFacts({ rating, minutes, spice, hasEgg = false }) {
  return (
    <p className="facts">
      {rating && <Rating value={rating} of="Dish" />}
      <span>about {minutes} min</span>
      <span className="spice">
        <Icon name="chilli" size={13} />
        Spice {spice}
      </span>
      {hasEgg && <span>Contains egg</span>}
    </p>
  )
}

export function Rating({ value, of }) {
  return (
    <span className="rating">
      <Icon name="star" size={14} />
      <span className="sr-only">{of} rated </span>
      {value}
    </span>
  )
}
