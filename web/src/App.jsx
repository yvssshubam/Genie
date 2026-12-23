import { useEffect, useState } from 'react'
import { callServer } from './api.js'
import Header from './Header.jsx'
import Link from './Link.jsx'
import { goTo, usePath } from './navigation.js'
import Cart from './pages/Cart.jsx'
import FoodRules from './pages/FoodRules.jsx'
import Home from './pages/Home.jsx'
import LogIn from './pages/LogIn.jsx'
import Menu from './pages/Menu.jsx'
import Restaurants from './pages/Restaurants.jsx'
import SetUpProfile from './pages/SetUpProfile.jsx'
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
    const newUser = await fetchUser()
    setUser(newUser)
    return newUser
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
    if (path === '/signup') return <SignUp loadUser={loadUser} />
    if ((path === '/setup' || path === '/food-rules') && choices) {
      if (!user) return <LogIn loadUser={loadUser} />
      // Both addresses open the page that fits: setup first, food rules after that.
      const Page = user.profile ? FoodRules : SetUpProfile
      return (
        <Page
          choices={choices}
          profile={user.profile}
          setProfile={(profile) => setUser({ ...user, profile })}
        />
      )
    }
    if (path === '/cart' || path === '/restaurants' || path.startsWith('/restaurants/')) {
      if (!user) return <LogIn loadUser={loadUser} />
      if (!user.profile) {
        return (
          <p>
            Please <Link to="/setup">set up your profile</Link> first.
          </p>
        )
      }
      if (path === '/cart') return <Cart />
      const restaurantId = path.split('/')[2]
      // The key makes a new page for each restaurant, so an old menu is never shown.
      return restaurantId ? <Menu key={restaurantId} restaurantId={restaurantId} /> : <Restaurants />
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
