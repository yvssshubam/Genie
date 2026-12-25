import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { goTo } from '../navigation.js'
import { CUISINE_DISH } from '../pieces/dishPicture.js'
import Icon from '../pieces/Icon.jsx'
import { Cuisines, RestaurantCard } from '../pieces/Restaurants.jsx'
import { openingTimes } from '../times.js'
import { OfflinePage } from '../pieces/SmallPages.jsx'
import { PictureNote } from './PlainPage.jsx'
import SearchDishes, { emptyFilters } from './SearchDishes.jsx'

const ALL = 'All'

export default function Restaurants({ cart, setCart }) {
  const [answer, setAnswer] = useState(null) // { city, restaurants }
  const [problem, setProblem] = useState(null)
  const [cuisine, setCuisine] = useState(ALL)
  const [words, setWords] = useState('')
  const [isOpen, setIsOpen] = useState(false) // the other fields under the search box
  const [filters, setFilters] = useState(emptyFilters)
  const [asked, setAsked] = useState(null) // what was searched last

  useEffect(() => {
    callServer('GET', '/api/restaurants').then(setAnswer).catch(setProblem)
  }, [])

  if (problem) return <OfflinePage problem={problem} />
  if (!answer) return null
  const named = answer.restaurants.filter((one) => one.name.toLowerCase().includes(words.trim().toLowerCase()))
  const cuisines = [ALL, ...new Set(answer.restaurants.map((one) => one.cuisine))]
  const kinds = cuisines.map((name) => ({ name, dish: CUISINE_DISH[name] ?? 'Veg Thali' }))
  const shown = named.filter((one) => cuisine === ALL || one.cuisine === cuisine)

  function search(event) {
    event.preventDefault()
    setAsked({ query: words.trim(), ...filters })
  }

  function type(newWords) {
    setWords(newWords)
    if (!newWords.trim()) setAsked(null) // back to all restaurants
  }

  return (
    <>
      <div className="plain-top">
        <h1 className="plain-title">Restaurants in {answer.city}</h1>
        <form id="search" className="search" role="search" onSubmit={search}>
          <Icon name="search" size={21} />
          <input
            aria-label="Search restaurants or dishes"
            placeholder="Search restaurants or dishes"
            maxLength={100}
            value={words}
            onFocus={() => setIsOpen(true)}
            onChange={(event) => type(event.target.value)}
          />
        </form>
      </div>
      {(isOpen || asked) && (
        <SearchDishes
          key={JSON.stringify(asked)}
          asked={asked}
          filters={filters}
          setFilters={setFilters}
          cart={cart}
          setCart={setCart}
          onClose={() => {
            setAsked(null)
            setFilters(emptyFilters)
            setWords('')
            setIsOpen(false)
          }}
        />
      )}
      {!asked && (
        <>
          <Cuisines cuisines={kinds} current={cuisine} onPick={setCuisine} />
          {shown.length === 0 && <p>No restaurant has this name. Press Enter to search the dishes.</p>}
          <div className="restaurants">
            {shown.map((one) => (
              <RestaurantCard
                key={one.restaurant_id}
                restaurant={{
                  name: one.name,
                  cuisine: one.cuisine,
                  rating: one.rating,
                  isOpen: one.is_open,
                  ...openingTimes(one.open_hours),
                  pictures: one.pictures.length > 0 ? one.pictures : [CUISINE_DISH[one.cuisine] ?? 'Veg Thali'],
                }}
                onOpen={() => goTo(`/restaurants/${one.restaurant_id}`)}
              />
            ))}
          </div>
        </>
      )}
      <PictureNote />
    </>
  )
}
