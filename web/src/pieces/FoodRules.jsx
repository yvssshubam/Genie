const DIETS = ['Vegetarian', 'Non-vegetarian', 'Jain']
const ALLERGIES = ['Peanut', 'Tree nuts', 'Dairy', 'Gluten', 'Egg', 'Soy', 'Shellfish']

// The food rules form: on the cover after sign up, and on "Your food rules".
//
// rules: { diet, allergies: ['Peanut'], hasNoAllergies, isSkipped, city, budget, address }
// The restaurants' lists have only these seven allergies, so there is no box for others.
// onChange gets the changed part, for example { diet: 'Jain' }
// onFindMe: "Find me" beside the city. placeNote: what came out of it.
export default function FoodRules({ rules, cities, onChange, canSkip, onFindMe, placeNote }) {
  const toggle = (allergy) =>
    onChange({
      allergies: rules.allergies.includes(allergy) ? rules.allergies.filter((name) => name !== allergy) : [...rules.allergies, allergy],
      hasNoAllergies: false,
      isSkipped: false,
    })
  return (
    <>
      <div className="field-group" role="group" aria-label="What do you eat?">
        <p>What do you eat?</p>
        <div className="diets">
          {DIETS.map((diet) => (
            <Pick key={diet} isOn={rules.diet === diet} onClick={() => onChange({ diet })}>
              {diet}
            </Pick>
          ))}
        </div>
      </div>
      <div className="field-group" role="group" aria-label="Allergies">
        <p className="field-group-title">
          Allergies
          {canSkip && (
            <button type="button" className="link" aria-pressed={rules.isSkipped} onClick={() => onChange({ allergies: [], hasNoAllergies: false, isSkipped: !rules.isSkipped })}>
              {rules.isSkipped ? 'Skipped' : 'Skip'}
            </button>
          )}
        </p>
        <div className="allergies">
          <Pick isOn={rules.hasNoAllergies} onClick={() => onChange({ allergies: [], hasNoAllergies: !rules.hasNoAllergies, isSkipped: false })}>
            No allergies
          </Pick>
          {ALLERGIES.map((allergy) => (
            <Pick key={allergy} isOn={rules.allergies.includes(allergy)} onClick={() => toggle(allergy)}>
              {allergy}
            </Pick>
          ))}
        </div>
      </div>
      <div className="two-fields">
        <div className="field">
          <p className="field-group-title">
            <label htmlFor="city">City</label>
            <button type="button" className="link" onClick={onFindMe}>
              Find me
            </button>
          </p>
          <select id="city" required value={rules.city} onChange={(event) => onChange({ city: event.target.value })}>
            {!rules.city && <option value="">Choose</option>}
            {cities.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </div>
        <Field label="Budget (optional)" inputMode="numeric" value={rules.budget} onChange={(budget) => onChange({ budget })} />
      </div>
      {placeNote && (
        <p className="small" role="status">
          {placeNote}
        </p>
      )}
      <Field label="Address (optional)" maxLength={300} autoComplete="street-address" value={rules.address} onChange={(address) => onChange({ address })} />
    </>
  )
}

export function Field({ label, onChange, ...input }) {
  return (
    <label className="field">
      {label}
      <input {...input} onChange={(event) => onChange(event.target.value)} />
    </label>
  )
}

function Pick({ isOn, onClick, children }) {
  return (
    <button type="button" className="pick" aria-pressed={isOn} onClick={onClick}>
      {children}
    </button>
  )
}
