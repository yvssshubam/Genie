import { useEffect, useState } from 'react'
import { callServer } from './api.js'
import Header from './Header.jsx'
import Link from './Link.jsx'
import { goTo, usePath } from './navigation.js'
import FoodRules from './pages/FoodRules.jsx'
import Home from './pages/Home.jsx'
import LogIn from './pages/LogIn.jsx'
import SignUp from './pages/SignUp.jsx'
import Problem from './Problem.jsx'

async function fetchUser() {
  try {
    return await callServer('GET', '/api/me')
  } catch (error) {
    if (error.code === 'NOT_LOGGED_IN') return null
    throw error
  }
}

export default function App() {
  const path = usePath()
  const [choices, setChoices] = useState(null) // what the forms offer
  const [user, setUser] = useState(null) // null: not logged in
  const [ready, setReady] = useState(false)
  const [problem, setProblem] = useState(null)

  async function loadUser() {
    setUser(await fetchUser())
  }

  useEffect(() => {
    Promise.all([
      callServer('GET', '/api/choices').then(setChoices),
      fetchUser().then(setUser),
    ])
      .catch(setProblem)
      .finally(() => setReady(true))
  }, [])

  async function logOut() {
    try {
      await callServer('POST', '/api/logout')
      setUser(null)
      setProblem(null)
      goTo('/')
    } catch (error) {
      setProblem(error)
    }
  }

  function page() {
    if (!ready) return <p>Loading...</p>
    if (path === '/') return <Home user={user} />
    if (path === '/login') return <LogIn loadUser={loadUser} />
    if (path === '/signup' && choices) return <SignUp choices={choices} loadUser={loadUser} />
    if (path === '/food-rules' && choices) {
      if (!user) return <LogIn loadUser={loadUser} />
      return (
        <FoodRules
          choices={choices}
          profile={user.profile}
          setProfile={(profile) => setUser({ ...user, profile })}
        />
      )
    }
    return (
      <p>
        This page is not here. <Link to="/">Go to the first page</Link>
      </p>
    )
  }

  return (
    <>
      <Header user={user} onLogOut={logOut} />
      <main>
        <Problem problem={problem} />
        {page()}
      </main>
    </>
  )
}
