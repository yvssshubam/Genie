import { dishPicture, hidePicture } from './dishPicture.js'
import Icon from './Icon.jsx'
import OrderLines from './OrderLines.jsx'

// Everything a person must see before the yes: in the chat and on the approval page. `children`
// is the next step, such as the button.
export default function OrderDetails({ preview, withPicture, title, children }) {
  return (
    <div className="order">
      {withPicture && <img src={dishPicture(preview.items[0].name)} alt="" onError={hidePicture} />}
      <div className="order-body">
        {title && <h1 className="page-title">{title}</h1>}
        <OrderLines items={preview.items} withSpice />
        <p className="small">
          From {preview.restaurant_name}. About {preview.eta_minutes} minutes.
        </p>
        {preview.address_text && (
          <p className="fact">
            <Icon name="pin" size={19} />
            <span>
              Deliver to: {preview.address_text}, {preview.city}
            </span>
          </p>
        )}
        {preview.notes.map((note) => (
          <p key={note} className="fact">
            {/* No tick beside a note such as "You haven't told us about any allergies." */}
            {/^(No listed|Also avoiding)/.test(note) && <Icon name="shield" size={19} />}
            <span>{note}</span>
          </p>
        ))}
        <p className="total">
          <span>Total</span>
          <b>₹{preview.total}</b>
        </p>
        {children}
      </div>
    </div>
  )
}
