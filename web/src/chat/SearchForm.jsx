import { useState } from 'react'
import { callServer } from '../api.js'
import DishFacts from '../DishFacts.jsx'
import { dishPicture, hidePicture } from '../dishPicture.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import Problem from '../Problem.jsx'

// On the restaurants page, and in the chat when no AI can answer now. The server uses the saved diet
// and allergies by itself.
export default function SearchForm({ title, onCart }) {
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
    <section className="search" aria-label="Search without Genie">
      {title && <h2 className="section-title">{title}</h2>}
      <p className="small">
        <Link to="/food-rules">Your diet and allergies</Link> are always used.
      </p>
      <form className="search-form" onSubmit={search}>
        <div className="ask">
          <Icon name="search" size={20} />
          <input
            name="query"
            aria-label="Dish"
            placeholder="Search a dish"
            maxLength={100}
            value={filters.query}
            onChange={change}
          />
          <button className="send" aria-label="Search">
            <Icon name="right" size={20} />
          </button>
        </div>
        <div className="search-row">
          <label className="field">
            Spice
            <select name="spice" value={filters.spice} onChange={change}>
              <option value="">Any</option>
              <option value="mild">Mild</option>
              <option value="spicy">Spicy</option>
            </select>
          </label>
          <label className="field">
            Highest price (₹)
            <input name="max_price" type="number" min="1" value={filters.max_price} onChange={change} />
          </label>
          <label className="field">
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
        </div>
      </form>
      <Problem problem={problem} />
      {problem?.code === 'CART_RESTAURANT_CONFLICT' && (
        <button type="button" className="btn-second" onClick={() => add(problem.dish, true)}>
          Clear it and add this dish
        </button>
      )}
      <p role="status">{added && `${added} is in your cart.`}</p>
      {answer?.picks_note && <p className="reply">{answer.picks_note}</p>}
      {answer?.no_match && <p className="reply">{answer.no_match.message}</p>}
      <div>
        {dishes.map((dish) => (
          <article key={dish.dish_id} className="dish">
            <div className="dish-body">
              <h3 className="dish-name">{dish.name}</h3>
              <p className="small">{dish.restaurant.name}</p>
              <DishFacts minutes={dish.eta_minutes} spice={dish.spice_level} />
              <p className="price">₹{dish.price}</p>
            </div>
            <div className="dish-side">
              <img src={dishPicture(dish.name)} alt="" onError={hidePicture} />
              <button type="button" className="btn-add" onClick={() => add(dish, false)}>
                Add to cart
              </button>
            </div>
          </article>
        ))}
      </div>
      {dishes.length > 0 && answer.allergy_note && (
        <p className="allergy-line">
          <Icon name="shield" size={19} />
          <span>{answer.allergy_note}</span>
        </p>
      )}
    </section>
  )
}
