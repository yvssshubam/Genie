// Turns the pages of the menu.
//   Laptop: the right page flips over to the left, like in a real menu.
//   Phone:  the page curls over like paper, and it can follow the finger.
//
// Use it around the change that shows the next page:
//   turnPage(tableRef.current, () => setPage('order'))
//   turnPage(tableRef.current, () => setPage('home'), 'back')
//
// How it works: 1. copy the page you see now. 2. let React show the new page. 3. put the copy on top and turn it away.
import { flushSync } from 'react-dom'

const OPENING_MS = 800 // the cover. The other pages have their own times
const FOLD_SPACE = 40 // how far the page travels past the fold, so that it is really gone

const isPhone = () => window.matchMedia('(max-width: 819px)').matches
const wantsNoMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

// `table` is the element of <Table>. `change` sets the React state. `direction` is "next" or "back" (phones only).
export function turnPage(table, change, direction = 'next') {
  const old = copyPages(table)
  flushSync(change)
  const menu = table.querySelector('.menu')
  if (!old || !menu || wantsNoMotion()) return
  if (isPhone()) {
    const curl = startCurl(table, menu, old, direction)
    curl.moveTo(curl.end, old.isCover ? OPENING_MS : 820, easeInOut)
  } else {
    flipPage(table, menu, old)
  }
}

// Lets a finger turn the pages on a phone. Call it in useEffect and return its result, which switches it off again.
// `neighbour(direction)` returns { go, undo } for the page next to this one, or null when there is none.
export function followFinger(table, neighbour) {
  let start = null
  let curl = null

  function down(event) {
    start = isPhone() && !curl && event.target.closest('.pages') ? { x: event.clientX, y: event.clientY, time: Date.now() } : null
  }

  function move(event) {
    if (!start) return
    const dx = event.clientX - start.x
    const dy = event.clientY - start.y
    if (!curl) {
      if (Math.abs(dy) > 14 && Math.abs(dy) > Math.abs(dx)) start = null // this is a scroll
      if (!start || Math.abs(dx) < 12 || Math.abs(dx) < 1.3 * Math.abs(dy)) return
      start.direction = dx < 0 ? 'next' : 'back'
      start.page = neighbour(start.direction)
      if (!start.page || wantsNoMotion()) {
        start.page?.go()
        start = null
        return
      }
      const old = copyPages(table)
      flushSync(start.page.go)
      curl = startCurl(table, table.querySelector('.menu'), old, start.direction)
    }
    start.moved = Math.max(0, start.direction === 'next' ? -dx : dx)
    curl.follow(start.moved)
  }

  function up() {
    if (!start || !curl) return
    const { page, moved, time } = start
    const isTurned = moved > curl.width * 0.26 || (moved > 24 && Date.now() - time < 260)
    const target = isTurned ? curl.end : curl.start
    const milliseconds = 220 + (420 * Math.abs(target - curl.fold())) / (curl.width + FOLD_SPACE)
    curl.moveTo(target, milliseconds, easeOut, () => {
      if (!isTurned) flushSync(page.undo)
      curl = null
    })
    start = null
  }

  // after a swipe, the browser also sends a click. It must not press a button on the page
  function click(event) {
    if (!curl) return
    event.preventDefault()
    event.stopPropagation()
  }

  const listeners = { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up }
  for (const [name, listener] of Object.entries(listeners)) table.addEventListener(name, listener)
  table.addEventListener('click', click, true)
  return () => {
    for (const [name, listener] of Object.entries(listeners)) table.removeEventListener(name, listener)
    table.removeEventListener('click', click, true)
  }
}

const easeInOut = (t) => (t < 0.5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t))
const easeOut = (t) => 1 - (1 - t) * (1 - t)

// ---------- copies ----------

// Remembers what is on the table now: the pages of the menu, or its cover.
function copyPages(table) {
  const cover = table.querySelector('.cover-page')
  const list = cover || table.querySelector('.page-list')
  if (!list) return null
  const scrollers = [list, ...list.querySelectorAll('.page')]
  return {
    isCover: Boolean(cover),
    box: boxInside(table, cover || list.parentElement),
    paddingBottom: cover ? '0px' : getComputedStyle(list.parentElement).paddingBottom,
    className: cover ? '' : list.closest('.menu').className.replace(/\bmenu\b/, ''),
    node: list.cloneNode(true),
    scrolls: scrollers.map((element) => element.scrollTop),
  }
}

// Puts a copy into a part of the turning page.
function addCopy(part, old, style = {}) {
  const wrapper = document.createElement('div')
  wrapper.className = `turning-copy ${old.className}`
  Object.assign(wrapper.style, { paddingBottom: old.paddingBottom }, style)
  const node = old.node.cloneNode(true)
  for (const picture of node.querySelectorAll('img')) picture.loading = 'eager' // it is here already
  wrapper.append(node)
  part.append(wrapper)
  const scrollers = [node, ...node.querySelectorAll('.page')]
  scrollers.forEach((element, index) => {
    element.scrollTop = old.scrolls[index]
  })
}

function boxInside(table, element) {
  const outer = table.getBoundingClientRect()
  const inner = element.getBoundingClientRect()
  return { left: inner.left - outer.left, top: inner.top - outer.top, width: inner.width, height: inner.height }
}

function addLayer(parent, className) {
  const layer = document.createElement('div')
  layer.className = className
  parent.append(layer)
  return layer
}

// An empty layer exactly on top of the page.
function coverTable(table, box) {
  const layer = addLayer(table, 'turning')
  layer.inert = true
  Object.assign(layer.style, { inset: 'auto', left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px` })
  return layer
}

// ---------- laptop ----------

function flipPage(table, menu, old) {
  const box = boxInside(table, menu.querySelector('.pages'))
  const layer = coverTable(table, box)
  const timing = { duration: old.isCover ? OPENING_MS : 900, easing: 'cubic-bezier(.45, .1, .35, 1)', fill: 'both' }

  const sheet = addLayer(layer, 'turning-sheet')
  const front = addLayer(sheet, 'turning-part')
  const back = addLayer(sheet, 'turning-part turning-back')
  addCopy(back, copyPages(table), { width: '200%' })

  if (old.isCover) {
    addCopy(front, old)
    // the closed menu lies in the middle of the table. While it opens, it moves to make room for the left page
    const slide = [{ transform: 'translateX(-25%) scale(1.12)' }, { transform: 'none' }]
    menu.animate(slide, timing)
    layer.animate(slide, timing)
    menu.animate([{ clipPath: 'inset(-60px -60px -60px 50%)' }, { clipPath: 'inset(-60px -60px -60px 50%)', offset: 0.5 }, { clipPath: 'inset(-60px)' }], timing)
  } else {
    addCopy(addLayer(layer, 'turning-part turning-left'), old, { width: '200%' })
    layer.append(sheet) // the sheet turns over the left page
    addCopy(front, old, { width: '200%', left: '-100%' })
  }

  const turn = sheet.animate([{ transform: 'rotateY(0deg)' }, { transform: 'rotateY(-180deg)' }], timing)
  turn.onfinish = () => {
    layer.remove()
    menu.getAnimations().forEach((animation) => animation.cancel())
  }
}

// ---------- phone ----------

// The page folds along a line. The line starts at the right edge and travels to the left, past the fold of the menu.
// Going back, the page before comes in from the left and lies down on top.
function startCurl(table, menu, old, direction) {
  const isBack = direction === 'back'
  const box = old.isCover ? old.box : boxInside(table, menu.querySelector('.pages'))
  const { width, height } = box
  const layer = coverTable(table, box)
  const turningPage = isBack ? copyPages(table) : old

  if (isBack) addCopy(addLayer(layer, 'turning-part'), old)
  const shade = addLayer(addLayer(layer, 'turning-part turning-clear'), 'turning-shade')
  const front = addLayer(layer, 'turning-part')
  const shadowArea = addLayer(layer, '')
  const shadow = addLayer(shadowArea, 'turning-shadow')
  const back = addLayer(layer, 'turning-part turning-back')
  addCopy(front, turningPage)
  addCopy(back, turningPage) // the words shine through the paper a little
  const gloss = addLayer(back, 'turning-gloss')
  back.style.transformOrigin = '0 0'

  if (old.isCover) {
    const pages = boxInside(table, menu.querySelector('.pages'))
    menu.animate([{ transform: `translateX(${box.left - pages.left}px)` }, { transform: 'none' }], { duration: OPENING_MS, easing: 'ease-in-out' })
  }

  const start = isBack ? -FOLD_SPACE : width
  const end = isBack ? width : -FOLD_SPACE
  let fold = start
  draw(start)

  function draw(position) {
    fold = position
    const line = foldLine(position, width, height)
    const page = [[0, 0], [width, 0], [width, height], [0, height]]
    const around = [[-width, -height], [width + 60, -height], [width + 60, 2 * height], [-width, 2 * height]]
    const lifted = Math.max(0, width - position)

    front.style.clipPath = polygon(cutAlong(line, page, 'left'))
    back.style.clipPath = polygon(cutAlong(line, page, 'right'))
    back.style.transform = mirrorOver(line)

    shadowArea.style.clipPath = polygon(cutAlong(line, around, 'left'))
    shadow.style.transform = mirrorOver(line)
    shadow.style.left = `${Math.min(width - 12, Math.max(0, position + 34))}px`
    shadow.style.transformOrigin = `-${shadow.style.left} 0`
    shadow.style.opacity = Math.min(1, lifted / 60)

    shade.style.transform = alongLine(line, position, height, Math.min(1, 0.25 + lifted / 160))
    shade.style.opacity = Math.min(1, lifted / 40)
    gloss.style.transform = alongLine(line, position - 2, height, Math.min(190, Math.max(26, lifted)) / 100)
  }

  return {
    width,
    start,
    end,
    fold: () => fold,
    follow: (moved) => draw(isBack ? Math.min(width, moved * 0.96 - FOLD_SPACE * Math.max(0, 1 - moved / 40)) : Math.max(-FOLD_SPACE, width - moved * 0.62)),
    moveTo(target, milliseconds, ease, done) {
      const from = fold
      const began = performance.now()
      requestAnimationFrame(function step(now) {
        const part = Math.min(1, Math.max(0, now - began) / milliseconds)
        draw(from + (target - from) * ease(part))
        if (part < 1) return requestAnimationFrame(step)
        done?.()
        layer.remove()
      })
    },
  }
}

// ---------- the maths of the fold ----------

// The fold leans a little, so the lower corner of the page lifts first.
// A point (x, y) is on the line when x * nx + y * ny = c.
function foldLine(position, width, height) {
  const gone = (width - position) / (width + FOLD_SPACE)
  const angle = 0.2 * Math.min(1, gone / 0.22) * (1 - gone)
  const nx = Math.cos(angle)
  const ny = Math.sin(angle)
  return { angle, nx, ny, c: nx * position + ny * height * 0.45 }
}

// Keeps the part of a shape on one side of the line.
function cutAlong({ nx, ny, c }, corners, side) {
  const sign = side === 'left' ? -1 : 1
  const distance = ([x, y]) => sign * (nx * x + ny * y - c)
  const kept = []
  corners.forEach((corner, index) => {
    const next = corners[(index + 1) % corners.length]
    const here = distance(corner)
    const there = distance(next)
    if (here >= 0) kept.push(corner)
    if (here * there < 0) {
      const part = here / (here - there)
      kept.push([corner[0] + (next[0] - corner[0]) * part, corner[1] + (next[1] - corner[1]) * part])
    }
  })
  return kept
}

function polygon(corners) {
  if (corners.length < 3) return 'polygon(0 0, 0 0, 0 0)'
  return `polygon(${corners.map(([x, y]) => `${x.toFixed(2)}px ${y.toFixed(2)}px`).join(', ')})`
}

// The back of the page is the page mirrored over the line.
function mirrorOver({ nx, ny, c }) {
  const numbers = [1 - 2 * nx * nx, -2 * nx * ny, -2 * nx * ny, 1 - 2 * ny * ny, 2 * c * nx, 2 * c * ny]
  return `matrix(${numbers.map((number) => number.toFixed(5)).join(', ')})`
}

function alongLine({ angle }, x, height, stretch) {
  return `translate(${x.toFixed(2)}px, ${(height * -0.05).toFixed(2)}px) rotate(${angle.toFixed(5)}rad) scaleX(${stretch.toFixed(3)})`
}
