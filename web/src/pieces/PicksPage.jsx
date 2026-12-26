import { Facts } from './Dishes.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'
import { splitName } from './splitName.js'

// The second page: up to three dishes picked for this person and this time of day.
// title, reason and note come from the server, because the server picks the dishes.
export default function PicksPage({ title, reason, note, dishes, onAdd }) {
  return (
    <div className="picks">
      <h2>{title}</h2>
      <p className="picks-reason">{reason}</p>
      {dishes.map((dish) => (
        <article key={dish.name + dish.restaurant} className="picked-dish">
          <img src={dishPicture(dish.name)} onError={hidePicture} alt="" />
          <div className="picked-words">
            <h3>{splitName(dish.name).name}</h3>
            <p className="small">
              {dish.restaurant}, {dish.cuisine}
            </p>
            <Facts dish={dish} />
          </div>
          <div className="picked-buy">
            <span className="usual-price">₹{dish.price}</span>
            <button className="add-quiet" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
              Add
            </button>
          </div>
        </article>
      ))}
      {note && <p className="picks-note">{note}</p>}
    </div>
  )
}
