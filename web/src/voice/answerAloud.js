// What the speaker reads. It is short: a dish is its name and its price, and then comes the question.
// The rest of the answer stays on the screen. Never the steps, a link or an address.
// These words are for the browser's voice. For Gnani, our server makes the same ones itself, in
// app/services/aloud.py: change both together. tests/test_voice.py compares them with real chats.
import { blocksOf } from '../chat/answerLines.js'
import { pageFromChat, PICKED, SAID_BY_THE_CHECKOUT } from '../chat/pageFromChat.js'
import { talkLines } from '../menu/talkLines.js'

const OR_CHOOSE = ['Or choose one of these:', 'Ya inmein se chuniye:']

// Sentences of our own code around the dishes and beside an order. They are only on the screen.
const NOT_SAID = [
  /Your usual is .+ from .+, ₹\d+\.|Aapka usual hai .+ se, ₹\d+\./,
  // With a number it stays: a yes adds as many
  /Last time you had (?!\d).+ from .+\.|Pichli baar aapne (?!\d).+, .+ se mangaya tha\./,
  /Today (?:it|one) costs ₹\d+\.|Aaj (?:iska|ek ka) price ₹\d+ hai\./,
  /You might like (?:these|this one)\.|Yeh aapko pasand aa sakt[ae] hain?\./,
  /.+, based on your .+\.|.+, the best rated that fit your food rules\./,
  /.+, aapke .+ ke hisaab se\.|.+, sabse achhi rating wali dishes jo .+ se hain\./,
  /\d+ more restaurants? ha(?:s|ve) it\.|Yeh \d+ aur restaurants? mein hai\./,
  /\d+ more versions? (?:is|are) on the menu\.|Menu mein \d+ aur version hain?\./,
  /You have seen every restaurant that has it\.|These are other sizes\./,
  /Jin restaurants mein yeh hai, .+ dekh chuke hain\.|Yeh doosre size hain\./,
  /Only desserts match\.|Sirf desserts milte hain\./,
  /(?:This one takes|These take) longer: .+|(?:Ismein|Inmein) zyada time lagega: .+/,
  /Only one place has this right now\.|Abhi yeh sirf ek jagah hai\./,
  /.+ rated [\d.]+ out of 5, which is on the lower side\./,
  /.+ rating 5 mein se [\d.]+ hai, jo thodi kam hai\./,
  /These have lower ratings: .+|Inki rating thodi kam hai: .+/,
  /(?:This restaurant is|These restaurants are) in .+, far from you in .+\./,
  /Yeh restaurants? .+ mein hain?, aapke .+ se door\./,
  /Also avoiding: .+|You haven't told us about any allergies\./,
].map((words) => new RegExp(`^(?:${words.source})$`))

// The total comes right after
const TOTAL_WENT_UP = /The total went up from ₹\d+ to ₹\d+\.|Total ₹\d+ se badhkar ₹\d+ ho gaya\./g

// With the difference. It is said in the place of the total, and only when its total is still true.
const OVER_BUDGET =
  /The total is ₹(\d+), ₹\d+ over (?:your ₹\d+ budget|the ₹\d+ you named)\.(?: Is that okay\?)?|Total ₹(\d+) hai, aapke (?:₹\d+ ke budget|bataye ₹\d+) se ₹\d+ upar\.(?: Chalega\?)?/

// In every answer: what is left out, and shorter words
const SHORTER = [
  // The standing note about allergens. "No listed peanut in Rasmalai." is an answer, and it stays.
  [/(?:No listed [^.\n]+\. )?This comes from the restaurant's allergen list\./g, ''],
  [/We don't know if the food touches other food in the kitchen\./g, ''],
  [/(?:Listed nahi hai: [^.\n]+\. )?Yeh restaurant ki allergen list se hai\./g, ''],
  [/Hamein nahi pata ki kitchen mein yeh khana doosre khane ko chhoota hai ya nahi\./g, ''],
  [/, which (?:isn't|aren't) in your food rules(?=\.)/g, ''],
  [/, jo aapke food rules mein nahi hain?(?=\.)/g, ''],
  [/\bKaunsi chahiye\?/g, 'Kaunsa chahiye?'],
]

const SIZE = String.raw` \((?:Combo|Large|Regular|Special|Coastal)\)`
const CAPITALS = "(?:[A-Z][A-Za-z'-]* )*[A-Z][A-Za-z'-]*" // "Masala Dosa"

// `chat` is the answer of GET /api/chat. `order` is the order on the checkout page, from
// useCheckout.js, or null. `address` is the saved one of this person.
export function answerAloud({ chat, order, address }) {
  const addresses = [address, order?.preview?.address_text]
  return linesOf(chat, order)
    .map((line) => forTheEar(line, chat.language, addresses))
    .filter(Boolean)
    .join(' ')
}

function linesOf(chat, order) {
  const last = chat.messages.at(-1)
  if (!last || last.role === 'user') return []
  const answer = pageFromChat(chat)
  if (answer.show === 'status') return [last.text] // "Order placed: ..., ₹343"
  if (answer.show === 'checkout') return orderLines(chat.language, last, order)
  if (answer.noAi) return [answer.line]

  const blocks = blocksOf(last.text).filter((block) => block.kind !== 'done')
  const dishes = blocks.flatMap((block) => block.dishes ?? [])
  if (dishes.length === 0) return blocks.map((block) => block.text)
  const names = dishLines(chat.language, dishes)
  return blocks.flatMap((block) =>
    block.dishes ? names.splice(0, block.dishes.length) : [aroundDishes(block.text)],
  )
}

function orderLines(language, message, order) {
  const over = message.text.match(OVER_BUDGET)
  const picked = message.text.match(PICKED)
  const news = message.text
    .replace(PICKED, '')
    .replace(SAID_BY_THE_CHECKOUT, '')
    .replace(OVER_BUDGET, '')
    .replace(TOTAL_WENT_UP, '')
    .split('\n')
  if (order?.problem) return [...news, order.problem.message]
  if (!order?.preview) return [message.text] // it has the total too
  const { items, notes, total, question } = order.preview
  const say = talkLines(language)
  // It is read as it is, while its total is still true.
  if (picked && Number(picked[1] ?? picked[2]) === total && !question) {
    return [...news, ...notes.map(aroundDishes), picked[0], say.tapToOrder]
  }
  const isTrue = over && Number(over[1] ?? over[2]) === total
  return [
    ...news,
    items.map((item) => `${item.quantity} ${item.name}`).join(', '),
    ...notes.map(aroundDishes),
    isTrue ? over[0] : say.total(total),
    question ?? say.tapToOrder,
  ]
}

// The sentences that are said. A heading, such as "These are the closest:", is not.
function aroundDishes(line) {
  if (OR_CHOOSE.includes(line)) return line
  return line
    .split(/(?<=[.?!])\s+/)
    .filter((one) => !one.endsWith(':') && !NOT_SAID.some((words) => words.test(one)))
    .join(' ')
}

// "Masala Dosa, ₹272." With the same name and price twice, the size is said too: "Large Masala
// Dosa". With the same size too, the restaurant.
function dishLines(language, dishes) {
  const count = (list, isSame) => list.filter(isSame).length
  const named = dishes.map((dish) => ({ ...dish, short: dish.name.split(' (')[0] }))
  const sized = named.map((dish) => {
    const same = count(named, (one) => one.short === dish.short && one.price === dish.price)
    return { ...dish, short: same > 1 ? sizeFirst(dish.name) : dish.short }
  })
  return sized.map(({ short, price, place }) => {
    const isElsewhere = sized.some(
      (one) => one.short === short && one.price === price && one.place !== place,
    )
    const from = language === 'hinglish' ? `${place} ka ${short}` : `${short} from ${place}`
    return `${isElsewhere ? from : short}, ₹${price}.`
  })
}

// "Masala Dosa (Large)" becomes "Large Masala Dosa".
function sizeFirst(fullName) {
  const [name, ...sizes] = fullName.replaceAll(')', '').split(' (')
  return [...sizes, name].join(' ')
}

// One line of an answer as plain words, without brackets, colons or symbols.
function forTheEar(text, language, addresses) {
  let words = text
  for (const [long, short] of SHORTER) words = words.replace(long, short)
  for (const address of addresses) {
    // Genie may repeat an address that the person typed. Other people may be listening.
    const place = language === 'hinglish' ? 'aapka address' : 'your address'
    if (address?.trim()) words = words.replace(exactly(address.trim()), place)
  }
  words = words
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1') // [words](link)
    .replace(/(?:https?:\/\/|www\.)\S+/gi, '')
  return withoutSymbols(withoutBrackets(words), language)
}

function withoutBrackets(text) {
  const names = text.match(new RegExp(CAPITALS, 'g')) ?? []
  let words = text
    .replace(new RegExp(`(${CAPITALS})(?:${SIZE})+`, 'g'), (all, name) =>
      names.filter((one) => one === name).length > 1 ? sizeFirst(all) : name,
    )
    .replace(new RegExp(SIZE, 'gi'), '')
  if (/Did you mean|Kya aapka matlab/.test(words)) {
    // "(Chaat, rated 4.2, closed right now)"
    words = words.replace(/ \([^()]*, rated [0-9.]+(, closed right now)?\)/g, '$1')
  }
  return words
    .replace(/\s*\(([^()]*)\)(?=\s+[A-Za-z0-9])/g, ', $1,')
    .replace(/\s*\(([^()]*)\)/g, ', $1')
}

function withoutSymbols(text, language) {
  const isHinglish = language === 'hinglish'
  const words = text
    .replace(/^\s*[-•*–—]\s+/, '') // a list
    .replace(/₹\s?([0-9]+(?:,[0-9]{2,3})*)/g, (_, amount) => `${amount.replaceAll(',', '')} rupees`)
    .replaceAll(' rupees budget', ' rupee budget')
    // A rating or a spice
    .replace(/([0-9.]*[0-9]) ?\/ ?(5|10)\b/g, isHinglish ? '$2 mein se $1' : '$1 out of $2')
    .replace(/([0-9]) ?%/g, '$1 percent')
    .replace(/\s*&\s*/g, isHinglish ? ' aur ' : ' and ')
    .replace(/([0-9]) ?[–—] ?([0-9])/g, '$1-$2')
    .replace(/\s*[–—]\s*|\s+-\s+/g, ', ')
    .replace(/([0-9]):([0-9])/g, '$1 $2') // 1:30 PM
    .replace(/\s*[:;]/g, ',')
    .replace(/[^\p{L}\p{N}\s.,?!'’\u0900-\u097F-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .replace(/ (?=[.,?!])/g, '')
    .replace(/,+(?=[.,?!])/g, '')
    .replace(/^[\s.,]+|[\s,]+$/g, '')
  return !words || '.?!।'.includes(words.at(-1)) ? words : `${words}.`
}

// Only whole words, and never the number of a price.
function exactly(address) {
  const words = address.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(?<![\\p{L}\\p{N}₹,.])${words}(?![\\p{L}\\p{N}])`, 'giu')
}
