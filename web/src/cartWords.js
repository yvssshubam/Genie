// Short texts about the cart that more than one component needs.
export function cartLabel(count) {
  return count === 0 ? 'Cart, empty' : `Cart, ${count} ${count === 1 ? 'dish' : 'dishes'}`
}

export function chatAllergyLine(name) {
  return `No ${name.replaceAll('_', ' ')} (said in chat)`
}
