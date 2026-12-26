import Icon from './Icon.jsx'
import { NextPageLine } from './Dishes.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'
import { splitName } from './splitName.js'

// One dish the person has ordered before.
function OrderedDish({ dish, onAdd }) {
  return (
    <div className="usual">
      <img className="usual-picture" src={dishPicture(dish.name)} onError={hidePicture} alt="" />
      <div>
        <p className="usual-name">{splitName(dish.name).name}</p>
        <p className="small">{dish.restaurant}</p>
      </div>
      <div className="usual-cost">
        <p className="usual-price">₹{dish.price}</p>
        <p className="small">{dish.minutes} min</p>
      </div>
      <button className="add-quiet" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
        Add
      </button>
    </div>
  )
}

// The first page after log in.
// usuals         at most 2 dishes, delivered 2 or more times
// orderAgain     at most 2 dishes, delivered once
// hasMoreOrders  true when there are ordered dishes that this page doesn't show
// picks          the dishes and the title of the second page. Phones show them in the line at the bottom
// Someone without past orders sees their food rules and address.
export default function HomePage({ name, usuals, orderAgain, hasMoreOrders, foodRules, address, picks, onAdd, onSeeAll, onChangeRules, onNext }) {
  const ordered = [...usuals, ...orderAgain]
  const isKnown = ordered.length > 0
  // a new person sees the second pick here, because the first one is on the page beside it
  const bigPicture = ordered[0] || picks.dishes[1] || picks.dishes[0]
  return (
    <div className="welcome home">
      {bigPicture && <img className="welcome-picture" src={dishPicture(bigPicture.name)} onError={hidePicture} alt="" />}
      <div className="welcome-words">
        <h1>
          {isKnown ? 'Welcome back' : 'Welcome'}, {name}
        </h1>
        {usuals.length > 0 && (
          <section className="home-part">
            <h2>Up for your usual?</h2>
            {usuals.map((dish) => (
              <OrderedDish key={dish.name + dish.restaurant} dish={dish} onAdd={onAdd} />
            ))}
          </section>
        )}
        {orderAgain.length > 0 && (
          <section className="home-part">
            <h2>{usuals.length > 0 ? 'Or something you had before?' : orderAgain.length > 1 ? 'Want one of these again?' : 'Want this again?'}</h2>
            {orderAgain.map((dish) => (
              <OrderedDish key={dish.name + dish.restaurant} dish={dish} onAdd={onAdd} />
            ))}
          </section>
        )}
        {hasMoreOrders && (
          <button className="link past-orders" onClick={onSeeAll}>
            See all past orders
          </button>
        )}
        {!isKnown && (
          <>
            <p>I’ll only show you food that fits you.</p>
            <div className="welcome-rules">
              <p className="fact">
                <Icon name="shield" /> <span>{foodRules}</span>
              </p>
              <p className="fact">
                <Icon name="pin" /> <span>{address}</span>
              </p>
              <button className="link" onClick={onChangeRules}>
                Change
              </button>
            </div>
          </>
        )}
      </div>
      {picks.dishes.length > 0 && <NextPageLine label={picks.title} dishes={picks.dishes} onClick={onNext} />}
    </div>
  )
}
