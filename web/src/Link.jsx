import { goTo } from './navigation.js'

// A normal link that changes the page without loading the whole site again.
export default function Link({ to, children, ...others }) {
  function follow(event) {
    // Leave "open in a new tab" to the browser.
    if (event.ctrlKey || event.metaKey || event.shiftKey) return
    event.preventDefault()
    goTo(to)
  }
  return (
    <a href={to} onClick={follow} {...others}>
      {children}
    </a>
  )
}
