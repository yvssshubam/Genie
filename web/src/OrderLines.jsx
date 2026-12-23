// The dishes and the total, on the approval page and the order page.
export default function OrderLines({ items, total }) {
  return (
    <>
      <ul className="plain">
        {items.map((item) => (
          <li key={item.dish_id}>
            {item.quantity} x {item.name}, ₹{item.line_total}
          </li>
        ))}
      </ul>
      <p>
        <strong>Total: ₹{total}</strong>
      </p>
    </>
  )
}
