import Link from '../Link.jsx'
import { stepsOf, textOf } from './messages.js'
import PreviewCard from './PreviewCard.jsx'

// All text is shown as plain text: React never treats it as HTML.
export default function Message({ message, isLast, busy, onConfirm, onAddress }) {
  const saved = message.metadata
  const isUser = message.role === 'user'
  return (
    <div className={isUser ? 'message mine' : 'message'}>
      <span className="who">{isUser ? 'You' : 'Genie'}</span>
      {stepsOf(message).map((line, index) => (
        <span key={index} className="step">
          {line}
        </span>
      ))}
      {textOf(message) && <p>{textOf(message)}</p>}
      {saved?.order_id && (
        <p>
          <Link to={`/orders/${saved.order_id}`}>Track your order</Link>
        </p>
      )}
      {saved?.preview_id && (
        <PreviewCard
          key={saved.preview_id}
          saved={saved}
          isLast={isLast}
          busy={busy}
          onConfirm={() => onConfirm(saved.id)}
          onAddress={(address) => onAddress(saved.preview_id, address)}
        />
      )}
    </div>
  )
}
