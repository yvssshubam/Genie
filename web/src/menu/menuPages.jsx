// The two pages of the open menu, for each thing it can show. All of them go into <OpenMenu>.
import { Dish } from '../pieces/Dishes.jsx'
import { EmptyOrder, Note, TryPage, WelcomePage } from '../pieces/MenuPages.jsx'

// "Usual" only after two orders. Never "popular": we don't know what others order.
const USUAL_LINES = { usual: 'Up for your usual?', last_time: 'Last time you had this. Again?' }

const PICTURE_ONLY = [{ name: 'Veg Thali' }] // when no dish fits, the page still needs a picture

const toAskFor = (dishes) => dishes.map(({ name, from_price }) => ({ name, fromPrice: from_price }))

// A dish from the server, as the pieces want it.
export function dishForThePage(dish, restaurant = dish.restaurant) {
  return {
    id: dish.dish_id,
    name: dish.name,
    restaurant: restaurant.name,
    cuisine: restaurant.cuisine,
    price: dish.price,
    rating: dish.rating,
    minutes: dish.eta_minutes,
    spice: dish.spice_level,
  }
}

// Nothing within the budget, but there is more behind the bookmarks.
function LookAround() {
  return (
    <div className="empty-order">
      <h1 className="page-title">Take a look around</h1>
      <p>Open a bookmark on the side, or tell me what you feel like.</p>
    </div>
  )
}

function NothingFits() {
  return (
    <div className="empty-order">
      <h1 className="page-title">Nothing fits right now</h1>
      <p>No open restaurant here has a dish for your food rules.</p>
    </div>
  )
}

export function firstPages({ first, name, foodRules, address, onAdd, onAsk, onNext, onChangeRules }) {
  const dishes = toAskFor(first.dishes)
  const { usuals } = first
  const isKnown = Boolean(usuals)
  return {
    left: (
      <WelcomePage
        name={name}
        usuals={(usuals?.dishes ?? []).map((dish) => dishForThePage(dish))}
        usualLine={usuals && (usuals.message ?? USUAL_LINES[usuals.kind])}
        usualNote={usuals?.allergy_note}
        foodRules={foodRules}
        address={address}
        tryDishes={dishes.length > 0 ? dishes : PICTURE_ONLY}
        onAdd={onAdd}
        onChangeRules={onChangeRules}
        onNext={onNext}
      />
    ),
    right:
      dishes.length > 0 ? (
        <TryPage
          title={isKnown ? 'Or try something new' : 'Try one of these'}
          phoneTitle={isKnown ? 'Something new' : undefined}
          dishes={dishes}
          onAsk={onAsk}
        />
      ) : first.cuisines.length > 0 ? (
        <LookAround />
      ) : (
        <NothingFits />
      ),
  }
}

export function dishPages({ answer, onAdd }) {
  const [best, ...others] = answer.dishes
  const note = answer.notes.map((text, index) => (
    <span key={index} className="note-line">
      {text}
    </span>
  ))
  if (others.length === 0) {
    return {
      isTogether: true,
      left: <Dish look="alone" dish={best} onAdd={onAdd} />,
      right: <Note>{note}</Note>,
    }
  }
  return {
    isTogether: true,
    left: (
      <>
        <Dish look="lead" dish={best} onAdd={onAdd} />
        <Note className="only-laptop">{note}</Note>
      </>
    ),
    right: (
      <>
        {others.map((dish) => (
          <Dish key={dish.id} dish={dish} onAdd={onAdd} />
        ))}
        <Note className="only-phone">{note}</Note>
      </>
    ),
  }
}

export function cuisinePages({ name, page, onAdd, onAsk }) {
  if (!page) return { isTogether: true, left: null, right: null } // it comes in a moment
  if (!page.best) return { isTogether: true, left: <NothingFits />, right: null }
  return {
    isTogether: true,
    left: (
      <>
        <Dish look="alone" dish={dishForThePage(page.best)} onAdd={onAdd} />
        {page.note && <Note>{page.note}</Note>}
      </>
    ),
    right: page.dishes.length > 0 && <TryPage title={name} dishes={toAskFor(page.dishes)} onAsk={onAsk} />,
  }
}

export function emptyCartPages({ first, onAsk, allergies }) {
  return {
    isTogether: true,
    left: <EmptyOrder>{allergies}</EmptyOrder>,
    right: first.dishes.length > 0 && (
      <TryPage title="Try one of these" dishes={toAskFor(first.dishes)} onAsk={onAsk} />
    ),
  }
}
