// The short wishes under the talk box. Our server knows these words and searches without an AI:
// app/genie/shortcuts.py.
export const WISHES = [
  { label: 'Something spicy' },
  { label: 'Something sweet' },
  { label: 'Under ₹300' },
  { label: 'Ready in 20 minutes' },
  { label: 'Anything is fine' },
]

// Phones have less room: shorter words, and one less.
export const SHORT_WISHES = [
  { label: 'Spicy', send: 'Something spicy' },
  { label: 'Sweet', send: 'Something sweet' },
  { label: 'Under ₹300' },
  { label: 'Anything', send: 'Anything is fine' },
]

// Changes of the dishes on the page. `others` is the server's own button, if there is one.
export function changesOf(dishes, others) {
  return [
    ...(dishes.some((dish) => dish.spice > 0) ? [{ label: 'Less spicy' }] : []),
    { label: 'Cheaper' },
    { label: 'Faster' },
    ...(others ? [{ label: 'Others', send: others }] : []),
  ]
}

export const cuisinePath = (name) => `/cuisine/${name.toLowerCase().replaceAll(' ', '-')}`
