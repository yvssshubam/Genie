import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { dishForThePage } from '../menu/menuPages.jsx'
import { goTo } from '../navigation.js'
import { CUISINE_DISH } from '../pieces/dishPicture.js'
import { MenuDish, RestaurantTop } from '../pieces/Restaurants.jsx'
import { splitName } from '../pieces/splitName.js'
import { openingTimes } from '../times.js'
import { OfflinePage } from '../pieces/SmallPages.jsx'
import { PictureNote, Problem } from './PlainPage.jsx'
import { useAdd } from './useAdd.jsx'

// One restaurant with its whole menu. Dishes that don't fit are there too, with the reason.
export default function Restaurant({ restaurantId, cart, setCart }) {
  const [menu, setMenu] = useState(null)
  const [problem, setProblem] = useState(null)
  const adding = useAdd({ cart, setCart })

  useEffect(() => {
    callServer('GET', `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`)
      .then(setMenu)
      .catch(setProblem)
  }, [restaurantId])

  if (problem) return <OfflinePage problem={problem} />
  if (!menu) return null
  const { restaurant } = menu
  return (
    <>
      <RestaurantTop
        restaurant={{
          name: restaurant.name,
          rating: restaurant.rating,
          cuisine: restaurant.cuisine,
          ...openingTimes(restaurant.open_hours),
          pictures: picturesOf(menu),
        }}
        allergyLine={blockedLine(menu.allergy_note)}
        onBack={() => goTo('/restaurants')}
      />
      {!restaurant.is_open && <p className="warning">This restaurant is closed right now.</p>}
      {menu.city_note && <p className="warning">{menu.city_note}</p>}
      <Problem problem={adding.problem} />
      <div className="restaurant-dishes">
        {menu.dishes.map((one) => {
          const dish = dishForThePage(one, restaurant)
          const quantity = adding.quantityOf(dish)
          return (
            <MenuDish
              key={dish.id}
              dish={dish}
              quantity={quantity}
              onAdd={() => adding.add(dish)}
              onLess={() => adding.setQuantity(dish, quantity - 1)}
              onMore={() => adding.setQuantity(dish, quantity + 1)}
            />
          )
        })}
        {menu.blocked_dishes.map((one) => (
          <MenuDish key={one.dish_id} dish={dishForThePage(one, restaurant)} blockedText={whyBlocked(one.reasons[0])} />
        ))}
      </div>
      <PictureNote />
      {adding.question}
    </>
  )
}

// This page also shows the dishes with the allergen, so "No listed peanut." would be wrong here.
const blockedLine = (note) => note?.replace(/^No listed (.+?)\./, 'Dishes with listed $1 are blocked.')

// Up to three different dishes that this person can order, the best rated first.
function picturesOf({ dishes, restaurant }) {
  const best = dishes.toSorted((one, other) => other.rating - one.rating)
  const names = [...new Set(best.map((dish) => splitName(dish.name).name))].slice(0, 3)
  return names.length > 0 ? names : [CUISINE_DISH[restaurant.cuisine] ?? 'Veg Thali']
}

// The server's reason in two or three words: "has peanut" becomes "Has listed peanut".
const SHORT = { RESTAURANT_CLOSED: 'Closed now', DISH_UNAVAILABLE: 'Not available' }

function whyBlocked({ code, fact }) {
  if (SHORT[code]) return SHORT[code]
  if (!fact) return 'Doesn’t fit you'
  const words = code === 'ALLERGEN_LISTED' ? fact.replace(/^has /, 'has listed ') : fact
  return words[0].toUpperCase() + words.slice(1)
}
