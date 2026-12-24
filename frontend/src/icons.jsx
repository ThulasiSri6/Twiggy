const shapes = {
  spark: <><path d="M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z"/><path d="M20 2v5m-2.5-2.5h5"/></>,
  chat: <path d="M20.5 11.5a8.5 8.5 0 0 1-8.5 8.5 9 9 0 0 1-3.7-.8L4 20l.8-4.3a9 9 0 0 1-.8-4.2 8.25 8.25 0 0 1 16.5 0Z"/>,
  orders: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z"/><path d="M9 8h6m-6 4h6m-6 4h3"/></>,
  user: <><circle cx="12" cy="8" r="3.2"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/></>,
  pin: <><path d="M20 10c0 5.3-8 11-8 11s-8-5.7-8-11a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,
  bag: <><path d="M5 7h14l2 14H3L5 7Z"/><path d="M8 10V6a4 4 0 1 1 8 0v4"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  minus: <path d="M5 12h14"/>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6"/>,
  send: <path d="M12 19V5m-6 6 6-6 6 6"/>,
  chevron: <path d="m9 5 7 7-7 7"/>,
  leaf: <><path d="M20 4c1 9-3 14-8 14-3 0-6-3-6-6 0-5 5-9 14-8Z"/><path d="M4 20 15 9"/></>,
  flame: <path d="M12 22a7 7 0 0 1-7-7c0-3 2-5 3-8 1 3 3 4 3 4 0-4 2-7 4-9 0 5 4 8 4 13a7 7 0 0 1-7 7Z"/>,
  bowl: <><path d="M3 12h18a9 9 0 0 1-18 0Zm6 9h6M8 8c-2-2 2-3 0-5m5 5c-2-2 2-3 0-5m3 5 3-3"/></>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  tool: <><path d="M8 3v5m8-5v5m-11 0h14m-2 0v4a5 5 0 0 1-10 0V8m5 9v4"/></>,
  logout: <><path d="M10 4H5v16h5m-1-8h12m-5-5 5 5-5 5"/></>,
  alert: <><circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 4h.01"/></>,
  search: <><circle cx="10.8" cy="10.8" r="6.3"/><path d="m16 16 4 4"/></>,
  fork: <><path d="M5 3v6a3 3 0 0 0 6 0V3M8 3v18M18 3c-2 0-4 3-4 7h4m0-7v18"/></>,
  star: <path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6-5.4-2.9-5.4 2.9 1-6-4.4-4.3 6.1-.9L12 3Z"/>,
  back: <path d="M20 12H4m6-6-6 6 6 6"/>,
  mic: <><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v1a7 7 0 0 0 14 0v-1m-7 8v4m-3 0h6"/></>,
  volume: <><path d="M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10"/></>,
  mute: <><path d="M4 9h4l5-4v14l-5-4H4zM16 10l4 4m0-4-4 4"/></>,
  stop: <rect x="6" y="6" width="12" height="12" rx="2"/>,
}

export function Icon({ name, size = 20, ...props }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>
    {shapes[name]}
  </svg>
}
