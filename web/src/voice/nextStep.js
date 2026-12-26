// What happens with the words when the microphone is off again.
//   'send'   now, without a tap
//   'order'  they are a yes to the order that waits. They stay in the box until the person taps Send
//   'keep'   they stay in the box
// `isFinished`: the person fell silent, and didn't tap the microphone. isYes(text) asks our server,
// which has the only list of the words that count as a yes.
export async function nextStep({ text, isFinished, orderWaits, isYes }) {
  if (orderWaits) {
    try {
      if (await isYes(text)) return 'order'
    } catch {
      return 'keep' // it may be a yes, so it is not sent by itself
    }
  }
  return isFinished ? 'send' : 'keep'
}
