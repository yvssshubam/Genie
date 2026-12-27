// The sentences that the page itself says in the green box. In a Hinglish chat they are Hinglish
// too. Buttons and titles stay English, only the weather offer has its own button in both.

const ENGLISH = {
  and: ' and ',
  first: 'What do you feel like eating?',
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
  emptyNow: 'Your cart is empty now.', // the same words as in cart_truth.py
  cartStays: 'Your cart is still here.',
  startOverHint: 'Your cart stays as it is.',
  showAgain: (allergies) => `I don’t leave out ${allergies} any more.`,
  // the weather offer: a reason to ask, and never a claim about a dish
  rain: (city) => `It’s raining in ${city}. Something spicy?`,
  cold: (city, degrees) => `It’s ${degrees}° in ${city}. Something spicy?`,
  hot: (city, degrees) => `It’s ${degrees}° in ${city}. Something mild?`,
  'Something spicy': 'Find something spicy',
  'Something mild': 'Find something mild',
  // only read aloud
  total: (amount) => `The total is ₹${amount}.`,
  tapToOrder: 'Tap the button to place the order.',
}

const HINGLISH = {
  and: ' aur ',
  first: 'Kya khane ka mann hai?',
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
  rain: (city) => `${city} mein baarish ho rahi hai. Kuch teekha?`,
  cold: (city, degrees) => `${city} mein ${degrees}° hai. Kuch teekha?`,
  hot: (city, degrees) => `${city} mein ${degrees}° hai. Kuch kam teekha?`,
  'Something spicy': 'Kuch teekha dikhao',
  'Something mild': 'Kuch kam teekha dikhao', // typed, it does the same: KAM_TEEKHA in shortcuts.py
  total: (amount) => `Total ₹${amount} hai.`,
  tapToOrder: 'Order karne ke liye button dabaiye.',
}

export const talkLines = (language) => (language === 'hinglish' ? HINGLISH : ENGLISH)
