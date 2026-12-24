// The food rules as the form holds them. Nothing is ticked for a new person: diet and
// "no allergies" are never assumed. profile.allergens is null when the question was skipped.
// An allergen without a chip, such as fish, goes to the text box, so saving never loses it.
export function rulesFrom(profile, choices) {
  const { diet = null, allergens = null, other_allergies = [], budget = null } = profile ?? {}
  const hasChip = (name) => choices.allergens.some(({ value }) => value === name)
  const known = allergens ?? []
  return {
    diet,
    allergens: known.filter(hasChip),
    others: [...known.filter((name) => !hasChip(name)), ...other_allergies].join(', '),
    noAllergies: allergens !== null && allergens.length === 0 && other_allergies.length === 0,
    budget: budget ?? '',
  }
}

// The same rules as the server wants them.
export function rulesToSend({ diet, allergens, others, noAllergies, budget }) {
  return {
    diet,
    no_allergies: noAllergies,
    allergies: [...allergens, others],
    budget: budget === '' ? null : Number(budget),
  }
}
