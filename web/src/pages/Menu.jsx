import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import DishFacts, { Rating } from '../DishFacts.jsx'
import { CUISINE_DISH, dishPicture, hidePicture } from '../dishPicture.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import PictureNote from '../PictureNote.jsx'

export default function Menu({ restaurantId, cart }) {
  const [menu, setMenu] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`)
      .then(setMenu)
      .catch(setProblem)
  }, [restaurantId])

  if (problem) return <LoadProblem problem={problem} />
  if (!menu) return <Loading />
  const { restaurant } = menu
  return (
    <div className="stack">
      <div className={restaurant.is_open ? 'menu-top' : 'menu-top is-closed'}>
        <div className="menu-pictures">
          {topPictures(menu).map((picture) => (
            <img key={picture} src={picture} alt="" onError={hidePicture} />
          ))}
        </div>
        <Link className="back-button" to="/restaurants" aria-label="All restaurants">
          <Icon name="back" size={21} />
        </Link>
      </div>
      <div>
        <h1 className="page-title">{restaurant.name}</h1>
        <p className="facts">
          <Rating value={restaurant.rating.toFixed(1)} of="Restaurant" />
          <span>
            {restaurant.cuisine}, {restaurant.city}
          </span>
          {restaurant.open_hours && <span>Open {restaurant.open_hours.replace('-', ' to ')}</span>}
        </p>
      </div>
      {!restaurant.is_open && <p className="problem">This restaurant is closed right now.</p>}
      {menu.city_note && <p className="problem">{menu.city_note}</p>}

      <section>
        <h2 className="section-title">You can order</h2>
        {menu.allergy_note && (
          <p className="allergy-line">
            <Icon name="shield" size={19} />
            <span>{menu.allergy_note}</span>
          </p>
        )}
        {menu.dishes.length === 0 && <p>Nothing here right now.</p>}
        <div className="menu-dishes">
          {menu.dishes.map((dish) => (
            <Dish key={dish.dish_id} dish={dish} />
          ))}
        </div>
      </section>

      {menu.blocked_dishes.length > 0 && (
        <section>
          <h2 className="section-title">You can&apos;t order</h2>
          <div className="menu-dishes">
            {menu.blocked_dishes.map((dish) => (
              <Dish key={dish.dish_id} dish={dish} />
            ))}
          </div>
        </section>
      )}
      <PictureNote />
      {cart?.items.length > 0 && (
        <Link className="cart-bar" to="/cart">
          <span>
            {cart.item_count} {cart.item_count === 1 ? 'dish' : 'dishes'}, ₹{cart.total}
          </span>
          <span className="cart-bar-end">
            View cart
            <Icon name="right" size={18} />
          </span>
        </Link>
      )}
    </div>
  )
}

// Up to three different pictures: the best rated dishes that this person can order.
function topPictures({ dishes, restaurant }) {
  const best = dishes.toSorted((one, other) => other.rating - one.rating)
  const pictures = [...new Set(best.map((dish) => dishPicture(dish.name)))].slice(0, 3)
  return pictures.length ? pictures : [dishPicture(CUISINE_DISH[restaurant.cuisine] ?? '')]
}

// A blocked dish has reasons, written by the server. A dish that can be ordered has none.
// `fact` is the short form of a reason, such as "has peanut".
function Dish({ dish }) {
  const fact = dish.reasons?.find((reason) => reason.fact)?.fact
  return (
    <article className={dish.reasons ? 'dish is-blocked' : 'dish'}>
      <div className="dish-body">
        <h3 className="dish-name">{dish.name}</h3>
        <DishFacts
          rating={dish.rating.toFixed(1)}
          minutes={dish.eta_minutes}
          spice={dish.spice_level}
        />
        <p className="price">₹{dish.price}</p>
        {dish.reasons?.map((reason) => (
          <p key={reason.code + reason.message} className="small">
            {reason.message}
          </p>
        ))}
      </div>
      <div className="dish-side">
        <img src={dishPicture(dish.name)} alt="" loading="lazy" onError={hidePicture} />
        {fact && <span className="blocked">{fact[0].toUpperCase() + fact.slice(1)}</span>}
      </div>
    </article>
  )
}
