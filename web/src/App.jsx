import { useCallback, useEffect, useRef, useState } from 'react'
import { callServer } from './api.js'
import Approve from './browse/Approve.jsx'
import FoodRulesPage, { AddressPage } from './browse/FoodRulesPage.jsx'
import Keys from './browse/Keys.jsx'
import OrdersPage from './browse/OrdersPage.jsx'
import PlainPage, { Message, OfflinePage } from './browse/PlainPage.jsx'
import Restaurant from './browse/Restaurant.jsx'
import Restaurants from './browse/Restaurants.jsx'
import AskName from './cover/AskName.jsx'
import LogIn from './cover/LogIn.jsx'
import SetUp from './cover/SetUp.jsx'
import SignUp from './cover/SignUp.jsx'
import MenuSide from './menu/MenuSide.jsx'
import { goTo, usePath } from './navigation.js'
import { minutesLeft } from './orderStatus.js'
import { turnPage } from './pieces/pageTurn.js'
import Table from './pieces/Table.jsx'
import { useLiveOrders } from './useOrders.js'

async function fetchUser() {
  try {
    return await callServer('GET', '/api/me')
  } catch (error) {
    if (error.code === 'NOT_LOGGED_IN') return null
    throw error
  }
}

// The first page and the saved chat. The menu opens only when both are there.
async function fetchStart() {
  const [first, chat] = await Promise.all([callServer('GET', '/api/menu'), callServer('GET', '/api/chat')])
  return { first, chat }
}

// The Menu side lies on the table. All other pages after the login are plain white ones.
const ON_THE_TABLE = ['', 'chat', 'cuisine', 'cart']
const PLAIN = ['restaurants', 'orders', 'food-rules', 'setup', 'address', 'keys', 'approve']

export default function App() {
  const path = usePath()
  const table = useRef(null)
  const [choices, setChoices] = useState(null) // what the forms offer
  const [user, setUser] = useState(null) // null: not logged in
  const [cart, setCart] = useState(null)
  const [start, setStart] = useState(null) // { first, chat }
  const [newName, setNewName] = useState('') // from the sign-up page, for the page after it
  const [ready, setReady] = useState(false)
  const [loadProblem, setLoadProblem] = useState(null)

  const [, section, id] = path.split('/')
  const hasProfile = Boolean(user?.profile)
  const isStatus = section === 'orders' && Boolean(id)
  const isMenuSide = isStatus || ON_THE_TABLE.includes(section)
  const { live, now, loadOrders } = useLiveOrders(hasProfile)

  const loadUser = useCallback(async () => {
    const newUser = await fetchUser()
    setUser(newUser)
    return newUser
  }, [])

  const loadCart = useCallback(async () => {
    const newCart = await callServer('GET', '/api/cart')
    setCart(newCart)
    return newCart
  }, [])

  useEffect(() => {
    Promise.all([callServer('GET', '/api/choices').then(setChoices), loadUser()])
      .catch(setLoadProblem)
      .finally(() => setReady(true))
  }, [loadUser])

  // Again on each page: Claude or Cursor may have changed the cart. A problem here only means that
  // the cart button is old. The pages that need the cart say it themselves.
  useEffect(() => {
    if (hasProfile) loadCart().catch(() => {})
  }, [hasProfile, path, loadCart])

  // The menu is read again each time the person comes back to it, so it always fits the food rules.
  const needsStart = hasProfile && isMenuSide && !start
  useEffect(() => {
    if (needsStart) fetchStart().then(setStart).catch(setLoadProblem)
  }, [needsStart])
  useEffect(() => {
    if (!isMenuSide) setStart(null)
  }, [isMenuSide])

  // After the login or the food rules: the cover turns, and the menu lies open.
  async function openTheMenu() {
    const [newUser, newStart] = await Promise.all([fetchUser(), fetchStart()])
    turnPage(table.current, () => {
      setUser(newUser)
      setStart(newStart)
      goTo('/')
    })
  }

  async function logOut() {
    await callServer('POST', '/api/logout')
    setUser(null)
    setCart(null)
    setStart(null)
    goTo('/login')
  }

  async function startDemo() {
    await callServer('POST', '/api/demo')
    await loadUser()
    goTo('/setup')
  }

  if (!ready) return <Table />
  if (loadProblem) return <OfflinePage problem={loadProblem} />

  // ---------- the cover ----------

  const onTheTable = (page) => (
    <Table ref={table} isSet={hasProfile && isStatus}>
      {page}
    </Table>
  )
  const knowsThePage = isMenuSide || PLAIN.includes(section) || ['login', 'signup'].includes(section)
  if (!knowsThePage) return <Message title="This page is not here" button="Back to the menu" to="/" />
  const covers = { loadUser, openTheMenu, onDemo: startDemo }
  if (section === 'signup' || (!user && path === '/')) {
    return onTheTable(<SignUp {...covers} onName={setNewName} />)
  }
  if (section === 'login' || !user) return onTheTable(<LogIn {...covers} />)
  if (!hasProfile) {
    return onTheTable(
      <SetUp choices={choices} user={user} newName={newName} openTheMenu={openTheMenu} onLogOut={logOut} />,
    )
  }
  if (!user.name) return onTheTable(<AskName loadUser={loadUser} />)

  // ---------- the menu ----------

  if (isMenuSide) {
    return onTheTable(
      start && (
        <MenuSide
          path={path}
          table={table}
          start={start}
          user={user}
          choices={choices}
          cart={cart}
          loadCart={loadCart}
          loadUser={loadUser}
          orders={{ live, now, loadOrders }}
        />
      ),
    )
  }

  // ---------- the plain pages ----------

  if (section === 'approve') {
    return <Approve key={id} previewId={id} loadUser={loadUser} loadCart={loadCart} loadOrders={loadOrders} />
  }
  const isBrowse = section === 'restaurants'
  const next = live[0]
  const plain = (page, isNarrow = true) => (
    <PlainPage
      side={isBrowse ? 'browse' : ''}
      isNarrow={isNarrow}
      cart={isBrowse && cart?.item_count > 0 ? { count: cart.item_count, total: cart.total } : null}
      minutes={next && minutesLeft(next, now)}
      onTrack={() => goTo(`/orders/${next.order_id}`)}
    >
      {page}
    </PlainPage>
  )
  const forCart = { cart, setCart }
  if (isBrowse) {
    return plain(id ? <Restaurant key={id} restaurantId={id} {...forCart} /> : <Restaurants {...forCart} />, false)
  }
  if (section === 'orders') return plain(<OrdersPage now={now} />)
  if (section === 'keys') return plain(<Keys />)
  const forRules = { choices, user, loadUser, loadCart }
  if (section === 'address') return plain(<AddressPage {...forRules} />)
  return plain(<FoodRulesPage {...forRules} cart={cart} onLogOut={logOut} />)
}
