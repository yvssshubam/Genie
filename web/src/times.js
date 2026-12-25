// "8:24 PM"
export function clock(time) {
  return new Date(time).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
}

export const inMinutes = (minutes) => Date.now() + minutes * 60_000

// "09:00-23:30" becomes { opensAt: '9 AM', closesAt: '11:30 PM' }
export function openingTimes(hours) {
  const [opensAt = '', closesAt = ''] = (hours ?? '').split('-').map(shortTime)
  return { opensAt, closesAt }
}

function shortTime(time) {
  const [hour, minute] = time.split(':').map(Number)
  if (Number.isNaN(hour)) return ''
  const half = hour % 24 < 12 ? 'AM' : 'PM'
  return `${hour % 12 || 12}${minute ? `:${String(minute).padStart(2, '0')}` : ''} ${half}`
}
