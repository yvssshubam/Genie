import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { callServer, within } from './api.js'
import { askWeather } from './menu/askWeather.js'
import { hasWritten, rememberWritten } from './menu/written.js'
import { goTo, usePath } from './navigation.js'
import { hasLanded, landAgain, rememberLogin, rememberOpened, startsClosed } from './opening.js'
import { minutesLeft } from './orderStatus.js'
import { ClosedMenu } from './pieces/Cover.jsx'
import { dishPicture } from './pieces/dishPicture.js'
import { turnPage } from './pieces/pageTurn.js'
import { Message, OfflinePage } from './pieces/SmallPages.jsx'
import Table from './pieces/Table.jsx'
import { isWide } from './useIsWide.js'
import { useLiveOrders } from './useOrders.js'

// The code comes in four parts: this one, the menu with the chat, the covers and the plain pages.
// The browser loads a part when its first page is opened.
const loadMenu = () => import('./menu/MenuSide.jsx')
const loadCovers = () => import('./cover/index.js')
const loadPlain = () => import('./browse/index.js')
const pageOf = (load, name) => lazy(async () => ({ default: (await load())[name] }))

const [AskName, LogIn, SetUp, SignUp] = ['AskName', 'LogIn', 'SetUp', 'SignUp'].map((name) => pageOf(loadCovers, name))
const [Admin, Approve, FoodRulesPage, AddressPage, Keys] = [
  'Admin',
  'Approve',
  'FoodRulesPage',
  'AddressPage',
  'Keys',
].map((name) => pageOf(loadPlain, name))
const [OrdersPage, PlainPage, Restaurant, Restaurants] = ['OrdersPage', 'PlainPage', 'Restaurant', 'Restaurants'].map(
  (name) => pageOf(loadPlain, name),
)

// The part that this visit starts with is loaded while the server still answers.
if (window.early?.['/api/menu']) loadMenu().catch(() => {})
else if (startsClosed) loadCovers().catch(() => {})

const PATIENCE = 15_000 // milliseconds for the first answers. A server that slept needs some seconds

async function fetchUser() {
  try {
    const user = await callServer('GET', '/api/me')
    rememberLogin(true)
    return user
  } catch (error) {
    if (error.code !== 'NOT_LOGGED_IN') throw error
    rememberLogin(false)
    return null
  }
}

// The pictures that are in view when the menu opens. It doesn't wait for them.
function loadPictures(first) {
  const ordered = [...first.ordered.usuals, ...first.ordered.order_again]
  const picked = first.picks.dishes.length > 0 ? first.picks.dishes : first.dishes
  const [big = picked[1] ?? picked[0]] = ordered // as in HomePage
  const inView = isWide() ? [...ordered, ...picked] : [big].filter(Boolean)
  for (const { name } of inView) new Image().src = dishPicture(name)
  return first
}

// The first page, the saved chat and the code that shows them. The menu opens when all are there.
// The weather is asked at the same time, but nothing waits for it: `weather` is still a promise.
async function fetchStart(isFirstPage) {
  const all = [callServer('GET', '/api/menu').then(loadPictures), callServer('GET', '/api/chat'), loadMenu()]
  const weather = isFirstPage && !hasWritten() ? askWeather() : null
  const [first, chat, code] = await within(PATIENCE, Promise.all(all))
  return { first, chat, weather, MenuSide: code.default }
}

// The Menu side lies on the table. All other pages after the login are plain white ones.
const ON_THE_TABLE = ['', 'chat', 'cuisine', 'cart']
const PLAIN = ['restaurants', 'orders', 'food-rules', 'setup', 'address', 'keys', 'approve', 'admin']

export default function App() {
  const path = usePath()
  const table = useRef(null)
  const [choices, setChoices] = useState(null) // what the forms offer
  const [user, setUser] = useState(null) // null: not logged in
  const [cart, setCart] = useState(null)
  const [start, setStart] = useState(null) // { first, chat, MenuSide }
  const [isClosed, setIsClosed] = useState(startsClosed) // the menu has not been opened in this visit
  const [attempt, setAttempt] = useState(1) // one more after each "Try again"
  const [newName, setNewName] = useState('') // from the sign-up page, for the page after it
  const [ready, setReady] = useState(false)
  const [loadProblem, setLoadProblem] = useState(null)

  const [, section, id] = path.split('/')
  const hasProfile = Boolean(user?.profile)
  const isStatus = section === 'orders' && Boolean(id)
  const isMenuSide = isStatus || ON_THE_TABLE.includes(section)
  const orders = useLiveOrders(hasProfile)
  const { live, now, loadOrders } = orders

  const loadUser = useCallback(async () => {
    const newUser = await fetchUser()
    setUser(newUser)
    return newUser
  }, [])

  const lastAsked = useRef(0)
  const loadCart = useCallback(async () => {
    const number = ++lastAsked.current
    const newCart = await callServer('GET', '/api/cart')
    if (number === lastAsked.current) setCart(newCart) // a slow answer never replaces a newer one
    return newCart
  }, [])

  useEffect(() => {
    within(PATIENCE, Promise.all([callServer('GET', '/api/choices').then(setChoices), loadUser()]))
      .catch(setLoadProblem)
      .finally(() => setReady(true))
  }, [loadUser, attempt])

  // Again on each page: Claude or Cursor may have changed the cart. A problem here only means that
  // the cart button is old. The pages that need the cart say it themselves.
  useEffect(() => {
    if (hasProfile) loadCart().catch(() => {})
  }, [hasProfile, path, loadCart])

  // The menu is read again each time the person comes back to it, so it always fits the food rules.
  const needsStart = hasProfile && Boolean(user.name) && isMenuSide && !start
  useEffect(() => {
    if (!needsStart) return
    let isGone = false
    async function load() {
      try {
        const newStart = await fetchStart(window.location.pathname === '/')
        if (isClosed) await hasLanded(table.current)
        if (isGone) return
        if (!isClosed) return setStart(newStart)
        rememberOpened()
        turnPage(table.current, () => {
          setStart(newStart)
          setIsClosed(false)
        })
      } catch (problem) {
        if (!isGone) setLoadProblem(problem)
      }
    }
    load()
    return () => {
      isGone = true
    }
  }, [needsStart, isClosed, attempt])
  useEffect(() => {
    if (!isMenuSide) setStart(null)
  }, [isMenuSide])

  // After the login or the food rules: the cover turns, and the menu lies open.
  async function openTheMenu() {
    const [newUser, newStart] = await Promise.all([fetchUser(), fetchStart(true)])
    turnPage(table.current, () => {
      setUser(newUser)
      setStart(newStart)
      setIsClosed(false)
      goTo('/')
    })
    rememberOpened()
  }

  function tryAgain() {
    setLoadProblem(null)
    setReady(false)
    setAttempt(attempt + 1)
  }

  async function logOut() {
    await callServer('POST', '/api/logout')
    setUser(null)
    setCart(null)
    setStart(null)
    rememberLogin(false)
    rememberWritten(false)
    landAgain()
    goTo('/login')
  }

  async function startDemo() {
    await callServer('POST', '/api/demo')
    await loadUser()
    goTo('/setup')
  }

  // ---------- the cover ----------

  const isCover = ['login', 'signup'].includes(section)
  const onTheTable = (page) => (
    <Table ref={table} isSet={hasProfile && isStatus}>
      <Suspense fallback={<ClosedMenu />}>{page}</Suspense>
    </Table>
  )
  if (loadProblem) {
    if (!isMenuSide && !isCover) return <OfflinePage problem={loadProblem} />
    return onTheTable(<ClosedMenu problem={loadProblem} onRetry={tryAgain} />)
  }
  if (!ready) {
    if (isMenuSide || isCover || section === 'setup') return onTheTable(isClosed && <ClosedMenu />)
    return <div className="plain" />
  }
  const knowsThePage = isMenuSide || PLAIN.includes(section) || isCover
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
      !start ? (
        isClosed && <ClosedMenu />
      ) : (
        <start.MenuSide
          path={path}
          table={table}
          start={start}
          user={user}
          choices={choices}
          cart={cart}
          loadCart={loadCart}
          loadUser={loadUser}
          orders={orders}
        />
      ),
    )
  }

  // ---------- the plain pages ----------

  const whenLoaded = (page) => <Suspense fallback={<div className="plain" />}>{page}</Suspense>
  if (section === 'approve') {
    return whenLoaded(
      <Approve key={id} previewId={id} loadUser={loadUser} loadCart={loadCart} loadOrders={loadOrders} />,
    )
  }
  const isBrowse = section === 'restaurants'
  const next = live[0]
  const plain = (page, isNarrow = true) => whenLoaded(
    <PlainPage
      side={isBrowse ? 'browse' : ''}
      isNarrow={isNarrow}
      cart={isBrowse && cart?.item_count > 0 ? { count: cart.item_count, total: cart.total } : null}
      minutes={next && minutesLeft(next, now)}
      onTrack={() => goTo(`/orders/${next.order_id}`)}
    >
      {page}
    </PlainPage>,
  )
  const forCart = { cart, setCart }
  if (isBrowse) {
    return plain(id ? <Restaurant key={id} restaurantId={id} {...forCart} /> : <Restaurants {...forCart} />, false)
  }
  if (section === 'orders') return plain(<OrdersPage live={live} />)
  if (section === 'keys') return plain(<Keys />)
  if (section === 'admin') return plain(<Admin />)
  const forRules = { choices, user, loadUser, loadCart }
  if (section === 'address') return plain(<AddressPage {...forRules} />)
  return plain(<FoodRulesPage {...forRules} cart={cart} onLogOut={logOut} />)
}
