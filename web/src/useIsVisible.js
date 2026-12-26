import { useSyncExternalStore } from 'react'

function onChange(tell) {
  document.addEventListener('visibilitychange', tell)
  return () => document.removeEventListener('visibilitychange', tell)
}

// False while the person looks at another tab, or the phone is locked.
export const useIsVisible = () => useSyncExternalStore(onChange, () => document.visibilityState === 'visible')
