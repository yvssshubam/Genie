import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import BottomTabs from '../BottomTabs.jsx'
import { chatAllergyLine } from '../cartWords.js'
import { CUISINE_DISH, dishPicture } from '../dishPicture.js'
import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import PictureNote from '../PictureNote.jsx'
import RestaurantCard from '../RestaurantCard.jsx'
import { rulesInWords } from '../rules.js'
import TopBar, { Place } from '../TopBar.jsx'
import AskBox from './AskBox.jsx'

const TILES = {
  Mild: '/dishes/tile-mild.webp',
  Spicy: '/dishes/tile-spicy.webp',
  Sweet: '/dishes/tile-sweet.webp',
  'Anything is fine': '/dishes/tile-any.webp',
}
const HOW_MANY_RESTAURANTS = 4
const LONGEST_NAME = 14 // a longer one would push the line with the food rules onto the food

// Genie's first screen. `offered` holds the words of the pictures: the server leaves out
// what this person can't order. A tap sends the word, like any other button of Genie.
// `children`: a problem, the budget, the way back to an open chat, and the search form when no AI
// can answer.
export default function GenieHome({ user, choices, cart, offered, busy, onAsk, onTap, children }) {
  const cartCount = cart?.item_count ?? 0
  const greeted = user.name.length <= LONGEST_NAME ? `, ${user.name}` : ''
  const tiles = Object.keys(TILES).filter((label) => offered.includes(label))
  const cuisines = Object.keys(CUISINE_DISH).filter((label) => offered.includes(label))
  const rules = [rulesInWords(user.profile, choices), ...(cart?.avoid_allergens ?? []).map(chatAllergyLine)]
  return (
    <>
      <TopBar user={user} cartCount={cartCount} />
      <main>
        <section className="home-top on-photo">
          <picture>
            <source media="(min-width: 820px)" srcSet="/dishes/hero-wide.webp" />
            <img src="/dishes/hero-tall.webp" alt="" />
          </picture>
          <div className="home-top-in">
            <div className="phone-row">
              <Place profile={user.profile} />
              <Link to="/">
                <img src="/twiggy-leaf-mango.svg" alt="Twiggy" height="28" />
              </Link>
            </div>
            <h1 className="hero-title">What do you feel like{greeted}?</h1>
            <AskBox placeholder="Something spicy under 300" busy={busy} onSend={onAsk} />
            <p className="rules-line">
              <Icon name="shield" size={17} />
              {rules.join('. ')}
            </p>
          </div>
        </section>
        <div className="wrap">
          <div className="home-notes">
            <p className="small">
              Say what you feel like: &quot;something spicy under 300&quot;, or name a dish. Please
              don&apos;t share personal details in the chat.
            </p>
            {children}
          </div>
          {tiles.length > 0 && (
            <section className="tiles" aria-label="Quick wishes">
              {tiles.map((label) => (
                <button key={label} type="button" className="tile" disabled={busy} onClick={() => onTap(label)}>
                  <img src={TILES[label]} alt="" />
                  <span>{label}</span>
                </button>
              ))}
            </section>
          )}
          {cuisines.length > 0 && (
            <section>
              <h2 className="section-title">Cuisines</h2>
              <div className="cuisines">
                {cuisines.map((label) => (
                  <button key={label} type="button" className="cuisine" disabled={busy} onClick={() => onTap(label)}>
                    <img src={dishPicture(CUISINE_DISH[label])} alt="" />
                    {label}
                  </button>
                ))}
              </div>
            </section>
          )}
          <TopRestaurants city={user.profile.city} />
          <PictureNote />
        </div>
      </main>
      <BottomTabs cartCount={cartCount} />
    </>
  )
}

function TopRestaurants({ city }) {
  const [restaurants, setRestaurants] = useState([])

  useEffect(() => {
    // The server sends the open ones first, the best rated of them on top. This list is an extra:
    // without it the page still works, so a problem here shows nothing.
    callServer('GET', '/api/restaurants')
      .then((answer) => setRestaurants(answer.restaurants.filter((one) => one.is_open)))
      .catch(() => {})
  }, [])

  if (restaurants.length === 0) return null
  return (
    <section>
      <h2 className="section-title">Top rated in {city}</h2>
      <div className="restaurants">
        {restaurants.slice(0, HOW_MANY_RESTAURANTS).map((one) => (
          <RestaurantCard key={one.restaurant_id} restaurant={one} />
        ))}
      </div>
    </section>
  )
}
