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
