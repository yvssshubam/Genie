// React shows the name as plain text, so typed code never runs.
export default function NameField({ name, setName }) {
  return (
    <label className="field">
      Your name
      <input
        required
        maxLength={50}
        autoComplete="name"
        value={name}
        onChange={(event) => setName(event.target.value)}
      />
    </label>
  )
}
