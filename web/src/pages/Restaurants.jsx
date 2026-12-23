import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import Problem from '../Problem.jsx'

export default function Restaurants() {
  const [answer, setAnswer] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', '/api/restaurants').then(setAnswer).catch(setProblem)
  }, [])

  if (problem) return <Problem problem={problem} />
  if (!answer) return <p>Loading...</p>
  return (
    <>
      <h1>Restaurants in {answer.city}</h1>
      <ul className="plain">
        {answer.restaurants.map((restaurant) => (
          <li key={restaurant.restaurant_id} className={restaurant.is_open ? '' : 'blocked'}>
            <Link to={`/restaurants/${restaurant.restaurant_id}`}>{restaurant.name}</Link>
            <br />
            {restaurant.cuisine}. Rated {restaurant.rating.toFixed(1)}.
            {!restaurant.is_open && ' Closed right now.'}
          </li>
        ))}
      </ul>
    </>
  )
}
