import { useEffect, useState } from 'react'

// A very small router: the page is chosen by the path in the address bar.
// isInPlace: the browser's Back button skips the page before.
export function goTo(path, { isInPlace = false } = {}) {
  if (isInPlace) window.history.replaceState(null, '', path)
  else window.history.pushState(null, '', path)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function usePath() {
  const [path, setPath] = useState(window.location.pathname)
  useEffect(() => {
    const update = () => setPath(window.location.pathname)
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])
  return path
}
