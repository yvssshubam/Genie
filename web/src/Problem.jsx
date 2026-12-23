import { WhichCity } from './DeliveryPlace.jsx'

export default function Problem({ problem, onAnswerCity, onAnswerClearCart }) {
  if (!problem) return null
  if (problem.code === 'CITY_MISMATCH') return <WhichCity problem={problem} onAnswer={onAnswerCity} />
  if (problem.code === 'CART_FROM_OTHER_CITY') {
    return <ClearCart problem={problem} onAnswer={onAnswerClearCart} />
  }
  return (
    <p role="alert" className="problem">
      {problem.message}
    </p>
  )
}

// Shown when a new city would leave food from the old one in the cart.
function ClearCart({ problem, onAnswer }) {
  return (
    <div role="alert">
      <p>{problem.message}</p>
      <button type="button" onClick={() => onAnswer(true)}>
        Clear it and switch
      </button>{' '}
      <button type="button" onClick={() => onAnswer(false)}>
        No, keep my cart
      </button>
    </div>
  )
}
