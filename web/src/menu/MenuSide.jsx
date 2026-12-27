import { useEffect, useRef, useState } from 'react'
import { callServer } from '../api.js'
import { logOf } from '../chat/chatLog.js'
import { NO_AI_WORDS, pageFromChat } from '../chat/pageFromChat.js'
import { keepTrying } from '../keepTrying.js'
import { goTo } from '../navigation.js'
import { minutesLeft } from '../orderStatus.js'
import { newerOf, newsOf } from '../orderUpdates.js'
import { CUISINE_DISH, dishPicture } from '../pieces/dishPicture.js'
import OpenMenu from '../pieces/OpenMenu.jsx'
import { followFinger, turnPage } from '../pieces/pageTurn.js'
import { TopBar } from '../pieces/Table.jsx'
import TalkBox, { ChatLog } from '../pieces/TalkBox.jsx'
import { splitName } from '../pieces/splitName.js'
import { rulesInWords } from '../rules.js'
import ChatAllergies, { afterRemoving } from '../browse/ChatAllergies.jsx'
import { useIsWide } from '../useIsWide.js'
import { useVoice } from '../useVoice.js'
import { answerAloud } from '../voice/answerAloud.js'
import { nextStep } from '../voice/nextStep.js'
import { readAloud, stopReading, wakePlayer } from '../voice/startSpeaking.js'
import { useSpeaker } from '../voice/useSpeaker.js'
import { afterAnswer } from './afterAnswer.js'
import { checkoutPages } from './CheckoutPages.jsx'
import { mealAt } from './mealTime.js'
import { cuisinePages, dishPages, emptyCartPages, firstPages } from './menuPages.jsx'
import { orderNow } from './readOrder.js'
import StatusPage from './StatusPage.jsx'
import { FIRST_PAGE, talkLines } from './talkLines.js'
import { useCheckout } from './useCheckout.js'
import { loadTalk, useTwiggy } from './useTwiggy.js'
import { useWeatherOffer } from './useWeatherOffer.js'
import { changesOf, cuisinePath, SHORT_WISHES, WISHES } from './words.js'

const NEW_ORDER = 'Start a new order'
const KEEP_ORDER = 'Keep my order'

// Pages that Genie names in its answers. A button opens them.
const PAGES_IN_WORDS = [
  { label: 'My food rules', onClick: () => goTo('/food-rules') },
  { label: 'cart page', onClick: () => goTo('/cart') },
  { label: 'Your orders', onClick: () => goTo('/orders') },
]

// The Menu side: the open menu, the checkout and the order status, always with the talk box. It is
// one component, so an answer goes on while the pages turn. The address in the browser chooses the
// page: / and /chat, /cuisine/..., /cart, /orders/...
//
// `start` is { first, chat, weather }: the first page, the saved chat, and the weather offer (a promise). `table` is the element that turns.
export default function MenuSide({ path, table, start, user, choices, cart, loadCart, loadUser, orders }) {
  const [first, setFirst] = useState(start.first)
  const [cuisines, setCuisines] = useState({}) // the pages behind the bookmarks, by name
  const [turned, setTurned] = useState(null) // phones: the path whose second page is open
  const [answerPath, setAnswerPath] = useState(null) // the page that also shows the last answer
  const [closed, setClosed] = useState(null) // the message whose question or long text was closed
  const [asking, setAsking] = useState(null) // our own question: { line, question, choices }
  const [isLogOpen, setIsLogOpen] = useState(false)
  const [startedOver, setStartedOver] = useState(null) // what the first page says after "Start over"
  const [isEmptied, setIsEmptied] = useState(false) // the first page says that the cart is empty now
  const [lastOrder, setLastOrder] = useState(null) // the order on the status page
  const [closedNews, setClosedNews] = useState([]) // ids of the status lines that were closed
  const isWide = useIsWide()

  const twiggy = useTwiggy({
    firstPage: start.chat,
    onAnswer: showAnswer,
    onStart: beforeSending,
    onSay: () => weather.end(),
    onCart: loadAgain,
    onLost,
  })
  const [words, setWords] = useState('') // in the box, not sent yet
  const [isSpoken, setIsSpoken] = useState(false) // at least a part of them came from the microphone
  const [heard, setHeard] = useState(null) // { text, isFinished }: the microphone is off, and now?
  const [yesToOrder, setYesToOrder] = useState(null) // spoken words that place the order after a tap on Send
  const chat = twiggy.page
  // Only on the first menu page. On a phone its second page has no offer.
  const weather = useWeatherOffer({
    isWanted: path === '/' && (isWide || turned !== path),
    isBlocked: orders.live.length > 0 || isEmptied || chat.allergy_question.length > 0,
    profile: user.profile,
    early: start.weather,
  })
  const voice = useVoice({
    language: chat.language,
    onWords: (heard) => {
      // `words` is what was in the box when the microphone was tapped. It stays: it may be an allergy
      setWords(`${words} ${heard}`.trim())
      setIsSpoken(true)
    },
    onEnd: (heard, isFinished) => setHeard({ text: `${words} ${heard}`.trim(), isFinished }),
  })
  const speaker = useSpeaker()
  const [newAnswer, setNewAnswer] = useState(null) // { chat, order }: the speaker reads it once
  const checkout = useCheckout({ loadCart, loadUser })
  const order = orderNow(checkout.order, cart) // on the checkout page
  const answer = pageFromChat(chat)
  const lastId = chat.messages.at(-1)?.id

  const [, section, id] = path.split('/')
  const cuisine = section === 'cuisine' ? first.cuisines.find((name) => cuisinePath(name) === path) : ''
  const isCart = section === 'cart'
  const isStatus = section === 'orders'
  const shownOrder = lastOrder?.order_id === id ? newerOf(lastOrder, orders.all) : null
  const news = newsOf(orders.lines, closedNews) // the status of an order, which comes by itself

  // Shows another page, and turns the paper when the page looks different.
  function move(newPath, change, { direction = 'next', looksTheSame = false } = {}) {
    const all = () => {
      change?.()
      setAsking(null)
      setTurned(null)
      if (newPath !== window.location.pathname) goTo(newPath)
    }
    if (looksTheSame) all()
    else turnPage(table.current, all, direction)
  }

  function showChat(newChat, order) {
    twiggy.setPage(newChat)
    setNewAnswer({ chat: newChat, order })
  }

  // While Genie works, and after an error. A problem here only means an older number.
  function loadAgain() {
    keepTrying(loadCart, { times: 3 }).catch(() => {})
    orders.loadOrders().catch(() => {})
  }

  // The order on the page is read again before it can be placed.
  function onLost() {
    checkout.doubt()
    loadAgain()
  }

  // After each answer: the page that belongs to it. A reload shows the same one.
  async function showAnswer(newChat) {
    // An empty chat after a message: the person wrote or said "start over".
    const isNew = newChat.conversation_id !== chat.conversation_id && newChat.messages.length === 0
    if (isNew) return showFresh(newChat)
    const { loadOrders } = orders
    const now = window.location.pathname
    const next = await afterAnswer({ chat: newChat, path: now, shown: checkout.order, loadCart, loadOrders })
    const show = () => {
      showChat(newChat, next.order)
      setClosed(null)
      setIsEmptied(Boolean(next.isEmptyNow))
      if (next.path === '/cart') checkout.set(next.order)
      if (next.path !== '/chat') setAnswerPath(next.path)
    }
    move(next.path, show, { looksTheSame: next.looksTheSame })
  }

  // "Should I save it?" The answer shows on the page that is open. Only the allergens of the question
  // on this screen are sent, so the server never saves another one.
  const answerAllergy = (answer) =>
    twiggy.run(async () => {
      const body = { conversation_id: chat.conversation_id, allergens: chat.allergy_question, answer }
      const newChat = await callServer('POST', '/api/chat/allergy', body)
      if (answer === 'save') await loadUser() // the first page shows the food rules
      const newOrder = isCart ? await checkout.read(newChat) : null // new rules need a new check
      if (isCart) checkout.set(newOrder)
      else loadAgain()
      showChat(newChat, newOrder)
      setStartedOver(null)
      setClosed(null)
      setAnswerPath(path)
    })

  // The dishes in the cart stay. The server ends the rest, and an order that waited for a yes.
  const startOver = () => twiggy.run(async () => showFresh(await callServer('POST', '/api/chat/new')))

  // After "Start over", tapped, typed or said: the first menu page, and Genie asks again.
  async function showFresh(newChat) {
    const before = cart?.avoid_allergens ?? []
    const newCart = await keepTrying(loadCart, { times: 3 })
    const counts = [...newCart.avoid_allergens, ...(user.profile.allergens ?? [])]
    const ended = before.filter((name) => !counts.includes(name))
    const say = talkLines(newChat.language)
    const line = [
      say.startOver,
      newCart.items.length > 0 && say.cartStays,
      ended.length > 0 && say.showAgain(inWords(ended)),
    ]
    voice.cancel()
    forgetHeard()
    const show = () => {
      twiggy.setPage(newChat)
      orders.clearLines()
      setStartedOver(line.filter(Boolean).join(' '))
      setAnswerPath(null)
    }
    move('/', show, { direction: 'back', looksTheSame: path === '/' && !isTurned })
  }

  // "peanut and tree nuts"
  const inWords = (names) =>
    names
      .map((name) => (choices.allergens.find((one) => one.value === name)?.label ?? name).toLowerCase())
      .join(lines.and)

  // The pages that need an answer from the server first. It comes before the paper turns.
  async function openCuisine(name, direction) {
    if (!name) return move('/', null, { direction: 'back' })
    await twiggy.run(async () => {
      const page = cuisines[name] ?? (await callServer('GET', `/api/menu/cuisine?name=${encodeURIComponent(name)}`))
      move(cuisinePath(name), () => setCuisines((old) => ({ ...old, [name]: page })), { direction })
    })
  }

  const openCart = () =>
    twiggy.run(async () => {
      const order = await checkout.read(chat)
      if (order.isEmpty) return showEmptied() // it was emptied in another tab
      move('/cart', () => {
        checkout.set(order)
        setAnswerPath(null)
      })
    })

  // The last dish is gone: back to the menu.
  function showEmptied() {
    const show = () => {
      setIsEmptied(true)
      setAnswerPath(null)
    }
    move('/', show, { direction: 'back', looksTheSame: path === '/' })
  }

  // The same dishes once more. Each one is checked again, and nothing is ordered before a yes.
  const orderAgain = (order) =>
    twiggy.run(async () => {
      for (const item of order.items) {
        await callServer('POST', '/api/cart/add', { dish_id: item.dish_id, quantity: item.quantity })
      }
      const newOrder = await checkout.read(chat)
      move('/cart', () => {
        checkout.set(newOrder)
        setAnswerPath(null)
      })
    })

  // Opened by its address, or with the Back button: nothing is loaded yet.
  const needsCuisine = cuisine && !cuisines[cuisine]
  const needsOrder = isCart && !checkout.order
  useEffect(() => {
    if (needsCuisine) {
      callServer('GET', `/api/menu/cuisine?name=${encodeURIComponent(cuisine)}`)
        .then((page) => setCuisines((old) => ({ ...old, [cuisine]: page })))
        .catch(twiggy.setProblem)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [needsCuisine, cuisine])

  // Or the cart is newer than the order on the page, or an error left us in doubt.
  const isOld = isCart && Boolean(order?.isChecking || (order?.isEmpty && !checkout.order.isEmpty))
  const isFree = !twiggy.busy && !twiggy.isAnswering // else the order is read again at the end of that
  const mustRead = needsOrder || (isOld && isFree)
  useEffect(() => {
    if (!mustRead) return
    let isGone = false
    let hasFailed = false
    async function read() {
      try {
        return await checkout.read(chat)
      } catch (problem) {
        hasFailed = true
        if (!isGone) twiggy.setProblem(problem)
        throw problem
      }
    }
    keepTrying(read, { isGone: () => isGone }).then((newOrder) => {
      if (isGone) return
      checkout.set(newOrder)
    })
    return () => {
      isGone = true
      if (hasFailed) twiggy.setProblem(null)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [mustRead, checkout.order])

  // The last dish went away while this page was open: with a button, or in another tab.
  const hadDishes = useRef(false)
  useEffect(() => {
    if (!isCart || !order) hadDishes.current = false
    else if (!order.isEmpty) hadDishes.current = true
    else if (hadDishes.current && isFree) {
      const soon = setTimeout(showEmptied) // the paper can't turn while React still shows this page
      return () => clearTimeout(soon)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [isCart, order?.isEmpty, isFree])

  // An order that was checked before must not be shown again later: the cart may be another one.
  const forgetOrder = checkout.set
  useEffect(() => {
    if (isCart) return () => forgetOrder(null)
  }, [isCart, forgetOrder])

  // While the person was away, on Browse or in another app, something may have changed. And again
  // after a new allergy, new food rules or an order, so the first two pages never show an old dish.
  const chatAllergies = cart?.avoid_allergens.join()
  useEffect(() => {
    let isOld = false // a slow answer never replaces a newer one
    callServer('GET', '/api/menu')
      .then((page) => !isOld && setFirst(page))
      .catch(() => {})
    return () => {
      isOld = true
    }
  }, [chatAllergies, user.profile, orders.live.length])

  useEffect(() => {
    function onKey(event) {
      if (event.key !== 'Escape') return
      setIsLogOpen(false)
      setAsking(null)
      setClosed(lastId)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lastId])

  // The Add button. The server checks the dish again, exactly as when Twiggy adds it.
  const lines = talkLines(chat.language)
  const add = (dish, replaceCart = false) =>
    twiggy.run(async () => {
      try {
        const body = { conversation_id: chat.conversation_id, dish_id: dish.id, replace_cart: replaceCart }
        await callServer('POST', '/api/chat/add', body)
        setAsking(null)
        setStartedOver(null)
        await loadCart()
        if (isCart) checkout.set(await checkout.read(chat))
      } catch (error) {
        if (error.code !== 'CART_RESTAURANT_CONFLICT') throw error
        setAsking({
          line: lines.oneRestaurant(error.cart_restaurant),
          question: lines.startNew(splitName(dish.name).name, error.new_restaurant),
          choices: [
            { label: NEW_ORDER, run: () => add(dish, true) },
            { label: KEEP_ORDER, run: () => setAsking(null) },
          ],
        })
      }
    })

  // ---------- the pages ----------

  const dishesAreOpen = section === 'chat' && answer.show === 'dishes'
  const isTurned = turned === path
  const turn = (isNext) => () =>
    turnPage(table.current, () => setTurned(isNext ? path : null), isNext ? 'next' : 'back')
  const ask = (name) => twiggy.say(name, 'tapped')

  // Genie's words say "on the cart page", so it must be possible here.
  const removeAllergy = (allergy) =>
    twiggy.run(async () => {
      const newCart = await callServer('POST', '/api/cart/remove-allergy', { allergy })
      checkout.set(await checkout.read(chat))
      checkout.setNews(afterRemoving(newCart))
    })
  const allergies = <ChatAllergies names={cart?.avoid_allergens ?? []} choices={choices} onRemove={removeAllergy} />

  let pages
  if (isCart && order?.isEmpty) {
    pages = emptyCartPages({ first, onAsk: ask, allergies })
  } else if (isCart) {
    pages = checkoutPages({
      checkout,
      shown: order,
      twiggy,
      user,
      allergies,
      onAdd: add,
      onShowMore: turn(true),
      onBack: turn(false),
      onPlaced: async (orderId, newChat) => {
        move(`/orders/${orderId}`, () => newChat && showChat(newChat, null))
        loadCart().catch(() => {})
        orders.loadOrders().catch(() => {})
      },
      onAskedAgain: (newChat) => {
        showChat(newChat, checkout.order)
        setAnswerPath('/cart')
      },
    })
  } else if (cuisine) {
    pages = cuisinePages({ name: cuisine, page: cuisines[cuisine], onAdd: add, onAsk: ask })
  } else if (dishesAreOpen) {
    pages = dishPages({ answer, onAdd: add })
  } else {
    pages = firstPages({
      first,
      name: user.name,
      foodRules: rulesInWords(user.profile, choices),
      address: placeInWords(user.profile),
      onAdd: add,
      onAsk: ask,
      onNext: turn(true),
      onSeeAll: () => goTo('/orders'),
      onChangeRules: () => goTo('/food-rules'),
    })
  }

  // A finger turns the page on a phone. The listeners start once, and read what is true now.
  const neighbour = useRef(null)
  useEffect(() => {
    const open = (newPath) => ({
      go: () => {
        setTurned(null)
        goTo(newPath)
      },
      undo: () => goTo(path, { isInPlace: true }),
    })
    const flip = (isNext) => ({
      go: () => setTurned(isNext ? path : null),
      undo: () => setTurned(isNext ? null : path),
    })
    neighbour.current = (direction) => {
      if (isStatus) return null
      const hasSecond = Boolean(pages.phoneNext) || (!pages.isTogether && !isTurned)
      if (direction === 'next') return !isTurned && hasSecond ? flip(true) : null
      if (isTurned) return flip(false)
      if (isCart && answer.show === 'dishes') return open('/chat')
      return isCart || cuisine || dishesAreOpen ? open('/') : null
    }
  })
  useEffect(() => followFinger(table.current, (direction) => neighbour.current(direction)), [table])

  // ---------- reading aloud ----------

  // `answer` tells our server which answer it is. An order with a problem is known only on this page,
  // so the browser reads that one.
  const toRead = (one) => ({
    text: answerAloud({ ...one, address: user.profile.address_text }),
    language: one.chat.language,
    answer: one.order?.problem ? null : {
      conversation_id: one.chat.conversation_id,
      message_id: one.chat.messages.at(-1)?.id,
      preview_id: one.order?.preview?.confirmation_id ?? null,
    },
  })

  // Each new message and each button stops the voice, and closes the status line: it was seen.
  function beforeSending() {
    stopReading()
    closeNews()
    setIsEmptied(false)
    if (speaker.isOn) wakePlayer()
  }

  // The voice stops when the page changes, and then it reads what is new on the next page. Only an
  // answer of Genie is read. The status of an order comes by itself, so it is only written.
  useEffect(() => stopReading, [path])
  useEffect(() => {
    if (!newAnswer || !speaker.isOn || voice.isListening || voice.isWriting) return
    readAloud(toRead(newAnswer))
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [newAnswer])

  function toggleMic() {
    stopReading() // or the microphone hears our own voice
    forgetHeard()
    voice.toggle()
  }

  // Switching it on reads the answer that is on the screen.
  function toggleSpeaker() {
    const isShown = showsAnswer && closed !== lastId && chat.messages.length > 0
    speaker.toggle(isShown ? toRead({ chat, order: isCart ? order : null }) : null)
  }

  // ---------- the talk box ----------

  const showsAnswer = section === 'chat' || answerPath === path

  const onTheTable = isStatus ? orders.live.find((order) => order.order_id !== id) : orders.live[0]
  const cartButton = cart?.item_count > 0 && !isCart ? { count: cart.item_count, total: cart.total } : null
  // The heading of the first page: the weather offer, or a line for the time of day. It is empty for
  // a moment, until we know which one.
  const firstLine = weather.isWaiting ? '' : weather.offer ? offerLine(weather.offer) : FIRST_PAGE[mealAt(orders.now)]
  const talk = talkNow()
  const isFirstLine = talk.line === firstLine // else Genie has something else to say

  // "Start over" is only where Genie has a list (with its wishes) or an answer. Never on the first
  // menu page, "Your order" or the order status.
  const saysSomething = Boolean(answer.line || answer.question || answer.steps.length > 0)
  const hasAnswer = showsAnswer && closed !== lastId && saysSomething
  const canStartOver = path !== '/' && !isCart && !isStatus && (dishesAreOpen || hasAnswer)

  function talkNow() {
    const wishes = isWide ? WISHES : SHORT_WISHES
    const noAi = chat.ai_state === 'ready' ? null : chat.ai_state
    const page = {
      line: firstLine,
      placeholder: isWide ? FIRST_PAGE.placeholder : FIRST_PAGE.shortPlaceholder,
      suggestions: wishes,
      choices: [],
      wishes: [],
    }
    if (noAi) {
      page.line = NO_AI_WORDS[noAi]
      page.placeholder = 'Tap a dish instead'
      page.suggestions = [{ label: 'Browse restaurants', onClick: () => goTo('/restaurants') }, ...wishes.slice(0, 2)]
    }
    if (cuisine && !noAi) {
      page.line = lines.pick
      page.placeholder = isWide ? 'Tell me in your own words' : 'Tell me in your words'
    }
    if (dishesAreOpen) {
      page.line = noAi ? page.line : lines.change
      page.placeholder = 'Change anything'
      const others = chat.choices.find((label) => ['Not these', 'Show more'].includes(label))
      page.suggestions = (answer.suggestions ?? []).length > 0
        ? answer.suggestions.map((label) => ({ label }))
        : changesOf(answer.dishes, others)
      page.wishes = chat.wishes.map((wish) => ({
        label: wish.label,
        onRemove: () => twiggy.removeWish(wish.name),
      }))
    }
    if (isCart && !order?.isEmpty) {
      page.line = lines.more
      page.placeholder = 'Add or change a dish'
      page.suggestions = []
    }
    if (isStatus) {
      page.placeholder = isWide ? 'Tell me what you feel like' : 'Tell me in your words'
      page.line = cartButton ? lines.need(user.name) : lineFor(shownOrder, user.name, lines)
      page.suggestions = cartButton
        ? []
        : [
            { label: 'Something sweet' },
            { label: isWide ? 'Something spicy' : 'Spicy', send: 'Something spicy' },
            { label: 'Show the menu', onClick: () => goTo('/') },
          ]
    }

    const quiet = { suggestions: [], choices: [], wishes: [], question: null }
    if (twiggy.isAnswering) {
      const { said, steps, line } = twiggy.live
      return { ...page, ...quiet, said, steps, line: line || workingLine(steps), isWorking: true, hasNews: true }
    }
    if (asking) return { ...page, ...asking }
    const emptied = isEmptied && path === '/' && !cart?.item_count ? lines.emptyNow : ''
    const withEmptied = (line) => (/cart is empty|cart (ab )?khaali/.test(line) ? line : `${emptied} ${line}`.trim())
    if (twiggy.problem) return { ...page, line: withEmptied(twiggy.problem.message), hasNews: true }
    if (isCart && checkout.news) return { ...page, line: checkout.news, hasNews: true }

    if (startedOver && path === '/' && chat.messages.length === 0) {
      return { ...page, line: startedOver, hasNews: true }
    }
    if (emptied && !showsAnswer) return { ...page, line: `${FIRST_PAGE.emptyNow} ${page.line}`, hasNews: true }
    if (!showsAnswer || closed === lastId) return page
    const { steps } = answer
    // It names the total, so it goes when the order was changed on the page.
    const isTrue = isCart && !order?.isChecking && order?.message?.messageId === answer.preview?.messageId
    const line = [answer.line, isTrue && answer.orderLine].filter(Boolean).join(' ') || answer.line
    const saysNothing = line === null && !answer.question
    if (saysNothing || (isCart && answer.show !== 'checkout' && !line)) {
      return { ...page, steps, hasNews: steps.length > 0 }
    }
    const links = PAGES_IN_WORDS.filter(({ label }) => line?.includes(label))
    return {
      ...page,
      suggestions: [...links, ...page.suggestions],
      line: withEmptied(line ?? ''),
      question: answer.question && `${answer.question} ${answer.tip}`.trim(),
      said: answer.said,
      steps,
      hasNews: true,
      choices: [
        ...links,
        ...answer.choices.map((label) => ({
          label,
          picture: CUISINE_DISH[label] && dishPicture(CUISINE_DISH[label]),
        })),
      ],
    }
  }

  function offerLine({ reason, city, degrees }) {
    return FIRST_PAGE[reason](city, degrees)
  }

  // The tap sends the words on the button, and the normal search answers them.
  function offerButton({ reason, wish }) {
    const button = FIRST_PAGE[wish]
    return { icon: reason, button, onTake: () => send(button, true) }
  }

  // Until the first words come. The steps say what is really done.
  function workingLine(steps) {
    if (isCart || isStatus || steps.length > 0) return lines.working
    return lines.looking(first.open_restaurants)
  }

  // ---------- spoken words ----------

  function forgetHeard() {
    setHeard(null)
    setYesToOrder(null)
  }

  // They are sent by themselves after some silence, but never while another answer still comes, and
  // never when they would place an order. The server checks that once more.
  useEffect(() => {
    if (!heard || !isFree) return
    let isGone = false // typed, tapped or sent meanwhile
    const isYes = async (text) => {
      const body = { conversation_id: chat.conversation_id, text }
      return (await callServer('POST', '/api/chat/is-yes', body)).is_yes
    }
    const orderWaits = Boolean(chat.messages.at(-1)?.preview_id)
    nextStep({ ...heard, orderWaits, isYes }).then((step) => {
      if (isGone) return
      setHeard(null)
      if (step === 'order') setYesToOrder(heard.text)
      if (step === 'send') send(heard.text, false)
    })
    return () => {
      isGone = true
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [heard, isFree])

  function type(newWords) {
    voice.cancel() // the person corrects what was heard
    forgetHeard()
    loadTalk().catch(() => {}) // it will be needed in a moment. say() sees a problem
    setWords(newWords)
    if (!newWords) setIsSpoken(false)
  }

  // Every button and every message comes here. A shortcut needs no AI. Words from the microphone
  // are marked: the server never takes them as a yes to an order. Only when the page asked for a tap
  // on Send, and the person has read the words and tapped, they count as typed.
  function send(text, isTap) {
    if (!isTap && !isFree) return // the words stay in the box until this answer is there
    const how = isTap ? 'tapped' : isSpoken && text !== yesToOrder ? 'spoken' : 'typed'
    voice.cancel()
    forgetHeard()
    setWords('')
    setIsSpoken(false)
    const choice = isTap && asking?.choices.find((one) => one.label === text)
    if (choice) return choice.run()
    setAsking(null)
    checkout.setNews(null)
    twiggy.say(text, how)
  }

  function closeNews() {
    setClosedNews(orders.lines.map((line) => line.id))
  }

  function close() {
    if (asking) return setAsking(null)
    setIsEmptied(false)
    setClosed(lastId)
  }

  const isGrown = Boolean(talk.question) || talk.line.length > 120
  const isSlim = (isStatus || (isCart && !order?.isEmpty)) && !isGrown
  return (
    <>
      <TopBar
        side="menu"
        onMenu={() => move('/', null, { direction: 'back', looksTheSame: path === '/' && !isTurned })}
        onBrowse={() => goTo('/restaurants')}
        onAccount={() => goTo('/food-rules')}
        minutes={onTheTable && !isStatus ? minutesLeft(onTheTable, orders.now) : undefined}
        onTrack={() => goTo(`/orders/${onTheTable.order_id}`)}
      />
      {isStatus ? (
        <StatusPage
          key={id}
          orderId={id}
          otherOrder={onTheTable}
          now={orders.now}
          onProblem={twiggy.setProblem}
          onChange={orders.loadOrders}
          order={shownOrder}
          setOrder={setLastOrder}
          onAgain={orderAgain}
        />
      ) : (
        <OpenMenu
          key={`${path}-${dishesAreOpen ? answer.dishes.map((dish) => dish.id).join() : ''}`}
          bookmarks={first.cuisines}
          current={cuisine}
          onBookmark={openCuisine}
          isTurned={isTurned}
          {...pages}
        />
      )}
      <TalkBox
        {...talk}
        isSlim={isSlim}
        cart={isGrown ? null : cartButton}
        onCart={openCart}
        words={words}
        onWords={type}
        isListening={voice.isListening}
        isWriting={voice.isWriting}
        isBrowserMic={voice.isBrowser}
        voiceLine={voice.problem ?? (yesToOrder && lines.tapSend)}
        onMic={voice.toggle && toggleMic}
        isSpeakerOn={speaker.isOn}
        onSpeaker={speaker.toggle && toggleSpeaker}
        onSend={send}
        onClose={close}
        onShowLog={chat.messages.length + orders.lines.length > 0 ? () => setIsLogOpen(true) : undefined}
        toSave={chat.allergy_question.length > 0 && {
          line: lines.save(inWords(chat.allergy_question)),
          onSave: () => answerAllergy('save'),
          onOnlyHere: () => answerAllergy('this_chat'),
        }}
        onStartOver={canStartOver ? startOver : undefined}
        startOverHint={cart?.item_count > 0 ? lines.startOverHint : undefined}
        isFirstLine={isFirstLine}
        offer={isFirstLine && weather.offer ? offerButton(weather.offer) : undefined}
        orderNews={news.length > 0 ? { lines: news, onClose: closeNews } : undefined}
        isBusy={!isFree}
      />
      {isLogOpen && <ChatLog messages={logOf(chat, orders.lines)} onClose={() => setIsLogOpen(false)} />}
    </>
  )
}

function lineFor(order, name, lines) {
  if (order?.status === 'CANCELLED') return lines.cancelled
  if (order?.status === 'DELIVERED') return lines.delivered
  return lines.also(name)
}

function placeInWords({ address_text, city }) {
  return address_text ? `${address_text}, ${city}` : city
}
