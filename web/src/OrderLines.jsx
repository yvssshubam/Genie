// The dishes and the total. withSpice: before the yes, each dish also shows its spice level.
export default function OrderLines({ items, total, withSpice = false }) {
  return (
    <>
      <ul className="plain">
        {items.map((item) => (
          <li key={item.dish_id}>
            {item.quantity} x {item.name}
            {withSpice && item.spice_level !== null && `, Spice ${item.spice_level}`}, ₹{item.line_total}
          </li>
        ))}
      </ul>
      <p>
        <strong>Total: ₹{total}</strong>
      </p>
    </>
  )
}
