import { useState } from 'react'
import { canSpeak, speak, stopSpeaking } from './speak.js'

const KEY = 'twiggy-speaks'

// A browser can refuse to save it, or to read it. Then the speaker is off again next time.
function wasOn() {
  try {
    return window.localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

function remember(isOn) {
  try {
    if (isOn) window.localStorage.setItem(KEY, '1')
    else window.localStorage.removeItem(KEY)
  } catch {
    // nothing is lost
  }
}

// The speaker button: off at first, and remembered in this browser.
// `toggle` is undefined where the browser can't speak. Then there is no button.
export function useSpeaker() {
  const [isOn, setIsOn] = useState(() => canSpeak && wasOn())

  // `answer` is what is on the screen now: { text, language } or null. Switching on reads it.
  function toggle(answer) {
    setIsOn(!isOn)
    remember(!isOn)
    if (isOn) stopSpeaking()
    else if (answer) speak(answer.text, answer.language)
  }

  return { isOn, toggle: canSpeak ? toggle : undefined }
}
