import { useSyncExternalStore } from 'react'

const LAPTOP = '(min-width: 820px)' // the same width as in menu.css

export const isWide = () => window.matchMedia(LAPTOP).matches

export function useIsWide() {
  return useSyncExternalStore((onChange) => {
    const list = window.matchMedia(LAPTOP)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, isWide)
}
