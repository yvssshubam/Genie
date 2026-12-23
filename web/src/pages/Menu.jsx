import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import Problem from '../Problem.jsx'

export default function Menu({ restaurantId }) {
  const [menu, setMenu] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`)
      .then(setMenu)
      .catch(setProblem)
  }, [restaurantId])

  if (problem) return <Problem problem={problem} />
  if (!menu) return <p>Loading...</p>
  const { restaurant } = menu
  return (
    <>
      <p>
        <Link to="/restaurants">All restaurants</Link>
      </p>
      <h1>{restaurant.name}</h1>
      <p>{restaurant.summary}.</p>
      {!restaurant.is_open && <p className="problem">This restaurant is closed right now.</p>}
      {menu.delivery_note && <p className="problem">{menu.delivery_note}</p>}

      <h2>You can order</h2>
      {menu.allergy_note && <p>{menu.allergy_note}</p>}
      {menu.dishes.length === 0 && <p>Nothing here right now.</p>}
      <ul className="plain">
        {menu.dishes.map((dish) => (
          <Dish key={dish.dish_id} dish={dish} />
        ))}
      </ul>

      {menu.blocked_dishes.length > 0 && (
        <>
          <h2>You can&apos;t order</h2>
          <ul className="plain">
            {menu.blocked_dishes.map((dish) => (
              <Dish key={dish.dish_id} dish={dish} />
            ))}
          </ul>
        </>
      )}
    </>
  )
}

// A blocked dish has reasons, written by the server. A dish that can be ordered has none.
function Dish({ dish }) {
  return (
    <li className={dish.reasons ? 'blocked' : ''}>
      <strong>
        {dish.name}, ₹{dish.price}
      </strong>
      <br />
      Spice {dish.spice_level}/5
      {dish.eta_minutes !== null && `, about ${dish.eta_minutes} min`}. Dish rated{' '}
      {dish.rating.toFixed(1)}.
      {dish.reasons?.map((reason) => (
        <span key={reason.code + reason.message} className="reason">
          {reason.message}
        </span>
      ))}
    </li>
  )
}
