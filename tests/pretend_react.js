// Just enough of React to run one component of the website in Node, without a browser. It calls the
// component and runs its effects. The components inside it are not run: a test can read their props.
let cells = []
let next = 0
let isOld = false
let effects = []

const cell = (first) => (cells[next++] ??= first())
const isSame = (one, other) => one && other && one.length === other.length && one.every((value, i) => Object.is(value, other[i]))

export function useState(first) {
  const mine = cell(() => {
    const made = { value: typeof first === 'function' ? first() : first }
    made.set = (change) => {
      const value = typeof change === 'function' ? change(made.value) : change
      if (!Object.is(value, made.value)) isOld = true
      made.value = value
    }
    return made
  })
  return [mine.value, mine.set]
}

export const useRef = (first) => cell(() => ({ current: first }))

export function useMemo(make, needs) {
  const mine = cell(() => ({}))
  if (!isSame(mine.needs, needs)) Object.assign(mine, { value: make(), needs })
  return mine.value
}

export const useCallback = (run, needs) => useMemo(() => run, needs)
export const useSyncExternalStore = (_, read) => read()

export function useEffect(run, needs) {
  const mine = cell(() => ({}))
  if (!isSame(mine.needs, needs)) effects.push({ mine, run })
  mine.needs = needs
}

// Closes the page, so the next one starts with nothing.
export function close() {
  cells.forEach((mine) => mine.end?.())
  cells = []
}

// Runs the component until nothing changes any more. Gives what it shows.
export function show(component, props) {
  for (let times = 0; times < 50; times += 1) {
    next = 0
    isOld = false
    effects = []
    const shown = component(props)
    const now = effects
    now.forEach(({ mine }) => mine.end?.())
    now.forEach(({ mine, run }) => (mine.end = run()))
    if (!isOld) return shown
  }
  throw new Error('The component never comes to rest')
}

export const Fragment = 'fragment'
export const flushSync = (change) => change() // from react-dom
