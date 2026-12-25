import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { dishForThePage } from '../menu/menuPages.jsx'
import { Dish } from '../pieces/Dishes.jsx'
import { Field } from '../pieces/FoodRules.jsx'
import { Problem } from './PlainPage.jsx'
import { useAdd } from './useAdd.jsx'

export const emptyFilters = { spice: '', max_price: '', max_eta_minutes: '' }

// "Search yourself": the fields under the search box, and the dishes found. No AI is involved, so it
// also works when the free AI is used up. The server uses the food rules by itself.
export default function SearchDishes({ asked, filters, setFilters, cart, setCart, onClose }) {
  const [answer, setAnswer] = useState(null)
  const [problem, setProblem] = useState(null)
  const adding = useAdd({ cart, setCart })

  useEffect(() => {
    if (!asked) return
    const filled = Object.entries(asked).filter(([, value]) => value !== '')
    callServer('GET', `/api/search?${new URLSearchParams(filled)}`).then(setAnswer).catch(setProblem)
  }, [asked])

  const change = (part) => setFilters({ ...filters, ...part })
  const dishes = [...(answer?.picks ?? []), ...(answer?.no_match?.alternatives ?? [])]
  return (
    <section className="search-more" aria-label="Search dishes">
      {/* `form` puts these fields into the form of the search box above. */}
      <div className="search-fields">
        <label className="field">
          Spice
          <select form="search" value={filters.spice} onChange={(event) => change({ spice: event.target.value })}>
            <option value="">Any</option>
            <option value="mild">Mild</option>
            <option value="spicy">Spicy</option>
          </select>
        </label>
        <Field
          label="Highest price, ₹"
          form="search"
          type="number"
          min="1"
          value={filters.max_price}
          onChange={(max_price) => change({ max_price })}
        />
        <Field
          label="Longest time, min"
          form="search"
          type="number"
          min="1"
          max="1000"
          value={filters.max_eta_minutes}
          onChange={(max_eta_minutes) => change({ max_eta_minutes })}
        />
        <button form="search" className="main-button">
          Search dishes
        </button>
        <button type="button" className="second-button" onClick={onClose}>
          Close
        </button>
      </div>
      <Problem problem={problem ?? adding.problem} />
      {answer?.no_match && <p>{answer.no_match.message}</p>}
      {answer?.picks_note && <p>{answer.picks_note}</p>}
      {dishes.length > 0 && (
        <div className="found-dishes">
          {dishes.map((dish) => (
            <Dish key={dish.dish_id} dish={dishForThePage(dish)} onAdd={(one) => adding.add(one)} />
          ))}
        </div>
      )}
      {dishes.length > 0 && answer.allergy_note && <p className="small">{answer.allergy_note}</p>}
      {adding.question}
    </section>
  )
}
