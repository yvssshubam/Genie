// The sentences that the page itself says in the green box.

// The first page is always in English, also when the chat before was in Hinglish.
export const FIRST_PAGE = {
  placeholder: 'What do you feel like eating?',
  shortPlaceholder: 'What do you feel like?', // on a phone, where the long one doesn't fit
  emptyNow: 'Your cart is empty now.', // the same words as in cart_truth.py
  // the heading without a weather offer: see mealTime.js
  breakfast: 'Up for some breakfast?',
  lunch: 'Up for some lunch?',
  snack: 'Up for a snack?',
  dinner: 'Up for some dinner?',
  hungry: 'Hungry?',
  // the weather offer: a reason to ask, and never a claim about a dish
  rain: (city) => `It’s raining in ${city}. Something spicy?`,
  cold: (city, degrees) => `It’s ${degrees}° in ${city}. Something spicy?`,
  hot: (city, degrees) => `It’s ${degrees}° in ${city}. Something mild?`,
  // its button. A tap sends exactly these words: FIXED in shortcuts.py knows them
  'Something spicy': 'Show me something spicy',
  'Something mild': 'Show me something mild',
}

// The other sentences are Hinglish in a Hinglish chat. Buttons and titles stay English.
const ENGLISH = {
  and: ' and ',
  pick: 'Pick a dish, or tell me more',
  change: 'Pick one, or change anything',
  more: 'Anything else with that?',
  working: 'One moment',
  looking: (count) => `Looking through ${count} open restaurants`,
  need: (name) => `Need anything, ${name}?`,
  also: (name) => `Want something else too, ${name}?`,
  cancelled: 'Shall I find you something else?',
  delivered: 'Enjoy your meal. Something sweet after?',
  oneRestaurant: (cart) => `Your order is from ${cart}. One order comes from one restaurant.`,
  startNew: (dish, restaurant) => `Start a new one with ${dish} from ${restaurant}?`,
  tapSend: 'Tap Send to place the order',
  save: (allergies) => `You mentioned ${allergies}. Save this?`,
  startOver: 'Sure, what do you feel like now?',
  emptyNow: FIRST_PAGE.emptyNow,
  cartStays: 'Your cart is still here.',
  startOverHint: 'Your cart stays as it is.',
  showAgain: (allergies) => `I don’t leave out ${allergies} any more.`,
  // only read aloud
  total: (amount) => `The total is ₹${amount}.`,
  tapToOrder: 'Tap the button to place the order.',
}

const HINGLISH = {
  and: ' aur ',
  pick: 'Dish chuniye, ya aur bataiye',
  change: 'Ek chuniye, ya kuch bhi badaliye',
  more: 'Iske saath kuch aur?',
  working: 'Ek minute',
  looking: (count) => `${count} khule restaurants mein dekh rahe hain`,
  need: (name) => `Kuch chahiye, ${name}?`,
  also: (name) => `Kuch aur bhi chahiye, ${name}?`,
  cancelled: 'Kuch aur dhoondhoon?',
  delivered: 'Khane ka maza lijiye. Baad mein kuch meetha?',
  oneRestaurant: (cart) => `Aapka order ${cart} se hai. Ek order ek hi restaurant se aata hai.`,
  startNew: (dish, restaurant) => `${restaurant} se ${dish} ke saath naya order shuru karein?`,
  tapSend: 'Order karne ke liye Send dabaiye',
  save: (allergies) => `Aapne ${allergies} bataya. Save karoon?`,
  startOver: 'Theek hai, ab kya khane ka mann hai?',
  emptyNow: 'Aapka cart ab khaali hai.',
  cartStays: 'Aapka cart waise hi hai.',
  startOverHint: 'Aapka cart waise hi rahega.',
  showAgain: (allergies) => `Ab ${allergies} wali dishes bhi dikhengi.`,
  total: (amount) => `Total ₹${amount} hai.`,
  tapToOrder: 'Order karne ke liye button dabaiye.',
}

export const talkLines = (language) => (language === 'hinglish' ? HINGLISH : ENGLISH)
