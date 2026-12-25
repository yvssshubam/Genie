import Icon from './Icon.jsx'

// A page with nothing to show: a round icon, one line, and what to do next.
export default function Empty({ icon, title, children }) {
  return (
    <div className="empty">
      <span className="empty-mark">
        <Icon name={icon} size={34} />
      </span>
      <h2 className="section-title">{title}</h2>
      {children}
    </div>
  )
}
