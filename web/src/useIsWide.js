import { useSyncExternalStore } from 'react'

const LAPTOP = '(min-width: 820px)' // the same width as in menu.css

export function useIsWide() {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia(LAPTOP)
      list.addEventListener('change', onChange)
      return () => list.removeEventListener('change', onChange)
    },
    () => window.matchMedia(LAPTOP).matches,
  )
}
