// The part of the day for the heading of the first page: "Up for some lunch?" It is only a question.
// The picks on the page have their own times, which come from the server (day_parts.py).

const INDIA = 330 * 60_000 // 5 hours 30 minutes before London, all year. The phone's own clock may be elsewhere

const STARTS = [
  [0, 'hungry'],
  [10, 'breakfast'],
  [12, 'lunch'],
  [16, 'snack'],
  [19, 'dinner'],
  [23, 'hungry'],
]

// `time` is in milliseconds, as from Date.now(). The answer is a name in talkLines.js.
export function mealAt(time) {
  const hour = new Date(time + INDIA).getUTCHours()
  return STARTS.filter(([starts]) => starts <= hour).at(-1)[1]
}
