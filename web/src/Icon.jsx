// Line icons drawn for Twiggy. Use: <Icon name="cart" size={22} />
const LINES = {
  pin: 'M12 21s7-6.3 7-11.5A7 7 0 0 0 5 9.5C5 14.7 12 21 12 21z M12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  down: 'M6 9l6 6 6-6',
  right: 'M5 12h14 M13 6l6 6-6 6',
  back: 'M19 12H5 M11 6l-6 6 6 6',
  send: 'M12 19V5 M5.5 11.5L12 5l6.5 6.5',
  shield: 'M12 3l7.5 3v5.5c0 4.7-3.2 8-7.5 9.5-4.3-1.5-7.5-4.8-7.5-9.5V6z M8.8 12l2.3 2.3 4.3-4.6',
  search: 'M10.5 17.5a7 7 0 1 0 0-14 7 7 0 0 0 0 14z M20.5 20.5l-5-5',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  close: 'M6 6l12 12 M18 6L6 18',
  minus: 'M6 12h12',
  plus: 'M6 12h12 M12 6v12',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 7v5l3.5 2',
  offline: 'M3 3l18 18 M8.5 15.5a5 5 0 0 1 6-.7 M5 12a10 10 0 0 1 4-2.5 M19 12a10 10 0 0 0-5.5-2.8 M2 8.5a15 15 0 0 1 4.5-2.7 M22 8.5A15 15 0 0 0 10.5 5 M12 19h.01',
  genie: 'M4 12c0-4.4 3.6-7.5 8-7.5s8 3.1 8 7.5-3.6 7.5-8 7.5c-1.2 0-2.4-.2-3.4-.7L4 20l1.3-3.7C4.5 15.1 4 13.6 4 12z',
  food: 'M7 3v7a2.5 2.5 0 0 0 5 0V3 M9.5 3v18 M17 21v-7h-2.5V7c0-2.5 1-4 2.5-4z',
  cart: 'M6 8h12l1 12.5H5z M9 10.5V7a3 3 0 0 1 6 0v3.5',
  orders: 'M6 3h12v18l-3-2-3 2-3-2-3 2z M9.5 8h5 M9.5 12h5',
  you: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4.5 20.5c.6-3.7 3.6-6 7.5-6s6.9 2.3 7.5 6',
}
const FILLED = {
  star: 'M12 2l3.1 6.5 7 .9-5.2 4.9 1.3 7L12 17.9 5.8 21.3l1.3-7L1.9 9.4l7-.9z',
  chilli: 'M15.5 7.5c3 0 5 1.8 5 4.3C20.5 18 13 21.5 3 21.5c6-1.5 8.5-4.5 8.8-9.5.2-2.8 1.5-4.5 3.7-4.5z',
}

export default function Icon({ name, size = 20 }) {
  const filled = FILLED[name]
  return (
    <svg className={filled ? 'icon-fill' : 'icon'} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path d={filled || LINES[name]} />
      {name === 'chilli' && <path d="M15 8c0-3 1-5 3.5-5.5" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />}
    </svg>
  )
}
