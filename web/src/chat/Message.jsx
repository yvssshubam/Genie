import Icon from '../Icon.jsx'
import Link from '../Link.jsx'
import { blocksOf, titleOf } from './answerLines.js'
import DishCards from './DishCards.jsx'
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
// `asksToSave`: this message ends with "Should I save it?", and its buttons come below it.
export default function Message({ message, asksToSave, busy, onConfirm, onAddress }) {
  const saved = message.metadata
  if (message.role === 'user') {
    return (
      <p className="said" data-message>
        <span className="sr-only">You: </span>
        {textOf(message)}
      </p>
    )
  }
  if (saved?.order_id) {
    return (
      <div className="note" data-message>
        <Icon name="check" size={24} />
        <div>
          <b>{textOf(message)}</b>
          <br />
          <Link to={`/orders/${saved.order_id}`}>Track your order</Link>
        </div>
      </div>
    )
  }
  return (
    <div className="message" data-message>
      <span className="sr-only">Genie: </span>
      {stepsOf(message).map((line, index) => (
        <Step key={index} line={line} />
      ))}
      <Answer text={textOf(message)} asksAtEnd={asksToSave || Boolean(saved?.preview_id)} />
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

function Answer({ text, asksAtEnd }) {
  const blocks = blocksOf(text)
  const title = titleOf(blocks, asksAtEnd)
  return blocks.map((block, index) => {
    if (block.kind === 'dishes') return <DishCards key={index} dishes={block.dishes} />
    if (block.kind === 'done') return <Step key={index} line={block.text} />
    if (block.kind === 'allergy') {
      return (
        <p key={index} className="allergy-line">
          <Icon name="shield" size={19} />
          <span>{block.text}</span>
        </p>
      )
    }
    return (
      <p key={index} className={block === title ? 'genie' : 'reply'}>
        {withLinks(block.text)}
      </p>
    )
  })
}

// The tick is only for what was really done, never for "That didn't work".
const DONE = /^(Searched|Checked|Changed|Looked|Cancelled|Removed)\b/

function Step({ line }) {
  return (
    <p className="step">
      {DONE.test(line) && <Icon name="check" size={16} />}
      {line}
    </p>
  )
}
