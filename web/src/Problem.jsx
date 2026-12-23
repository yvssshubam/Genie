import { WhichCity } from './DeliveryPlace.jsx'

export default function Problem({ problem, onAnswerCity }) {
  if (!problem) return null
  if (problem.code === 'CITY_MISMATCH') return <WhichCity problem={problem} onAnswer={onAnswerCity} />
  return (
    <p role="alert" className="problem">
      {problem.message}
    </p>
  )
}
