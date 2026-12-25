// Diet, allergies and budget. Used on the setup page and on the food rules page.
export default function RulesFields({ choices, rules, setRules }) {
  const { diet, allergens, noAllergies, budget } = rules

  function change(newValues) {
    setRules({ ...rules, ...newValues })
  }

  function toggle(name) {
    change({
      noAllergies: false,
      allergens: allergens.includes(name)
        ? allergens.filter((item) => item !== name)
        : [...allergens, name],
    })
  }

  function toggleNoAllergies() {
    change(noAllergies ? { noAllergies: false } : { noAllergies: true, allergens: [] })
  }

  return (
    <>
      <fieldset>
        <legend>What do you eat?</legend>
        <div className="diets">
          {choices.diets.map(({ value, label }) => (
            <label key={value} className="diet">
              <input
                type="radio"
                name="diet"
                required
                checked={diet === value}
                onChange={() => change({ diet: value })}
              />
              <span className={value === 'nonveg' ? 'veg-mark non-veg' : 'veg-mark'} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>
          Any allergies? <span className="small">You can skip this.</span>
        </legend>
        <div className="chips">
          {choices.allergens.map(({ value, label }) => (
            <Chip
              key={value}
              label={label}
              checked={allergens.includes(value)}
              onChange={() => toggle(value)}
            />
          ))}
          <Chip label="No allergies" checked={noAllergies} onChange={toggleNoAllergies} />
        </div>
        <p className="small">We can only check these seven.</p>
      </fieldset>
      <label className="field">
        Usual budget for one order, in ₹ (you can leave this empty)
        <input
          type="number"
          min="1"
          step="1"
          value={budget}
          onChange={(event) => change({ budget: event.target.value })}
        />
      </label>
    </>
  )
}

// A real checkbox under the chip's look, so Tab, Space and screen readers work by themselves.
function Chip({ label, checked, onChange }) {
  return (
    <label className="chip">
      <input type="checkbox" checked={checked} onChange={onChange} />
      <span>{label}</span>
    </label>
  )
}
