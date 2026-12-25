// The opening of the site: the closed menu lands on the table, and opens when the dishes are here.
// It plays once per visit. index.html starts it before any other code is loaded.
const LAND_MS = 200 // what is left of the landing may take this long once the dishes are here

export const startsClosed = document.documentElement.dataset.start === 'closed'

// React's cover takes over from the one in index.html, and its landing goes on from the same place.
const first = document.querySelector('.first-look .cover')?.getAnimations()[0]
let landingSince = first ? performance.now() - first.currentTime : null

// The `ref` of each cover. Only the first one lands. The next ones go on from there, or lie still.
export function land(cover) {
  const landing = cover?.getAnimations()[0]
  if (!landing) return
  landingSince ??= performance.now()
  landing.currentTime = performance.now() - landingSince
}

// After a log-out the menu is put down again.
export function landAgain() {
  landingSince = null
}

// Waits until the closed menu lies still. The rest of the landing goes faster, so nobody waits.
export async function hasLanded(table) {
  const landing = table.querySelector('.cover')?.getAnimations()[0]
  if (landing?.playState !== 'running') return
  const left = landing.effect.getComputedTiming().endTime - landing.currentTime
  if (left > LAND_MS) landing.updatePlaybackRate(left / LAND_MS)
  await landing.finished.catch(() => {})
}

// index.html reads both. A browser can refuse to save them: then the opening only plays again.
function remember(storage, key, isOn) {
  try {
    if (isOn) window[storage].setItem(key, '1')
    else window[storage].removeItem(key)
  } catch {
    // nothing is lost
  }
}
export const rememberOpened = () => remember('sessionStorage', 'twiggy-opened', true)
export const rememberLogin = (isIn) => remember('localStorage', 'twiggy-in', isIn)
