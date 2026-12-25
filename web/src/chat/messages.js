// Turns the server's saved messages into the shape that useChat keeps.
export function forTheScreen(saved) {
  return saved.map((message) => ({
    id: String(message.id),
    role: message.role === 'user' ? 'user' : 'assistant',
    parts: [{ type: 'text', text: message.text }],
    metadata: message,
  }))
}

export function textOf(message) {
  return message.parts
    .filter((part) => part.type === 'text')
    .map((part) => part.text)
    .join('\n\n')
}

// The readable line of each tool call: saved ones, or the ones that are arriving now.
export function stepsOf(message) {
  if (message.metadata?.steps) return message.metadata.steps
  return message.parts.filter((part) => part.type === 'data-step').map((part) => part.data.line)
}

// True while Genie probably looks for dishes and no words have come yet: the page then shows grey
// boxes in their place. After an order card, the message is usually a yes or a change.
export function waitsForDishes(messages) {
  const newest = messages.at(-1)
  const isUser = newest?.role === 'user'
  if (messages.at(isUser ? -2 : -3)?.metadata?.preview_id) return false
  return isUser || (Boolean(newest) && !newest.metadata && !textOf(newest))
}

// What the page says while Genie works, from the first moment on, so it never looks frozen.
// null when something is moving already: a step that is running, or the words of the answer.
export function statusLine(messages) {
  const newest = messages.at(-1)
  if (!newest) return null
  if (newest.role === 'user') return firstStatus(messages.at(-2))
  if (newest.metadata) return null // the saved answer is on the screen
  const now = newest.parts.filter((part) => part.type === 'text' || part.type === 'data-step').at(-1)
  if (!now) return firstStatus(messages.at(-3))
  if (now.type === 'text') return null
  return now.data.done ? 'Preparing your answer...' : null
}

// After a preview card, the message is usually a yes or a change, not a search.
function firstStatus(answerBefore) {
  return answerBefore?.metadata?.preview_id ? 'Checking your order...' : 'Looking at menus...'
}
