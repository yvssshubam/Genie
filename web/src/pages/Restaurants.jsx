import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import SearchForm from '../chat/SearchForm.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import PictureNote from '../PictureNote.jsx'
import RestaurantCard from '../RestaurantCard.jsx'

const ALL = 'All'

export default function Restaurants({ setCart }) {
  const [answer, setAnswer] = useState(null)
  const [problem, setProblem] = useState(null)
  const [cuisine, setCuisine] = useState(ALL)

  useEffect(() => {
    callServer('GET', '/api/restaurants').then(setAnswer).catch(setProblem)
  }, [])

  if (problem) return <LoadProblem problem={problem} />
  if (!answer) return <Loading />
  const cuisines = [ALL, ...new Set(answer.restaurants.map((one) => one.cuisine))]
  const shown = answer.restaurants.filter((one) => cuisine === ALL || one.cuisine === cuisine)
  return (
    <div className="stack">
      <h1 className="page-title">Restaurants in {answer.city}</h1>
      <SearchForm onCart={setCart} />
      <div className="chips chips-slide" role="group" aria-label="Cuisines">
        {cuisines.map((name) => (
          <button
            key={name}
            type="button"
            className="chip"
            aria-pressed={name === cuisine}
            onClick={() => setCuisine(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="restaurants">
        {shown.map((restaurant) => (
          <RestaurantCard key={restaurant.restaurant_id} restaurant={restaurant} />
        ))}
      </div>
      <PictureNote />
    </div>
  )
}
