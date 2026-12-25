import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import { useForm } from '../cover/useForm.js'
import { Problem } from './PlainPage.jsx'

// The hidden admin page: no other page links to it. The server decides who may see it, and answers
// everybody else as if it didn't exist.
export default function Admin() {
  const [page, setPage] = useState(null) // { flags, sold_out }
  const [loadProblem, setLoadProblem] = useState(null)
  const [words, setWords] = useState('')
  const [found, setFound] = useState(null) // the dishes of the last search
  const search = async () => {
    const answer = await callServer('GET', `/api/admin/dishes?name=${encodeURIComponent(words.trim())}`)
    setFound(answer.dishes)
  }
  const form = useForm(search)

  useEffect(() => {
    callServer('GET', '/api/admin').then(setPage).catch(setLoadProblem)
  }, [])

  const change = (dish) =>
    form.run(async () => {
      const available = !dish.available
      setPage(await callServer('POST', '/api/admin/dish', { dish_id: dish.dish_id, available }))
      setFound((old) => old?.map((one) => (one.dish_id === dish.dish_id ? { ...one, available } : one)))
    })
  const lines = (dishes) =>
    dishes.map((dish) => <DishLine key={dish.dish_id} dish={dish} busy={form.busy} onChange={() => change(dish)} />)

  if (loadProblem) return <h1 className="plain-title">{loadProblem.message}</h1>
  if (!page) return null
  return (
    <div className="plain-form">
      <h1 className="plain-title">Admin</h1>
      <Problem problem={form.problem} />
      <section className="plain-form plain-section">
        <h2>Sold out now</h2>
        <p className="small">Nobody can order these, also not through Claude or a test.</p>
        {page.sold_out.length === 0 ? <p>Every dish is available.</p> : lines(page.sold_out)}
      </section>
      <form className="plain-form plain-section" onSubmit={form.onSubmit}>
        <h2>Find a dish</h2>
        <label className="field">
          Name or id
          <input
            placeholder="Masala Dosa, or D0001"
            maxLength={100}
            required
            value={words}
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <button className="main-button" disabled={form.busy}>
          Search
        </button>
        {found?.length === 0 && <p>No dish has this name.</p>}
        {found && lines(found)}
      </form>
      <section className="plain-form plain-section">
        <h2>Messages that were not about food</h2>
        <p className="small">
          The last 30 days. Declined: the whole message. Cut: a part of it. Replaced: a sentence of the AI.
        </p>
        {page.flags.length === 0 && <p>None.</p>}
        {page.flags.map((flag) => (
          <p key={`${flag.day} ${flag.category} ${flag.action}`} className="blocked-line">
            <span>
              {flag.day}: {flag.category}, {flag.action}
            </span>
            <b>{flag.count}</b>
          </p>
        ))}
      </section>
    </div>
  )
}

function DishLine({ dish, busy, onChange }) {
  return (
    <p className="blocked-line">
      <span>
        <b>{dish.name}</b>, ₹{dish.price}
        <br />
        <span className="small">
          {dish.restaurant}, {dish.city}, {dish.dish_id}
        </span>
      </span>
      <button type="button" className="add-quiet" disabled={busy} onClick={onChange}>
        {dish.available ? 'Mark as sold out' : 'Back on the menu'}
      </button>
    </p>
  )
}
