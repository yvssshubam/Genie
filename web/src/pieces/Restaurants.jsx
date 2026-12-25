import Icon from './Icon.jsx'
import { Facts, Stepper } from './Dishes.jsx'
import { dishPicture, hidePicture } from './dishPicture.js'

// One restaurant in Browse. `pictures` are the names of up to three of its dishes that fit the user's food rules.
export function RestaurantCard({ restaurant, onOpen }) {
  const { name, cuisine, rating, isOpen, closesAt, pictures } = restaurant
  return (
    <button className={isOpen ? 'restaurant' : 'restaurant is-closed'} onClick={onOpen} disabled={!isOpen}>
      <span className="restaurant-pictures">
        {pictures.slice(0, 3).map((dish) => (
          <img key={dish} loading="lazy" src={dishPicture(dish)} onError={hidePicture} alt="" />
        ))}
        {!isOpen && <span className="closed-label">Closed now</span>}
      </span>
      <span className="restaurant-name">
        {name}
        <span className="rating">
          <Icon name="star" size={14} /> {rating.toFixed(1)}
        </span>
      </span>
      <span className="small">
        {cuisine} {isOpen && <span className="only-phone">Open till {closesAt}</span>}
      </span>
    </button>
  )
}

// One dish on a restaurant's page. `blockedText` ("Has listed peanut") comes from the server, never from the page.
export function MenuDish({ dish, quantity = 0, blockedText, onAdd, onLess, onMore }) {
  return (
    <article className={blockedText ? 'menu-dish is-blocked' : 'menu-dish'}>
      <div>
        <h3>{dish.name}</h3>
        <Facts dish={dish} />
        <p className="price">₹{dish.price}</p>
      </div>
      <div className="menu-dish-side">
        <img loading="lazy" src={dishPicture(dish.name)} onError={hidePicture} alt="" />
        {blockedText && <span className="blocked-label">{blockedText}</span>}
        {!blockedText && quantity > 0 && <Stepper quantity={quantity} onLess={onLess} onMore={onMore} />}
        {!blockedText && quantity === 0 && (
          <button className="add-button" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name}`}>
            Add
          </button>
        )}
      </div>
    </article>
  )
}

// The kinds of food on top of Browse: round pictures on a phone, plain buttons on a laptop.
export function Cuisines({ cuisines, current, onPick }) {
  return (
    <div className="cuisines" role="group" aria-label="Cuisine">
      {cuisines.map(({ name, dish }) => (
        <button key={name} aria-pressed={name === current} onClick={() => onPick(name)}>
          <img loading="lazy" src={dishPicture(dish)} onError={hidePicture} alt="" />
          {name}
        </button>
      ))}
    </div>
  )
}

export function RestaurantTop({ restaurant, allergyLine, onBack }) {
  const pictures = restaurant.pictures.slice(0, 3)
  return (
    <>
      <div className="restaurant-top">
        {pictures.map((dish) => (
          <img key={dish} loading="lazy" src={dishPicture(dish)} onError={hidePicture} alt="" />
        ))}
        <button className="white-button is-square" onClick={onBack} aria-label="Back to restaurants">
          <Icon name="back" size={21} />
        </button>
      </div>
      <div className="restaurant-words">
        <h1>{restaurant.name}</h1>
        <p className="restaurant-facts">
          <span className="rating">
            <Icon name="star" size={14} /> {restaurant.rating.toFixed(1)}
          </span>
          <span>{restaurant.cuisine}</span>
          <span>
            Open {restaurant.opensAt} to {restaurant.closesAt}
          </span>
        </p>
        {allergyLine && (
          <p className="allergy-note">
            <Icon name="shield" size={19} /> <span>{allergyLine}</span>
          </p>
        )}
      </div>
    </>
  )
}
