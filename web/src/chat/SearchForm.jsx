import { useState } from 'react'
import { callServer } from '../api.js'
import Link from '../Link.jsx'
import Problem from '../Problem.jsx'

// For when no AI can answer now. The server uses the saved diet and allergies by itself.
export default function SearchForm({ onCart }) {
  const [filters, setFilters] = useState({ query: '', spice: '', max_price: '', max_eta_minutes: '' })
  const [answer, setAnswer] = useState(null)
  const [problem, setProblem] = useState(null)
  const [added, setAdded] = useState(null) // the name of the dish that was just added

  function change(event) {
    setFilters({ ...filters, [event.target.name]: event.target.value })
  }

  async function search(event) {
    event.preventDefault()
    setProblem(null)
    setAdded(null)
    const filled = Object.entries(filters).filter(([, value]) => value !== '')
    try {
      setAnswer(await callServer('GET', `/api/search?${new URLSearchParams(filled)}`))
    } catch (error) {
      setProblem(error)
    }
  }

  async function add(dish, replaceCart) {
    setProblem(null)
    setAdded(null)
    try {
      const body = { dish_id: dish.dish_id, replace_cart: replaceCart }
      onCart(await callServer('POST', '/api/cart/add', body))
      setAdded(dish.name)
    } catch (error) {
      setProblem({ ...error, dish })
    }
  }

  const dishes = [...(answer?.picks ?? []), ...(answer?.no_match?.alternatives ?? [])]

  return (
    <section aria-label="Search without Genie">
      <h2>Search yourself</h2>
      <p>
        <Link to="/food-rules">Your diet and allergies</Link> are always used.
      </p>
      <form onSubmit={search}>
        <label>
          Dish
          <input name="query" maxLength={100} value={filters.query} onChange={change} />
        </label>
        <label>
          Spice
          <select name="spice" value={filters.spice} onChange={change}>
            <option value="">Any</option>
            <option value="mild">Mild</option>
            <option value="spicy">Spicy</option>
          </select>
        </label>
        <label>
          Highest price (₹)
          <input name="max_price" type="number" min="1" value={filters.max_price} onChange={change} />
        </label>
        <label>
          Longest time (minutes)
          <input
            name="max_eta_minutes"
            type="number"
            min="1"
            max="1000"
            value={filters.max_eta_minutes}
            onChange={change}
          />
        </label>
        <button>Search</button>
      </form>
      <Problem problem={problem} />
      {problem?.code === 'CART_RESTAURANT_CONFLICT' && (
        <button type="button" onClick={() => add(problem.dish, true)}>
          Clear it and add this dish
        </button>
      )}
      <p role="status">{added && `${added} is in your cart.`}</p>
      {answer?.picks_note && <p>{answer.picks_note}</p>}
      {answer?.no_match && <p>{answer.no_match.message}</p>}
      <ul className="plain">
        {dishes.map((dish) => (
          <li key={dish.dish_id}>
            <strong>
              {dish.name}, ₹{dish.price}
            </strong>
            <br />
            {dish.restaurant.name}, Spice {dish.spice_level}, about {dish.eta_minutes} min.{' '}
            <button type="button" onClick={() => add(dish, false)}>
              Add to cart
            </button>
          </li>
        ))}
      </ul>
      {dishes.length > 0 && answer.allergy_note && <p>{answer.allergy_note}</p>}
    </section>
  )
}
