// The dishes of an order, one line each. withSpice: before the yes, each also shows its spice level.
export default function OrderLines({ items, withSpice = false }) {
  return items.map((item) => (
    <div key={item.dish_id} className="order-line">
      <div>
        <h2 className="dish-name">
          {item.quantity} × {item.name}
        </h2>
        {withSpice && item.spice_level !== null && (
          <p className="small">Spice {item.spice_level}</p>
        )}
      </div>
      <span>₹{item.line_total}</span>
    </div>
  ))
}
