import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import ChatBox from '../chat/ChatBox.jsx'
import Problem from '../Problem.jsx'

// Loads the saved chat first. The chat box then starts with its messages.
export default function Chat({ loadUser }) {
  const [page, setPage] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', '/api/chat').then(setPage).catch(setProblem)
  }, [])

  async function startNewChat() {
    setProblem(null)
    try {
      setPage(await callServer('POST', '/api/chat/new'))
    } catch (error) {
      setProblem(error)
    }
  }

  return (
    <>
      <h1>Genie</h1>
      <Problem problem={problem} />
      {page ? (
        // The key makes a new, empty box for a new chat.
        <ChatBox
          key={page.conversation_id}
          firstPage={page}
          loadUser={loadUser}
          onNewChat={startNewChat}
        />
      ) : (
        !problem && <p>Loading...</p>
      )}
    </>
  )
}
