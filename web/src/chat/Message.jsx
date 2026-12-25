import Link from '../Link.jsx'
import { stepsOf, textOf } from './messages.js'
import PreviewCard from './PreviewCard.jsx'

const FOOD_RULES = 'My food rules'

// Genie's text with these words as a link. The rest stays plain text.
function withLink(text) {
  return text.split(FOOD_RULES).flatMap((part, index) =>
    index === 0
      ? [part]
      : [
          <Link key={index} to="/food-rules">
            {FOOD_RULES}
          </Link>,
          part,
        ],
  )
}

// All text is shown as plain text: React never treats it as HTML.
export default function Message({ message, busy, onConfirm, onAddress }) {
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
      {textOf(message) && <p>{isUser ? textOf(message) : withLink(textOf(message))}</p>}
      {saved?.order_id && (
        <p>
          <Link to={`/orders/${saved.order_id}`}>Track your order</Link>
        </p>
      )}
      {saved?.preview_id && (
        <PreviewCard
          key={saved.preview_id}
          saved={saved}
          busy={busy}
          onConfirm={() => onConfirm(saved.id)}
          onAddress={(address) => onAddress(saved.preview_id, address)}
        />
      )}
    </div>
  )
}
