// Listens to our server for changes of the orders on their way. When the stream fails, it asks every
// 10 seconds instead, and tries the stream again after a minute. Nobody sees an error for that.
const PATH = '/api/orders/live'
const SILENT = 25_000 // milliseconds. The server says something every 15 seconds: see order_stream.py
const EVERY = 10_000
const ASKS = 6 // then the stream is tried again

// onAnswer({ orders }) is called at the start of each stream and after each change. `ask` asks once
// in the normal way, and gives a promise. Gives a function that ends all of it.
export function followOrders({ onAnswer, ask }) {
  let stream = null
  let timer = null

  function open() {
    stream = new EventSource(PATH)
    waitForMore()
    stream.onmessage = (event) => {
      waitForMore()
      onAnswer(JSON.parse(event.data))
    }
    stream.addEventListener('ping', waitForMore)
    // Our server ends each stream after 4 minutes, before Vercel would do it.
    stream.addEventListener('again', () => {
      close()
      open()
    })
    stream.onerror = askInstead
  }

  // A connection can be lost without any error.
  function waitForMore() {
    clearTimeout(timer)
    timer = setTimeout(askInstead, SILENT)
  }

  function askInstead() {
    close()
    askAgain(ASKS)
  }

  function askAgain(left) {
    if (left === 0) return open()
    ask().catch(() => {}) // the next one may work
    timer = setTimeout(() => askAgain(left - 1), EVERY)
  }

  function close() {
    clearTimeout(timer)
    stream?.close()
    stream = null
  }

  open()
  return close
}
