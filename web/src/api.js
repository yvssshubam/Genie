const noConnection = () => ({ code: 'NO_CONNECTION', message: 'Could not reach Twiggy. Please try again.' })

// index.html asked for the first answers before this code was here. Each one is used once, and none
// after a change such as a login.
function takeEarly(method, path) {
  if (method !== 'GET') window.early = {}
  const answer = window.early?.[path]
  if (answer) delete window.early[path]
  return answer
}

// Gives up after some time, so the first page never waits forever.
export function within(milliseconds, promise) {
  let timer
  const tooLate = new Promise((_, reject) => {
    timer = setTimeout(() => reject(noConnection()), milliseconds)
  })
  return Promise.race([promise, tooLate]).finally(() => clearTimeout(timer))
}

// Calls our own server. A failed call throws the server's answer: { code, message, ... }.
export async function callServer(method, path, body) {
  let response
  try {
    response = await (takeEarly(method, path) ?? fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    }))
  } catch {
    window.early = {} // the others failed too, and "Try again" must really ask
    throw noConnection()
  }
  return readAnswer(response)
}

async function readAnswer(response) {
  const answer = await response.json().catch(() => null)
  if (!response.ok) {
    throw answer?.code ? answer : { code: 'SERVER_ERROR', message: 'Something went wrong. Please try again.' }
  }
  return answer
}

// Genie's newest answer as sound. `answer` only says which one: { conversation_id, message_id,
// preview_id }. The server makes the words itself.
export async function loadVoice(answer) {
  const headers = { 'Content-Type': 'application/json' }
  const response = await fetch('/api/voice/answer', { method: 'POST', headers, body: JSON.stringify(answer) })
  return response.ok ? response.blob() : readAnswer(response)
}

const LONGEST_WAIT = 15_000 // milliseconds. Then the person may better say it again

// Sends a spoken message (a WAV file), and gets { text, is_cut }. The server keeps nothing of it.
export function sendSound(sound, signal) {
  const headers = { 'Content-Type': 'audio/wav' }
  return within(LONGEST_WAIT, fetch('/api/voice/words', { method: 'POST', headers, body: sound, signal }).then(readAnswer))
}
