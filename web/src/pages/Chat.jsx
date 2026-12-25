import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import ChatBox from '../chat/ChatBox.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import { goTo } from '../navigation.js'
import Problem from '../Problem.jsx'

// Loads the saved chat first. The chat box then starts with its messages.
export default function Chat({ user, choices, loadUser, cart, setCart, loadCart }) {
  const [page, setPage] = useState(null)
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    callServer('GET', '/api/chat').then(setPage).catch(setProblem)
  }, [])

  async function startNewChat() {
    setProblem(null)
    try {
      setPage(await callServer('POST', '/api/chat/new'))
      goTo('/')
    } catch (error) {
      setProblem(error)
    }
  }

  return (
    <>
      {page ? <Problem problem={problem} /> : problem && <LoadProblem problem={problem} />}
      {page ? (
        // The key makes a new, empty box for a new chat.
        <ChatBox
          key={page.conversation_id}
          firstPage={page}
          user={user}
          choices={choices}
          cart={cart}
          setCart={setCart}
          loadCart={loadCart}
          loadUser={loadUser}
          onNewChat={startNewChat}
        />
      ) : (
        !problem && <Loading />
      )}
    </>
  )
}
