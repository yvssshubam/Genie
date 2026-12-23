// Diet, allergies and budget. Used on the setup page and on the food rules page.
export default function RulesFields({ choices, rules, setRules, allergyNote }) {
  const { diet, allergens, others, noAllergies, budget } = rules

  function change(newValues) {
    setRules({ ...rules, ...newValues })
  }

  function toggle(name) {
    change({
      allergens: allergens.includes(name)
        ? allergens.filter((item) => item !== name)
        : [...allergens, name],
    })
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
        <label className="choice">
          <input
            type="checkbox"
            checked={noAllergies}
            onChange={() => change({ noAllergies: !noAllergies })}
          />
          I have no allergies
        </label>
        {choices.allergens.map(({ value, label }) => (
          <label key={value} className="choice">
            <input
              type="checkbox"
              disabled={noAllergies}
              checked={!noAllergies && allergens.includes(value)}
              onChange={() => toggle(value)}
            />
            {label}
          </label>
        ))}
        <label>
          Anything else
          <input
            maxLength={100}
            disabled={noAllergies}
            placeholder="For example: sesame, mustard"
            value={noAllergies ? '' : others}
            onChange={(event) => change({ others: event.target.value })}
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
