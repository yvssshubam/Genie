// Line icons drawn for Twiggy. Use: <Icon name="mic" size={24} />. The colour comes from the text around it.
// Sizes are given in pixels, and grow with the page like everything else.
const LINES = {
  book: 'M12 6.5C10 5 7 4.5 3.5 4.8v13.4C7 17.9 10 18.4 12 20c2-1.6 5-2.1 8.5-1.8V4.8C17 4.5 14 5 12 6.5z M12 6.5V20',
  shop: 'M4 11.5V20h16v-8.5 M3 9.5L4.8 4.5h14.4L21 9.5c0 1.5-1.2 2.5-2.6 2.5s-2.5-1-2.5-2.5c0 1.5-1.7 2.5-3.9 2.5s-3.9-1-3.9-2.5c0 1.5-1.2 2.5-2.5 2.5S3 11 3 9.5z M9.5 20v-4.5h5V20',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4.5 20.5c.6-3.7 3.6-6 7.5-6s6.9 2.3 7.5 6',
  mic: 'M12 15a3.5 3.5 0 0 0 3.5-3.5v-5a3.5 3.5 0 0 0-7 0v5A3.5 3.5 0 0 0 12 15z M5.5 11.5a6.5 6.5 0 0 0 13 0 M12 18v3.5',
  speaker: 'M4 9.5v5h3.5l5 4v-13l-5 4z M16 9.2a4 4 0 0 1 0 5.6 M18.6 6.5a8 8 0 0 1 0 11',
  silent: 'M4 9.5v5h3.5l5 4v-13l-5 4z M16.5 9.5l5 5 M21.5 9.5l-5 5',
  send: 'M12 19V5 M5.5 11.5L12 5l6.5 6.5',
  chat: 'M4 5h16v11H9.5L5 20v-4H4z M8 9h8 M8 12.5h5',
  bag: 'M6 8h12l1 12.5H5z M9 10.5V7a3 3 0 0 1 6 0v3.5',
  pin: 'M12 21s7-6.3 7-11.5A7 7 0 0 0 5 9.5C5 14.7 12 21 12 21z M12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  shield: 'M12 3l7.5 3v5.5c0 4.7-3.2 8-7.5 9.5-4.3-1.5-7.5-4.8-7.5-9.5V6z M8.8 12l2.3 2.3 4.3-4.6',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 7v5l3.5 2',
  right: 'M5 12h14 M13 6l6 6-6 6',
  back: 'M19 12H5 M11 6l-6 6 6 6',
  search: 'M10.5 17.5a7 7 0 1 0 0-14 7 7 0 0 0 0 14z M20.5 20.5l-5-5',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  close: 'M6 6l12 12 M18 6L6 18',
  minus: 'M6 12h12',
  plus: 'M6 12h12 M12 6v12',
  again: 'M4.5 12a7.5 7.5 0 1 0 2.4-5.5 M4.5 4v4h4',
  offline: 'M3 3l18 18 M8.5 15.5a5 5 0 0 1 6-.7 M5 12a10 10 0 0 1 4-2.5 M19 12a10 10 0 0 0-5.5-2.8 M2 8.5a15 15 0 0 1 4.5-2.7 M22 8.5A15 15 0 0 0 10.5 5 M12 19h.01',
  // the three kinds of a weather offer: a rain cloud, a thermometer that is low, and the sun
  rain: 'M7 15.5a4 4 0 0 1-.4-8 5.6 5.6 0 0 1 10.7 1.1 3.5 3.5 0 0 1-.3 6.9z M8.5 18.5l-1 2.5 M12.5 18.5l-1 2.5 M16.5 18.5l-1 2.5',
  cold: 'M9 13.8V5.5a3 3 0 0 1 6 0v8.3a4.3 4.3 0 1 1-6 0z M12 14.5v2.8 M18 5.5h2.5 M18 9h2.5',
  hot: 'M12 16.2a4.2 4.2 0 1 0 0-8.4 4.2 4.2 0 0 0 0 8.4z M12 2.5v2 M12 19.5v2 M2.5 12h2 M19.5 12h2 M5.3 5.3l1.4 1.4 M17.3 17.3l1.4 1.4 M5.3 18.7l1.4-1.4 M17.3 6.7l1.4-1.4',
  // the five steps of an order
  placed: 'M5.5 8h13l1 12.5h-15z M8.7 10.5V7a3.3 3.3 0 0 1 6.6 0v3.5',
  accepted: 'M4 11.5V20h16v-8.5 M3 9.5L4.8 4.5h14.4L21 9.5c0 1.5-1.2 2.5-2.6 2.5s-2.5-1-2.5-2.5c0 1.5-1.7 2.5-3.9 2.5s-3.9-1-3.9-2.5c0 1.5-1.2 2.5-2.5 2.5S3 11 3 9.5z M9.5 20v-4.5h5V20',
  cooking: 'M5 11h14v5.5a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3z M2.5 13H5 M19 13h2.5 M9.5 8c-1-1.2 1-2 0-3.5 M14.5 8c-1-1.2 1-2 0-3.5',
  onTheWay: 'M8 17.5a2.3 2.3 0 1 1-4.6 0a2.3 2.3 0 1 1 4.6 0z M20.6 17.5a2.3 2.3 0 1 1-4.6 0a2.3 2.3 0 1 1 4.6 0z M8 17.5h5.5c0-3 1.5-5 3.8-5.5L15.5 5.5H13 M3.5 13.5c0-2.2 1.5-3.5 3.5-3.5h4.5v7.5',
  delivered: 'M4 11l8-6.5 8 6.5 M6 9.8V19.5h12V9.8 M10 19.5v-5h4v5',
}
const STAR = 'M12 2l3.1 6.5 7 .9-5.2 4.9 1.3 7L12 17.9 5.8 21.3l1.3-7L1.9 9.4l7-.9z'

export default function Icon({ name, size = 20 }) {
  const isStar = name === 'star'
  return (
    <svg className={isStar ? 'icon-star' : 'icon'} style={{ width: `${size / 16}rem`, height: `${size / 16}rem` }} viewBox="0 0 24 24" aria-hidden="true">
      <path d={isStar ? STAR : LINES[name]} />
    </svg>
  )
}

// The Twiggy leaf. It takes the colour of the text around it.
export function Leaf({ size = 26 }) {
  return (
    <svg className="leaf" style={{ width: `${size / 16}rem`, height: `${(size * 1.1) / 16}rem` }} viewBox="0 0 40 44" aria-hidden="true">
      <path d="M20 43C19 32 20 22 23 10" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" />
      <path
        fill="currentColor"
        d="M23 13C19 8 20 3 25 0c3 5 3 9-2 13z M20.5 24C13 24 8 20 7 13c8 0 13 4 13.5 11z M21 22c1-7 6-11 14-11 0 8-5 12-14 11z M19.5 36C12 37 6 34 3 27c8-1 14 2 16.5 9z M20 35c1-7 7-11 15-10-1 8-7 12-15 10z"
      />
    </svg>
  )
}
