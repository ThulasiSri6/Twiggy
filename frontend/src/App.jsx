import { useCallback, useEffect, useRef, useState } from 'react'
import { api, streamChat } from './api.js'
import { AuthDialog, Modal, Notice, ProfileForm } from './Account.jsx'
import { Cart, Checkout, Orders } from './Commerce.jsx'
import { Chat } from './Chat.jsx'
import { Catalog } from './Catalog.jsx'
import { Icon } from './icons.jsx'
import { DEFAULT_VOICE_LANGUAGE } from './speech.js'

const pages = {
  chat: { title: 'Order with Genie', icon: 'spark' },
  menu: { title: 'Live menu', icon: 'fork' },
  orders: { title: 'My orders', icon: 'orders' },
  profile: { title: 'My profile', icon: 'user' },
}

function Brand({ go }) {
  return <button className="brand" onClick={go} aria-label="Twiggy Genie home">
    <span className="brand-mark"><Icon name="bowl" size={24} /></span>
    <span className="wordmark">twiggy<span>genie</span></span>
  </button>
}

function Navigation({ page, select, mobile = false }) {
  return <nav className={mobile ? 'mobile-nav' : 'nav'} aria-label={mobile ? 'Mobile navigation' : 'Main navigation'}>
    {Object.entries(pages).map(([id, { title, icon }]) => <button key={id}
      aria-current={id === page ? 'page' : undefined} onClick={() => select(id)}>
      <Icon name={icon} size={20} /><span>{title}</span>
    </button>)}
  </nav>
}

function Workspace({ page, navigate, token, draft, setDraft, onAuth, logout, expire, health, checkHealth, sessionMessage,
  voiceLanguage, setVoiceLanguage, readAloud, setReadAloud }) {
  const [profile, setProfile] = useState(null)
  const [email, setEmail] = useState('')
  const [accountError, setAccountError] = useState('')
  const [accountAttempt, setAccountAttempt] = useState(0)
  const [cart, setCart] = useState(null)
  const [cartLoading, setCartLoading] = useState(!!token)
  const [cartError, setCartError] = useState('')
  const [mobileCart, setMobileCart] = useState(false)
  const [menuFilter, setMenuFilter] = useState('all')
  const [review, setReview] = useState(null)
  const [reviewError, setReviewError] = useState('')
  const [turns, setTurns] = useState([])
  const [activity, setActivity] = useState('')
  const [orderId, setOrderId] = useState(null)
  const [orderNotice, setOrderNotice] = useState('')
  const conversation = useRef(null)
  const sequence = useRef(0)
  const operation = useRef(null)

  const call = useCallback(async (path, options) => {
    try {
      return await api(path, { ...options, token })
    } catch (error) {
      if (error.status === 401) expire()
      throw error
    }
  }, [token, expire])

  const updateCart = useCallback(next => {
    setCart(previous => ({
      ...next, restaurant: next.restaurant ?? (previous?.restaurant_id === next.restaurant_id ? previous?.restaurant : null),
    }))
    setReview(current => current && current.quote.version === next.version ? current : null)
  }, [])

  const refreshCart = useCallback(async (signal) => {
    try {
      const next = await call('/cart', { signal })
      if (!signal?.aborted) {
        updateCart(next)
        setCartError('')
      }
    } catch (error) {
      if (!signal?.aborted) setCartError(error.message)
    } finally {
      if (!signal?.aborted) setCartLoading(false)
    }
  }, [call, updateCart])

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    const options = { signal: controller.signal }
    Promise.all([call('/auth/me', options), call('/profile', options)])
      .then(([identity, profile]) => {
        if (!controller.signal.aborted) {
          setEmail(identity.email)
          setProfile(profile)
          setAccountError('')
        }
      })
      .catch(error => { if (!controller.signal.aborted) setAccountError(error.message) })
    void refreshCart(controller.signal)
    return () => controller.abort()
  }, [token, call, refreshCart, accountAttempt])

  useEffect(() => () => operation.current?.abort(), [])

  function track(id) {
    setOrderId(id)
    navigate('orders')
  }

  function newChat() {
    if (operation.current) return
    conversation.current = null
    setTurns([])
    setDraft('')
    setReview(current => current?.source === 'chat' ? null : current)
  }

  function browse(filter = 'all') {
    setMobileCart(false)
    setMenuFilter(filter)
    navigate('menu')
  }

  function askAbout(dish) {
    setDraft(`Tell me about ${JSON.stringify(dish.name)} (${dish.id}) from restaurant ${dish.restaurant_id}. Does it fit my preferences?`)
    navigate('chat')
  }

  function recordOrder(order, placed) {
    setOrderId(order.id)
    if (placed) {
      setReview(null)
      setOrderNotice(`Order #${order.id} placed.`)
    }
  }

  async function run(kind, action) {
    if (operation.current) return
    const controller = new AbortController()
    operation.current = controller
    setActivity(kind)
    try {
      return await action(controller.signal)
    } finally {
      operation.current = null
      if (!controller.signal.aborted) setActivity('')
    }
  }

  async function chatTurn(body, signal, message = '') {
    const id = ++sequence.current
    const editTurn = update => setTurns(previous => previous.map(turn => turn.id === id ? update(turn) : turn))
    const request = { ...body, reply_language: voiceLanguage }
    setTurns(previous => [...previous, {
      id, message, text: '', calls: [], errors: [], order: null, language: voiceLanguage, complete: false,
    }])
    try {
      await streamChat(request, { token, signal }, (name, data) => {
        if (name === 'start') conversation.current = data.conversation_id
        if (name === 'assistant_delta') editTurn(turn => ({ ...turn, text: turn.text + data.text }))
        if (name === 'tool_call') editTurn(turn => ({ ...turn, calls: [...turn.calls, { name: data.name, status: 'running' }] }))
        if (name === 'tool_result') editTurn(turn => {
          const i = turn.calls.findLastIndex(item => item.name === data.name && item.status === 'running')
          return { ...turn, calls: turn.calls.map((item, index) => index === i
            ? { ...item, status: data.ok ? 'success' : 'failed' } : item) }
        })
        if (name === 'error') editTurn(turn => ({ ...turn, errors: [...turn.errors, data.message] }))
        if (name === 'cart') updateCart(data)
        if (name === 'preview') {
          setReviewError('')
          setReview({ source: 'chat', quote: data, action: data.required_action, conversationId: conversation.current })
        }
        if (name === 'order') {
          recordOrder(data, !!body.approval)
          editTurn(turn => ({ ...turn, order: data }))
        }
      })
      if (!signal.aborted) editTurn(turn => ({ ...turn, complete: true }))
    } catch (error) {
      if (error.status === 401) expire()
      if (!signal.aborted) {
        if (error.status === 404) {
          conversation.current = null
          editTurn(turn => ({ ...turn, errors: [...turn.errors, 'This conversation expired. Send a new message to start again.'] }))
        } else {
          editTurn(turn => ({ ...turn, errors: [...turn.errors, error.message] }))
        }
      }
    } finally {
      if (!signal.aborted) {
        editTurn(turn => ({ ...turn, calls: turn.calls.map(item => item.status === 'running' ? { ...item, status: 'interrupted' } : item) }))
        await refreshCart(signal)
      }
    }
  }

  function send(message) {
    if (!token) {
      onAuth('login', 'chat')
      return
    }
    void run('chat', async signal => {
      setDraft('')
      await chatTurn({ message, ...(conversation.current && { conversation_id: conversation.current }) }, signal, message)
    })
  }

  function changeQuantity(dish, quantity) {
    void run('cart', async signal => {
      try {
        const next = await call(`/cart/items/${encodeURIComponent(dish)}`, quantity > 0
          ? { method: 'PATCH', body: { quantity }, signal }
          : { method: 'DELETE', signal })
        updateCart(next)
        setCartError('')
      } catch (error) {
        if (!signal.aborted) setCartError(error.message)
      }
    })
  }

  function previewOrder() {
    void run('cart', async signal => {
      try {
        const quote = await call('/orders/preview', { method: 'POST', body: {}, signal })
        setMobileCart(false)
        setCartError('')
        setReviewError('')
        setReview({ source: 'cart', quote, action: 'approve' })
      } catch (error) {
        if (!signal.aborted) setCartError(error.message)
      }
    })
  }

  function approve() {
    if (!review || Date.parse(review.quote.expires_at) <= Date.now()) return
    const current = review
    void run('approval', async signal => {
      setReviewError('')
      if (current.source === 'chat') {
        navigate('chat')
        await chatTurn({ conversation_id: current.conversationId,
          approval: { id: current.quote.approval_id, action: current.action } }, signal)
        setReview(latest => latest?.quote.approval_id === current.quote.approval_id ? null : latest)
        return
      }
      const confirmation = { confirmation_id: current.quote.confirmation_id }
      if (current.quote.requires_extra_approval && current.action === 'approve') {
        setReview({ ...current, action: 'acknowledge_high_value' })
        return
      }
      try {
        if (current.action === 'acknowledge_high_value') {
          await call('/orders/preview', { method: 'POST', body: { ...confirmation, acknowledge_high_value: true }, signal })
        }
        const order = await call('/orders', { method: 'POST', body: confirmation, signal })
        recordOrder(order, true)
        track(order.id)
      } catch (error) {
        if (!signal.aborted) {
          setReviewError(error.message)
          if (['invalid_confirmation', 'preview_changed'].includes(error.code)) setCartError(error.message)
        }
      } finally {
        if (!signal.aborted) await refreshCart(signal)
      }
    })
  }

  async function saveProfile(body) {
    return run('profile', async signal => {
      const updated = await call('/profile', { method: 'PATCH', body, signal })
      setProfile(updated)
      setReview(null)
      await refreshCart(signal)
      return updated
    })
  }

  const busy = !!activity
  const items = cart?.items.reduce((total, item) => total + item.quantity, 0) ?? 0
  const cartPanel = <Cart cart={cart} authenticated={!!token} busy={busy} loading={cartLoading} error={cartError}
    refresh={() => { setCartLoading(true); void run('cart', refreshCart) }} update={changeQuantity} review={previewOrder}
    browse={() => browse()} />

  return <div className="app-shell">
    <div className="workspace">
      <header className="topbar">
        <div className="topbar-inner">
          <Brand go={() => navigate('chat')} />
          <Navigation page={page} select={navigate} />
          <div className="header-actions">
            <button className="location" aria-label={`Delivery location: ${profile?.city || 'choose city'}`} onClick={() => navigate('profile')}>
              <span className="location-icon"><Icon name="pin" size={18} /></span>
              <span><small>Deliver to</small><strong>{profile?.city || 'Choose city'}</strong></span>
              <Icon name="chevron" size={13} />
            </button>
            <button className="icon-button mobile-cart-button" aria-label={`Open cart, ${items} items`}
              onClick={() => setMobileCart(true)}><Icon name="bag" size={19} />{items > 0 && <span>{items}</span>}</button>
            {token ? <button className="account-button" onClick={() => navigate('profile')} aria-label="Open profile">
              {email ? email[0].toUpperCase() : <Icon name="user" size={19} />}
            </button> : <button className="button primary header-signin" onClick={() => onAuth('login', page)}>
              <Icon name="user" size={17} /> Sign in
            </button>}
          </div>
        </div>
      </header>
      <Navigation page={page} select={navigate} mobile />
      <main className="main-layout">
        <div className="main-column">
          <div className="page-heading">
            <div><h1>{pages[page].title}</h1>
              {page === 'menu' && <p>Browse dishes and restaurants for your delivery profile.</p>}
              {page === 'orders' && <p>Track a delivery or revisit past orders.</p>}
              {page === 'profile' && <p>Manage your delivery details and food preferences.</p>}
            </div>
            {page === 'chat' && <button className="button secondary new-chat" disabled={busy} onClick={newChat}><Icon name="plus" size={18} /> New chat</button>}
          </div>
          {sessionMessage && <Notice>{sessionMessage}</Notice>}
          {orderNotice && <div className="order-notice"><Notice success>{orderNotice}</Notice>
            {page !== 'orders' && <button className="text-button" onClick={() => track(orderId)}>Track order</button>}</div>}
          {page === 'chat' && <Chat turns={turns} draft={draft} setDraft={setDraft} send={send} track={track} browse={browse}
            streaming={activity === 'chat' || activity === 'approval'} blocked={busy}
            voiceLanguage={voiceLanguage} setVoiceLanguage={setVoiceLanguage} readAloud={readAloud} setReadAloud={setReadAloud} />}
          {page === 'menu' && token && <Catalog key={menuFilter} initialFilter={menuFilter}
            token={token} limits={cart?.effective_limits} ask={askAbout} expire={expire} />}
          {page === 'orders' && token && <Orders call={call} initialOrderId={orderId} />}
          {page === 'profile' && token && (profile ? <ProfileForm profile={profile} email={email} logout={logout}
            save={saveProfile} blocked={busy} /> : accountError ? <div className="surface center-state">
              <Notice>{accountError}</Notice><button className="button secondary" onClick={() => { setAccountError(''); setAccountAttempt(n => n + 1) }}>Retry profile</button>
            </div> : <p className="surface center-state" role="status">Loading your profile…</p>)}
        </div>
        <aside className="desktop-cart" aria-label="Cart panel">{cartPanel}</aside>
      </main>
      <footer className="app-footer"><span>Simulated ordering</span>
        <button className="connection" type="button" onClick={checkHealth} disabled={health === 'Checking API'}
          title="Check API connection" data-online={health === 'API online'}><i /> <span>{health}</span></button>
      </footer>
    </div>
    {mobileCart && <Modal title="Cart" onClose={() => setMobileCart(false)} className="mobile-cart">{cartPanel}</Modal>}
    {review && <Checkout key={`${review.source}-${review.quote.approval_id ?? review.quote.confirmation_id}-${review.action}`}
      review={review} busy={busy} error={reviewError} approve={approve} close={() => setReview(null)} />}
  </div>
}

export default function App() {
  const [token, setToken] = useState(null)
  const [page, setPage] = useState('chat')
  const [draft, setDraft] = useState('')
  const [auth, setAuth] = useState(null)
  const [sessionMessage, setSessionMessage] = useState('')
  const [health, setHealth] = useState('Checking API')
  const [attempt, setAttempt] = useState(0)
  const [voiceLanguage, setVoiceLanguage] = useState(DEFAULT_VOICE_LANGUAGE)
  const [readAloud, setReadAloud] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort('timeout'), 5000)
    setHealth('Checking API')
    api('/health', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setHealth(result.status === 'ok' ? 'API online' : 'API unavailable') })
      .catch(() => { if (!controller.signal.aborted || controller.signal.reason === 'timeout') setHealth('API unavailable') })
      .finally(() => clearTimeout(timer))
    return () => { clearTimeout(timer); controller.abort() }
  }, [attempt])

  const logout = useCallback(() => {
    setToken(null)
    setPage('chat')
    setDraft('')
    setAuth(null)
    setSessionMessage('')
  }, [])

  const expire = useCallback(() => {
    logout()
    setSessionMessage('Your session ended. Sign in to continue.')
  }, [logout])

  function navigate(value) {
    if (value !== 'chat' && !token) {
      setAuth({ mode: 'login', page: value })
      return
    }
    setPage(value)
    window.scrollTo(0, 0)
  }

  return <>
    <Workspace key={token ? 'signed-in' : 'guest'} page={page} navigate={navigate} token={token} draft={draft}
      setDraft={setDraft} onAuth={(mode, page) => setAuth({ mode, page })} logout={logout} expire={expire}
      health={health} checkHealth={() => setAttempt(n => n + 1)} sessionMessage={sessionMessage}
      voiceLanguage={voiceLanguage} setVoiceLanguage={setVoiceLanguage} readAloud={readAloud} setReadAloud={setReadAloud} />
    {auth && <AuthDialog initialMode={auth.mode} onClose={() => setAuth(null)} onAuthenticated={value => {
      setToken(value)
      setPage(auth.page)
      setSessionMessage('')
      setAuth(null)
    }} />}
  </>
}
