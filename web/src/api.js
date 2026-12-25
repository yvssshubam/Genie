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
  const answer = await response.json().catch(() => null)
  if (!response.ok) {
    throw answer?.code ? answer : { code: 'SERVER_ERROR', message: 'Something went wrong. Please try again.' }
  }
  return answer
}
