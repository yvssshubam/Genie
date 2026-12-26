// Reads Genie's text line by line, so that dishes can be shown as cards with a picture.
// Our server writes each dish as one fixed line: dish_line() in app/genie/words.py. Both must have
// the same form: tests/test_dish_cards.py checks it. A line that doesn't fit stays plain text.
const DISH_LINE =
  /^(\d+)\. (.+), ₹(\d+)\. Spice (\d), about (\d+) min\. (Contains egg\. )?From (.+), a (.+) restaurant rated ([\d.]+)\. Dish rated ([\d.]+)\.(?: (.+))?$/

function readDish(line) {
  const found = line.match(DISH_LINE)
  if (!found) return null
  const [, number, name, price, spice, minutes, egg, place, cuisine, placeRating, rating, reason] =
    found
  return { number, name, price, spice, minutes, hasEgg: Boolean(egg), place, cuisine, placeRating, rating, reason }
}

// The answer in blocks: { kind: 'dishes', dishes } for dishes that stand together, and
// { kind: 'allergy' | 'done' | 'text', text } for each other line. In a Hinglish chat the words come
// from app/policy/in_hinglish.py.
export function blocksOf(text) {
  const blocks = []
  for (const line of text.split('\n').filter((one) => one.trim())) {
    const dish = readDish(line)
    if (dish && blocks.at(-1)?.kind === 'dishes') blocks.at(-1).dishes.push(dish)
    else if (dish) blocks.push({ kind: 'dishes', dishes: [dish] })
    else if (/^(No listed |Listed nahi hai: )/.test(line)) blocks.push({ kind: 'allergy', text: line })
    else if (/^(Removed|Hata diya): /.test(line)) blocks.push({ kind: 'done', text: line })
    else blocks.push({ kind: 'text', text: line })
  }
  return blocks
}

const LONGEST_TITLE = 120

// The line to show large: normally the first one. A question at the end is more important:
// "Shall I order ...?" beside an order, and "Should I save it?".
export function titleOf(blocks, asksAtEnd) {
  const lines = blocks.filter((block) => block.kind === 'text')
  const title = asksAtEnd ? lines.at(-1) : lines[0]
  return title && title.text.length <= LONGEST_TITLE ? title : null
}
