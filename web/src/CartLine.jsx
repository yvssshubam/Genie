import { dishPicture, hidePicture } from './dishPicture.js'

// One dish in the cart, on its page and beside the chat. `reasons` say why it can't be ordered now.
export default function CartLine({ item }) {
  // "Masala Dosa (Large)": the size goes under the name.
  const [, name, size] = item.name.match(/^(.+?)(?: \(([^()]+)\))?$/) ?? [null, item.name]
  return (
    <div className={item.reasons.length ? 'cart-line is-blocked' : 'cart-line'}>
      <img src={dishPicture(item.name)} alt="" onError={hidePicture} />
      <div className="cart-line-body">
        <b>{name}</b>
        {size && <span className="small">{size}</span>}
        {item.reasons.map((reason) => (
          <span key={reason.code + reason.message} className="reason">
            {reason.message}
          </span>
        ))}
        <div className="cart-line-end">
          <span>
            {item.quantity} × ₹{item.price}
          </span>
          <span>₹{item.line_total}</span>
        </div>
      </div>
    </div>
  )
}
