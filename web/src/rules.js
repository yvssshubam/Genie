// The food rules as the form holds them: see pieces/FoodRules.jsx. Nothing is ticked for a new
// person: the diet and "No allergies" are never assumed. The form has labels, such as "Tree nuts",
// and the server has its own values. `choices` is the server's list of both.
export const emptyRules = {
  diet: '',
  allergies: [],
  hasNoAllergies: false,
  isSkipped: false,
  city: '',
  budget: '',
  address: '',
  point: null, // where the person is now, when they tapped "Find me"
}

const labelOf = (list, value) => list.find((one) => one.value === value)?.label ?? value
const valueOf = (list, label) => list.find((one) => one.label === label)?.value ?? label

// The saved profile. `allergens` is null when the question was skipped.
export function savedRules(profile, choices) {
  return {
    ...emptyRules,
    diet: labelOf(choices.diets, profile.diet),
    allergies: (profile.allergens ?? []).map((name) => labelOf(choices.allergens, name)),
    hasNoAllergies: profile.allergens?.length === 0,
    city: profile.city,
    budget: String(profile.budget ?? ''),
    address: profile.address_text ?? '',
  }
}

// The same rules as the server wants them.
export function rulesOf(rules, choices) {
  const budget = rules.budget.replace(/[₹,\s]/g, '')
  if (!/^\d*$/.test(budget)) throw { message: 'Please write the budget as a number, such as 500.' }
  return {
    diet: valueOf(choices.diets, rules.diet),
    no_allergies: rules.hasNoAllergies,
    allergies: rules.allergies.map((label) => valueOf(choices.allergens, label)),
    budget: budget === '' ? null : Number(budget),
  }
}

// `without`: which point to use when "Find me" was not tapped. "keep" leaves the saved one.
export function placeOf({ city, address, point }, without) {
  const place = { city, address_text: address }
  return point ? { ...place, point: 'device', ...point } : { ...place, point: without }
}

// The saved rules in one line: "Vegetarian, no peanut".
export function rulesInWords(profile, choices) {
  const allergens = (profile.allergens ?? []).map(
    (name) => `no ${labelOf(choices.allergens, name).toLowerCase()}`,
  )
  return [labelOf(choices.diets, profile.diet), ...allergens].join(', ')
}
