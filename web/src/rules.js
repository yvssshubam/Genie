// The food rules as the form holds them. Nothing is ticked for a new person: diet and
// "no allergies" are never assumed. profile.allergens is null when the question was skipped.
export function rulesFrom(profile) {
  const { diet = null, allergens = null, other_allergies = [], budget = null } = profile ?? {}
  return {
    diet,
    allergens: allergens ?? [],
    others: other_allergies.join(', '),
    noAllergies: allergens !== null && allergens.length === 0 && other_allergies.length === 0,
    budget: budget ?? '',
  }
}

// The same rules as the server wants them.
export function rulesToSend({ diet, allergens, others, noAllergies, budget }) {
  return {
    diet,
    no_allergies: noAllergies,
    allergies: noAllergies ? [] : [...allergens, others],
    budget: budget === '' ? null : Number(budget),
  }
}
