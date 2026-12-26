// "Our chat so far": the saved messages, with the status lines of the orders where they happened.
const WARNING = { id: 'warning', text: 'Please don’t share personal details in the chat.' }

// `lines` comes from orderUpdates.js. They are not messages: our server doesn't save them.
export function logOf({ messages }, lines) {
  const log = messages.map(({ id, role, text, steps, created_at: time }) => ({
    ...{ id, text, steps, time },
    isUser: role === 'user',
  }))
  const start = messages[0]?.created_at
  for (const { id, text, since, isNews } of lines) {
    if (!isNews && !(start && isBefore(start, since))) continue // from before this chat
    const next = log.findIndex((one) => isBefore(since, one.time))
    log.splice(next < 0 ? log.length : next, 0, { id, text, time: since })
  }
  return [WARNING, ...log]
}

const isBefore = (one, other) => new Date(one) < new Date(other)
