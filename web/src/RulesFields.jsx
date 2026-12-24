// Diet, allergies and budget. Used on the setup page and on the food rules page.
export default function RulesFields({ choices, rules, setRules, allergyNote }) {
  const { diet, allergens, others, noAllergies, budget } = rules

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
    change(noAllergies ? { noAllergies: false } : { noAllergies: true, allergens: [], others: '' })
  }

  return (
    <>
      <fieldset>
        <legend>What do you eat?</legend>
        {choices.diets.map(({ value, label }) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name="diet"
              required
              checked={diet === value}
              onChange={() => change({ diet: value })}
            />
            {label}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>What are you allergic to?</legend>
        {allergyNote && <p>{allergyNote}</p>}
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
        <label>
          Anything else
          <input
            maxLength={100}
            placeholder="For example: sesame, mustard"
            value={others}
            onChange={(event) => change({ others: event.target.value, noAllergies: false })}
          />
        </label>
      </fieldset>
      <label>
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
