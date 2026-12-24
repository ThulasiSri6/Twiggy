import { useEffect, useState } from 'react'
import { money } from './api.js'
import { Modal, Notice } from './Account.jsx'
import { Icon } from './icons.jsx'

function Lines({ items }) {
  return <ul className="item-list compact-list">{items.map(item => <li key={item.dish_id}>
    <span>{item.quantity} × {item.dish_name}</span><strong>{money(item.subtotal)}</strong>
  </li>)}</ul>
}

export function Cart({ cart, authenticated, busy, loading, error, refresh, update, review, browse }) {
  const items = cart?.items ?? []
  const count = items.reduce((sum, line) => sum + line.quantity, 0)
  return <section className="cart-panel surface" aria-label="Shopping cart">
    <div className="cart-heading">
      <span className="soft-icon"><Icon name="bag" size={20} /></span>
      <div><h2>Your cart</h2><p>{count ? `${count} ${count === 1 ? 'item' : 'items'}` : 'Ready when you are'}</p></div>
      <span className="cart-count" aria-label={`${count} items`}>{count}</span>
    </div>
    {error && <div className="cart-error"><Notice>{error}</Notice><button disabled={busy || loading} className="text-button" onClick={refresh}>Refresh cart</button></div>}
    {loading && !cart ? <p className="center-state" role="status">Loading your cart…</p> : items.length ? <>
      {cart.restaurant?.name && <p className="restaurant-name">{cart.restaurant.name}</p>}
      <ul className="item-list cart-items">{items.map(item => <li key={item.dish_id}>
        <div><strong>{item.dish_name}</strong><p>{money(item.unit_price)} each</p></div>
        <div className="quantity">
          <button type="button" aria-label={item.quantity === 1 ? `Remove ${item.dish_name}` : `Decrease ${item.dish_name}`}
            disabled={busy} onClick={() => update(item.dish_id, item.quantity - 1)}><Icon name="minus" size={14} /></button>
          <span aria-label="Quantity">{item.quantity}</span>
          <button type="button" aria-label={`Increase ${item.dish_name}`} disabled={busy} onClick={() => update(item.dish_id, item.quantity + 1)}><Icon name="plus" size={14} /></button>
        </div>
      </li>)}</ul>
      {cart.violations?.map(issue => <Notice key={`${issue.code}-${issue.dish_id || ''}`}>{issue.message}</Notice>)}
    </> : !error && <div className="cart-empty">
      <span className="empty-illustration"><Icon name="bag" size={37} /><i>✦</i></span>
      <h3>Your cart is empty</h3>
      <p>Ask Genie to add a dish, or find something in the live menu.</p>
      <button className="text-button" onClick={browse}>Browse dishes <Icon name="arrow" size={15} /></button>
    </div>}
    <div className="cart-summary">
      <div className="eta"><Icon name="clock" size={17} /><span>Est. delivery</span>
        <strong>{cart?.delivery ? `${cart.delivery.eta_minutes} min` : '—'}</strong>
      </div>
      <div className="cart-total"><span>Total</span><strong>{cart ? money(cart.total) : '—'}</strong></div>
      <button className="button primary full" disabled={!authenticated || busy || loading || !items.length || !!cart?.violations?.length}
        onClick={review}>Review order <Icon name="arrow" size={18} /></button>
    </div>
  </section>
}

export function Checkout({ review, busy, error, approve, close }) {
  const [checked, setChecked] = useState(false)
  const [expired, setExpired] = useState(false)
  const { quote, action } = review
  const extra = action === 'acknowledge_high_value'
  useEffect(() => {
    const timer = setTimeout(() => setExpired(true), Math.max(0, Date.parse(quote.expires_at) - Date.now()))
    return () => clearTimeout(timer)
  }, [quote.expires_at])
  const unavailable = expired || Date.parse(quote.expires_at) <= Date.now()

  return <Modal title={extra ? 'Additional approval' : 'Review your order'} onClose={close} locked={busy} className="checkout">
    <div className="checkout-intro"><span className="soft-icon"><Icon name={extra ? 'alert' : 'bag'} /></span>
      <p className="muted">{extra ? 'Orders above ₹2,000 require a second approval.' : 'Check your items and delivery details before confirming this simulated order.'}</p>
    </div>
    <Lines items={quote.items} />
    <div className="checkout-info">
      <p><Icon name="pin" size={17} /><span>{quote.delivery_address}</span></p>
      {quote.delivery && <p><Icon name="clock" size={17} /><span>Estimated delivery · {quote.delivery.eta_minutes} min</span></p>}
    </div>
    <div className="cart-total"><span>Order total</span><strong>{money(quote.total)}</strong></div>
    {extra && <label className="extra-check"><input type="checkbox" checked={checked} onChange={event => setChecked(event.target.checked)} />
      I approve the full total of {money(quote.total)}.
    </label>}
    {unavailable && <Notice>This preview expired. Close it and request a fresh preview.</Notice>}
    {error && <Notice>{error}</Notice>}
    <div className="form-actions checkout-actions">
      <button className="button secondary" onClick={close} disabled={busy}>Back</button>
      <button className="button primary" disabled={busy || unavailable || (extra && !checked)} onClick={approve}>
        {busy ? 'Confirming…' : extra ? 'Approve and place order' : quote.requires_extra_approval ? 'Approve order' : 'Confirm order'}
      </button>
    </div>
  </Modal>
}

const stages = [
  ['PLACED', 'Order placed'], ['ACCEPTED', 'Accepted'], ['PREPARING', 'Preparing'],
  ['OUT_FOR_DELIVERY', 'Out for delivery'], ['DELIVERED', 'Delivered'],
]
const statuses = Object.fromEntries([...stages, ['CANCELLED', 'Cancelled']])
const active = order => order && !['DELIVERED', 'CANCELLED'].includes(order.status)
const dateFormat = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

export function Orders({ call, initialOrderId }) {
  const [page, setPage] = useState(null)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(initialOrderId ?? null)
  const [retry, setRetry] = useState(0)
  const [error, setError] = useState('')
  const [trackingError, setTrackingError] = useState('')
  const order = page?.items.find(item => item.id === selected) ?? page?.items[0]
  const trackedId = active(order) ? order.id : null

  useEffect(() => {
    const controller = new AbortController()
    call(`/orders?limit=12&offset=${offset}`, { signal: controller.signal })
      .then(setPage)
      .catch(error => { if (!controller.signal.aborted) setError(error.message) })
    return () => controller.abort()
  }, [call, offset, retry])

  useEffect(() => {
    if (!trackedId) return
    const controller = new AbortController()
    let timer
    async function poll() {
      let next = true
      try {
        const updated = await call(`/orders/${trackedId}`, { signal: controller.signal })
        if (controller.signal.aborted) return
        setPage(prev => prev && ({ ...prev, items: prev.items.map(item => item.id === updated.id ? updated : item) }))
        setTrackingError('')
        next = active(updated)
      } catch (error) {
        if (!controller.signal.aborted) setTrackingError(error.message)
      }
      if (next && !controller.signal.aborted) timer = setTimeout(poll, 5000)
    }
    timer = setTimeout(poll, 4000)
    return () => { controller.abort(); clearTimeout(timer) }
  }, [call, trackedId])

  function navigate(nextOffset) {
    setSelected(null)
    setPage(null)
    setError('')
    setTrackingError('')
    setOffset(nextOffset)
  }

  if (error) return <div className="surface center-state"><Notice>{error}</Notice>
    <button className="button secondary" onClick={() => { setError(''); setRetry(n => n + 1) }}>Try again</button>
  </div>
  if (!page) return <p className="surface center-state" role="status">Loading your orders…</p>
  if (!order) return <div className="surface center-state">
    <span className="soft-icon"><Icon name="orders" /></span><h2>No orders yet</h2><p>Your orders will appear here after checkout.</p>
  </div>

  const index = stages.findIndex(([id]) => id === order.status)
  return <div className="orders-stack">
    <section className="surface order-detail" aria-label="Order tracking">
      <div className="order-heading"><span className="soft-icon"><Icon name="orders" /></span><div><h2>Order #{order.id}</h2><p className="muted">{dateFormat.format(new Date(order.created_at))}</p></div>
        <span className="order-status" role="status">{statuses[order.status] ?? order.status}</span></div>
      {index >= 0 && <ol className="order-steps" aria-label="Order progress">{stages.map(([id, label], n) => (
        <li key={id} data-complete={n <= index} aria-current={n === index ? 'step' : undefined}>
          <span>{n <= index ? <Icon name="check" size={13} /> : ''}</span><small>{label}</small>
        </li>
      ))}</ol>}
      {trackingError && active(order) && <Notice>{trackingError}</Notice>}
      <Lines items={order.items} />
      <div className="cart-total"><span>Total</span><strong>{money(order.total)}</strong></div>
      <p className="order-address"><Icon name="pin" size={17} /> {order.delivery_address}</p>
    </section>
    <section className="surface order-history">
      <h2>Order history</h2>
      <ul>{page.items.map(item => <li key={item.id}><button aria-pressed={order.id === item.id}
        onClick={() => { setTrackingError(''); setSelected(item.id) }}>
        <span><strong>Order #{item.id}</strong><small>{dateFormat.format(new Date(item.created_at))}</small></span>
        <span><strong>{money(item.total)}</strong><small>{statuses[item.status] ?? item.status}</small></span>
        <Icon name="chevron" size={18} />
      </button></li>)}</ul>
      {page.total > page.limit && <div className="form-actions">
        <button className="button secondary" disabled={!offset} onClick={() => navigate(Math.max(0, offset - page.limit))}>Previous</button>
        <button className="button secondary" disabled={offset + page.limit >= page.total} onClick={() => navigate(offset + page.limit)}>Next</button>
      </div>}
    </section>
  </div>
}
