import Icon from '../pieces/Icon.jsx'

// Allergies that were said in a chat. They count until a person takes them away here: no message
// and no AI can do it.
export default function ChatAllergies({ names, choices, onRemove }) {
  const label = (value) => choices.allergens.find((one) => one.value === value)?.label ?? value
  return names.map((name) => (
    <p key={name} className="fact">
      <Icon name="shield" size={21} /> <span>You said in chat: no {label(name).toLowerCase()}</span>
      <button type="button" className="link" onClick={() => onRemove(name)} aria-label={`Remove ${label(name)}`}>
        Remove
      </button>
    </p>
  ))
}

export const afterRemoving = (cart) =>
  cart.still_in_food_rules ? 'It still counts: it is in your food rules too.' : 'Removed.'
