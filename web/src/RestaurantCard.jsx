import { CUISINE_DISH, dishPicture, hidePicture } from './dishPicture.js'
import { Rating } from './DishFacts.jsx'
import Link from './Link.jsx'

export default function RestaurantCard({ restaurant }) {
  const { restaurant_id: id, name, cuisine, rating, is_open: isOpen, picture_dish: dish } = restaurant
  return (
    <Link className={isOpen ? 'restaurant' : 'restaurant is-closed'} to={`/restaurants/${id}`}>
      <span className="restaurant-picture">
        <img src={dishPicture(dish ?? CUISINE_DISH[cuisine] ?? '')} alt="" onError={hidePicture} />
        {!isOpen && <span className="closed-tag">Closed right now</span>}
      </span>
      <span className="restaurant-line">
        <b>{name}</b>
        <Rating value={rating.toFixed(1)} of="Restaurant" />
      </span>
      <span className="small">{cuisine}</span>
    </Link>
  )
}
