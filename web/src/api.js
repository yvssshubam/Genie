// Calls our own server. A failed call throws the server's answer: { code, message, ... }.
export async function callServer(method, path, body) {
  let response
  try {
    response = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw { code: 'NO_CONNECTION', message: 'Could not reach Twiggy. Please try again.' }
  }
  const answer = await response.json().catch(() => null)
  if (!response.ok) {
    throw answer?.code ? answer : { code: 'SERVER_ERROR', message: 'Something went wrong. Please try again.' }
  }
  return answer
}
