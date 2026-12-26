const EVERY = 3000 // milliseconds
const pause = (time) => new Promise((resolve) => setTimeout(resolve, time))

// Reads something from the server until it works, or `times` times. isGone: nobody needs it any more.
export async function keepTrying(read, { times = Infinity, wait = pause, isGone = () => false } = {}) {
  for (let number = 1; ; number++) {
    try {
      return await read()
    } catch (error) {
      if (number >= times) throw error
    }
    await wait(EVERY)
    if (isGone()) return undefined
  }
}
