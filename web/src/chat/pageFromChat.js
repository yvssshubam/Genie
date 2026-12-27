// Reads the saved chat and says which page of the menu to show, and what Twiggy says on it.
// `page` is the answer of GET /api/chat, so a reload shows the same page again.
// tests/test_chat_pages.py tries it with real chats.
import { blocksOf } from './answerLines.js'
import { stepsOf, textOf } from './messages.js'

// The buttons that ask for other dishes. The page has its own button for them: "Others".
const OTHERS = ['Not these', 'Show more']

// These say what a page shows anyway. The second half of each is the same in Hinglish.
const SAID_BY_THE_PAGE =
  /^(Which ones? would you like\?|Would you like one of these\?|Or choose one of these:|Kaunsi chahiye\?|Kaun kaunsi chahiye\?|Inmein se koi chahiye\?|Ya inmein se chuniye:)$/
// Only here the page asks it too: they named a dish, and more than one fits or theirs isn't there.
const HAS_TO_ASK =
  /has more than one version|not sure which one you mean:|the closest:$|ek se zyada version hain|kaunsi chahte hain:|Sabse kareeb yeh hain?:$|These are your usuals:$|Last time you had these:$|Yeh aapke usual hain:$|Pichli baar aapne yeh mangaya tha:$/
// The last two are how chats from before 27 December have it.
export const SAID_BY_THE_CHECKOUT =
  /Here is your order\.|Here is your order: .+?\.(?= The total is ₹)|Yeh raha aapka order: .+?\.(?= Total ₹)|Shall I order .+? for (exactly )?₹\d+\?|Your order is .+? for ₹\d+\.|Please type it in the box below\.|Yeh raha aapka order\.|Kya main .+? ₹\d+ mein order kar doon\?|Aapka order hai .+? ₹\d+ mein\.|Neeche wale box mein likhiye\.|Shall I place it for (exactly )?₹\d+\?|(Poore )?₹\d+ mein order kar doon\?/g

// A dish picked from the list: "Masala Dosa from Chaat Hub 1, total ₹148. Shall I order it?"
export const PICKED =
  /^(?:.+ from .+, total ₹(\d+)\. Shall I order (?:it|them)\?|.+ se .+, total ₹(\d+)\. Order kar doon\?)$/m

// Shorter words for when no AI can answer. The server's words speak of the old page.
const NO_AI = [
  [/^Genie has used up/, 'used_up'],
  [/^Genie is very busy/, 'busy'],
  [/^Genie is not available/, 'no_key'],
  [/^Genie ka aaj ka free AI/, 'used_up_hinglish'],
  [/^Genie abhi bahut busy/, 'busy_hinglish'],
  [/^Genie abhi available nahi/, 'no_key_hinglish'],
]
export const NO_AI_WORDS = {
  used_up: 'I’ve used up today’s free AI. I’m back at 1:30 PM.',
  busy: 'I’m very busy right now. Try again in a minute.',
  no_key: 'I can’t chat right now. You can still tap a dish.',
  used_up_hinglish: 'Aaj ka free AI khatam ho gaya. Main 1:30 PM par wapas aaunga.',
  busy_hinglish: 'Main abhi bahut busy hoon. Ek minute baad phir se try kijiye.',
  no_key_hinglish: 'Abhi chat nahi ho sakti. Dish par tap aap ab bhi kar sakte hain.',
}

// show: 'menu', 'dishes', 'checkout' or 'status'. line: null means that the page has its own line.
export function pageFromChat(page) {
  const last = page.messages.at(-1)
  const found = {
    show: 'menu',
    dishes: [], // with their ids, for the Add buttons
    isNewList: false, // the last answer itself has them
    notes: [],
    line: null,
    question: null, // the talk box grows for it
    tip: '', // a sentence after the question
    said: null,
    choices: [],
    suggestions: null, // null: the page has its own ones
    asksToSave: null, // "Should I save it?" of the last answer. The page shows it as a small line
    noAi: null,
    orderId: null,
    preview: null,
    orderLine: null, // the order in one sentence, for a dish picked from the list
    steps: last?.role === 'genie' ? last.steps : [], // what was done for this answer
  }
  if (!last || last.role === 'user') return { ...found, ...dishesOnTheTable(page) }
  if (last.role === 'order') return { ...found, show: 'status', orderId: last.order_id }
  if (last.preview_id) return { ...found, show: 'checkout', ...readPreview(last) }

  const answer = { ...found, ...dishesOnTheTable(page), ...readWords(page, last) }
  answer.said = page.messages.findLast((message) => message.role === 'user')?.text ?? null
  return answer
}

// The answer that is still coming in, from talk.js: { steps, line }. The line has only what the page
// will say in the end. The dishes and the order themselves come with the saved chat.
export function liveAnswer(message) {
  const text = textOf(message)
  const noAi = NO_AI.find(([words]) => words.test(text))?.[1]
  const blocks = blocksOf(text)
  const start = blocks.findIndex((block) => block.kind === 'dishes')
  const line = (start < 0 ? blocks : blocks.slice(0, start))
    .filter((block) => block.kind !== 'done')
    .map((block) => block.text)
    .join(' ')
    .replace(SAID_BY_THE_CHECKOUT, '')
    .replace(/\s+/g, ' ')
    .replace(/:$/, '')
    .trim()
  return { steps: stepsOf(message), line: noAi ? NO_AI_WORDS[noAi] : line }
}

// The small line that the steps of an answer are folded into. The words are from done_line() in
// app/genie/lines.py, or the same in Hinglish.
export function stepsLabel(steps) {
  const hasFound = /^(Searched the menus: found |Menu dekhe: aapke liye )/.test(steps.at(-1) ?? '')
  return hasFound ? 'See how I found these' : 'See what I did'
}

// The last dishes stay on the page while the person talks about them. The server knows which ones
// they are (`offered`). Their other facts are in the message that showed them.
function dishesOnTheTable({ messages, offered }) {
  if (offered.length === 0) return {}
  for (const message of messages.toReversed()) {
    if (message.role === 'order') return {}
    const lines = dishesIn(message)
    const isSame = (dish, index) =>
      dish.name === offered[index].name && Number(dish.price) === offered[index].price
    if (lines.length !== offered.length || !lines.every(isSame)) continue
    const dishes = lines.map((dish, index) => ({
      id: offered[index].dish_id,
      name: dish.name,
      restaurant: dish.place,
      cuisine: dish.cuisine,
      price: Number(dish.price),
      rating: Number(dish.rating),
      minutes: Number(dish.minutes),
      spice: Number(dish.spice),
    }))
    return { show: 'dishes', dishes, notes: notesOf(message, lines) }
  }
  return {}
}

function dishesIn(message) {
  if (message.role !== 'genie') return []
  return blocksOf(message.text).flatMap((block) => block.dishes ?? [])
}

// What stands below the dishes: the allergy line first, then everything else that was said.
function notesOf(message, dishes) {
  const blocks = blocksOf(message.text)
  const start = blocks.findIndex((block) => block.kind === 'dishes')
  const after = blocks.slice(start + 1)
  const said = after
    .filter((block) => block.kind === 'text' && !isHeading(block.text))
    .map((block) => block.text)
    .filter((text) => !SAID_BY_THE_PAGE.test(text) && !isAboutSaving(text))
  const withEgg = dishes.filter((dish) => dish.hasEgg).map((dish) => dish.name)
  // "Cheapest": what is different about the versions of one dish.
  const reasons = dishes
    .filter((dish) => /rated|cheapest|fastest|sabse/i.test(dish.reason ?? ''))
    .map((dish) => `${dish.name}: ${dish.reason}`)
  return [
    ...after.filter((block) => block.kind === 'allergy').map((block) => block.text),
    ...(withEgg.length > 0 ? [`Contains egg: ${withEgg.join(', ')}.`] : []),
    ...reasons,
    ...said,
  ]
}

const isHeading = (text) => text.endsWith(':')
const isAboutSaving = (text) => /(Should I save (it|them)|(Ise|Inhe) save kar doon)\?$/.test(text)

function readWords(page, last) {
  const noAi = NO_AI.find(([words]) => words.test(last.text))?.[1] ?? null
  if (noAi) return { noAi, line: NO_AI_WORDS[noAi] }

  const blocks = blocksOf(last.text)
  const start = blocks.findIndex((block) => block.kind === 'dishes')
  const hasDishes = start >= 0
  const texts = (hasDishes ? blocks.slice(0, start) : blocks)
    .filter((block) => block.kind !== 'done')
    .map((block) => block.text)
    .filter((text) => !isAboutSaving(text))
  const asksToSave = blocks.findLast((block) => isAboutSaving(block.text ?? ''))?.text ?? null

  const choices = page.choices.filter((label) => !OTHERS.includes(label))
  if (hasDishes) {
    const heading = texts.join(' ')
    const asks = blocks.findLast((block) => SAID_BY_THE_PAGE.test(block.text ?? ''))?.text
    const line =
      asks && HAS_TO_ASK.test(heading) ? `${heading.replace(/:$/, '.')} ${asks}` : heading.replace(/:$/, '')
    return { line, asksToSave, isNewList: true, suggestions: choices.length > 0 ? page.choices : null }
  }
  if (choices.length > 0) {
    const [line, question, tip] = splitQuestion(texts.join(' '))
    return { line, question, tip, asksToSave, choices: page.choices }
  }
  return { line: texts.join(' ') || null, asksToSave }
}

// "Got it. What kind of food?" becomes "Got it." and "What kind of food?" Words after the question,
// such as "You can add a price too.", are the tip.
function splitQuestion(text) {
  const sentences = text.split(/(?<=[.?!])\s+/)
  const at = sentences.findLastIndex((sentence) => sentence.endsWith('?'))
  if (at < 0) return ['', text, '']
  const [before, after] = [sentences.slice(0, at), sentences.slice(at + 1)].map((part) => part.join(' '))
  return [before, sentences[at], after]
}

// The page shows the order itself, so only what is new about it is said.
function readPreview(message) {
  const news = message.text.replace(PICKED, '').replace(SAID_BY_THE_CHECKOUT, '').replace(/\s+/g, ' ').trim()
  return {
    line: news || null,
    orderLine: message.text.match(PICKED)?.[0] ?? null,
    preview: { id: message.preview_id, messageId: message.id, asksAgain: message.asks_again },
  }
}
