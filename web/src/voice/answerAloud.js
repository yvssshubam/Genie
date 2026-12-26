// What the speaker reads: the answer that is on the screen, a short list of its dishes, the allergy
// notes, and the total of an order. Never the steps, a link or an address.
// tests/test_voice.py tries it with real chats.
import { pageFromChat } from '../chat/pageFromChat.js'
import { talkLines } from '../menu/talkLines.js'
import { splitName } from '../pieces/splitName.js'

// `chat` is the answer of GET /api/chat. `order` is the order on the checkout page, from
// useCheckout.js, or null. `address` is the saved one of this person.
export function answerAloud({ chat, order, address }) {
  const answer = pageFromChat(chat)
  const lines = linesOf(answer, chat, order).filter(Boolean)
  return forTheEar(lines.join('\n'), chat.language, [address, order?.preview?.address_text])
}

function linesOf(answer, chat, order) {
  if (answer.show === 'status') return [chat.messages.at(-1).text] // "Order placed: ..., ₹343"
  if (answer.show === 'checkout') return orderLines(answer, chat, order)
  const dishes = answer.isNewList
    ? [...answer.dishes.map((dish, index) => `${index + 1}, ${dishLine(dish)}`), ...answer.notes]
    : [] // they were read with the answer that brought them
  const question = [answer.question, answer.tip]
  // "Should I save it?" is about the allergy, so it comes after the dishes, as on the screen.
  return answer.asksToSave
    ? [...dishes, answer.line, ...question]
    : [answer.line, ...dishes, ...question]
}

function orderLines(answer, chat, order) {
  if (order?.problem) return [answer.line, order.problem.message]
  if (!order?.preview) return [chat.messages.at(-1).text] // it has the total too
  const { items, notes, total, question } = order.preview
  const say = talkLines(chat.language)
  return [
    answer.line,
    ...items.map((item) => {
      const dish = { name: item.name, price: item.line_total, spice: item.spice_level }
      return `${item.quantity} ${dishLine(dish)}`
    }),
    ...notes,
    say.total(total),
    question ?? say.tapToOrder,
  ]
}

function dishLine({ name: fullName, price, spice }) {
  const { name, size } = splitName(fullName)
  return `${[name, size].filter(Boolean).join(' ')}, ₹${price}, spice ${spice}.`
}

function forTheEar(text, language, addresses) {
  const [rupees, place] = language === 'hinglish' ? ['rupaye', 'aapka address'] : ['rupees', 'your address']
  let words = text
  for (const address of addresses) {
    // Genie may repeat an address that the person typed. Other people may be listening.
    if (address?.trim()) words = words.replace(exactly(address.trim()), place)
  }
  return words
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1') // [words](link)
    .replace(/(?:https?:\/\/|www\.)\S+/gi, '')
    .replace(/[*_`#]/g, '')
    .replace(/ {2,}/g, ' ')
    .replace(/₹\s?(\d+(?:,\d{2,3})*)/g, (_, amount) => `${amount.replaceAll(',', '')} ${rupees}`)
}

// Only whole words, and never the number of a price.
function exactly(address) {
  const words = address.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(?<![\\p{L}\\p{N}₹,.])${words}(?![\\p{L}\\p{N}])`, 'giu')
}
