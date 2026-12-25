import Link from '../Link.jsx'
import { stepsOf, textOf } from './messages.js'
import PreviewCard from './PreviewCard.jsx'

const LINKS = { 'My food rules': '/food-rules', 'cart page': '/cart' }
const LINK_WORDS = new RegExp(`(${Object.keys(LINKS).join('|')})`)

// Genie's text with these words as links. The rest stays plain text.
function withLinks(text) {
  return text.split(LINK_WORDS).map((part, index) =>
    LINKS[part] ? (
      <Link key={index} to={LINKS[part]}>
        {part}
      </Link>
    ) : (
      part
    ),
  )
}

// All text is shown as plain text: React never treats it as HTML.
// `wishes` are the tags above the last dishes. A tap on ✕ searches again without that wish.
export default function Message({ message, wishes = [], busy, onConfirm, onAddress, onRemoveWish }) {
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
      {wishes.map((wish) => (
        <button
          key={wish.name}
          type="button"
          className="tag"
          disabled={busy}
          aria-label={`Remove: ${wish.label}`}
          onClick={() => onRemoveWish(wish.name)}
        >
          {wish.label} ✕
        </button>
      ))}
      {textOf(message) && <p>{isUser ? textOf(message) : withLinks(textOf(message))}</p>}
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
