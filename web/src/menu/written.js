// Was a message sent in this visit? Then the weather offer is over, also after a look around in
// Browse or a reload. A browser can refuse to remember it: then the offer only shows again.
const KEY = 'twiggy-wrote'

export function hasWritten() {
  try {
    return window.sessionStorage.getItem(KEY) !== null
  } catch {
    return false
  }
}

// `isOn` is false after a log-out: the next person may see the offer.
export function rememberWritten(isOn) {
  try {
    if (isOn) window.sessionStorage.setItem(KEY, '1')
    else window.sessionStorage.removeItem(KEY)
  } catch {
    // nothing is lost
  }
}
