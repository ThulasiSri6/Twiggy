import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Icon } from './icons.jsx'
import thali from './assets/vegetarian-thali.jpg'

const cities = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']
const diets = { veg: 'Vegetarian', nonveg: 'Non-vegetarian', jain: 'Jain', eggetarian: 'Eggetarian' }
const allergens = { peanut: 'Peanuts', tree_nut: 'Tree nuts', dairy: 'Dairy', gluten: 'Gluten', soy: 'Soy', egg: 'Egg', shellfish: 'Shellfish' }

function CityOptions() {
  return cities.map(city => <option key={city}>{city}</option>)
}

export function Notice({ children, success = false }) {
  return <p className={success ? 'notice success' : 'notice'} role={success ? 'status' : 'alert'}>
    <Icon name={success ? 'check' : 'alert'} size={17} />{children}
  </p>
}

export function Modal({ title, children, onClose, locked = false, className = '', photo }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => { if (dialog.open) dialog.close() }
  }, [])

  return <dialog ref={ref} className={`modal ${className}`} aria-label={title}
    onCancel={event => { event.preventDefault(); if (!locked) onClose() }}>
    <div className="modal-layout">
      {photo && <div className="modal-photo" aria-hidden="true"><img src={photo} alt="" />
        <span className="brand-mark"><Icon name="bowl" size={24} /></span>
      </div>}
      <div className="modal-content">
        <div className="modal-heading">
          <h2>{title}</h2>
          <button type="button" className="icon-button" aria-label="Close dialog" disabled={locked} onClick={onClose}><Icon name="close" /></button>
        </div>
        {children}
      </div>
    </div>
  </dialog>
}

export function AuthDialog({ initialMode, onClose, onAuthenticated }) {
  const [mode, setMode] = useState(initialMode)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const signup = mode === 'signup'

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    const data = new FormData(event.currentTarget)
    const body = { email: data.get('email').trim(), password: data.get('password') }
    if (signup) body.profile = { city: data.get('city') }
    try {
      const result = await api(`/auth/${mode}`, { method: 'POST', body })
      onAuthenticated(result.token)
    } catch (error) {
      setError(error.message)
      setBusy(false)
    }
  }

  return <Modal title={signup ? 'Create your account' : 'Welcome back'} onClose={onClose} locked={busy}
    className="auth-dialog" photo={thali}>
    <p className="muted">{signup ? 'Set up your delivery city and start a chat with Genie.' : 'Sign in to chat, manage your cart and see your orders.'}</p>
    <form className="form-stack" onSubmit={submit}>
      <label>Email<input name="email" type="email" autoComplete="email" required maxLength={320} /></label>
      <label>Password<input name="password" type="password" autoComplete={signup ? 'new-password' : 'current-password'}
        required minLength={signup ? 12 : undefined} maxLength={256} key={mode} /></label>
      {signup && <label>Delivery city<select name="city"><CityOptions /></select></label>}
      {signup && <p className="field-hint">Use at least 12 characters for your password.</p>}
      {error && <Notice>{error}</Notice>}
      <button className="button primary auth-submit" disabled={busy}>{busy ? 'Please wait…' : signup ? 'Create account' : 'Sign in'}
        <Icon name="arrow" size={17} /></button>
    </form>
    <p className="auth-switch">{signup ? 'Already have an account?' : 'New to Twiggy Genie?'}{' '}
      <button className="text-button" disabled={busy} onClick={() => { setMode(signup ? 'login' : 'signup'); setError('') }}>
        {signup ? 'Sign in' : 'Create an account'}
      </button>
    </p>
  </Modal>
}

function profileValues(profile) {
  const { city, diet, allergens, budget, address, lat, lng } = profile
  return { city, diet, allergens, budget: budget ?? '', address: address ?? '', lat: lat ?? '', lng: lng ?? '' }
}

export function ProfileForm({ profile, email, save, logout, blocked }) {
  const [form, setForm] = useState(() => profileValues(profile))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  function field(event) {
    const { name, value } = event.target
    setSaved(false)
    setForm(prev => ({ ...prev, [name]: value }))
  }

  async function submit(event) {
    event.preventDefault()
    if (saving || blocked) return
    setError('')
    setSaved(false)
    if ((form.lat === '') !== (form.lng === '')) {
      setError('Enter both coordinates or clear both fields.')
      return
    }
    const values = {
      city: form.city, diet: form.diet, allergens: form.allergens,
      address: form.address.trim() || null, budget: form.budget === '' ? null : Number(form.budget),
    }
    const changes = Object.fromEntries(Object.entries(values).filter(([key, value]) => (
      JSON.stringify(value) !== JSON.stringify(profile[key])
    )))
    const lat = form.lat === '' ? null : Number(form.lat)
    const lng = form.lng === '' ? null : Number(form.lng)
    if (lat !== profile.lat || lng !== profile.lng) Object.assign(changes, { lat, lng })
    setSaving(true)
    try {
      if (Object.keys(changes).length) setForm(profileValues(await save(changes)))
      setSaved(true)
    } catch (error) {
      setError(error.message)
    } finally {
      setSaving(false)
    }
  }

  return <section className="surface account-panel">
    <div className="profile-line"><span className="profile-avatar"><Icon name="user" size={25} /></span>
      <div><strong>Your account</strong><p>{email}</p></div>
    </div>
    <form className="form-stack" onSubmit={submit}>
      <h2 className="form-heading">Delivery and dining preferences</h2>
      <div className="form-grid">
        <label>Delivery city<select name="city" value={form.city} onChange={field}><CityOptions /></select></label>
        <label>Dietary preference<select name="diet" value={form.diet} onChange={field}>
          {Object.entries(diets).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select></label>
      </div>
      <label>Delivery address<textarea name="address" rows={2} maxLength={500} value={form.address} onChange={field} placeholder="Add an address for your order" /></label>
      <label>Order budget (₹)<input name="budget" type="number" min="1" max="2147483647" step="1"
        value={form.budget} onChange={field} placeholder="Use the default budget" /></label>
      <fieldset className="allergens"><legend>Exclude allergens</legend>
        <div className="allergen-options">
          {Object.entries(allergens).map(([id, name]) => <label key={id}>
            <input type="checkbox" checked={form.allergens.includes(id)} onChange={event => {
              const checked = event.target.checked
              setSaved(false)
              setForm(prev => ({ ...prev, allergens: checked ? [...prev.allergens, id] : prev.allergens.filter(a => a !== id) }))
            }} />{name}
          </label>)}
        </div>
      </fieldset>
      <details className="coordinates">
        <summary>Delivery coordinates</summary>
        <p className="field-hint">Optional. Genie uses your city centre when coordinates are empty.</p>
        <div className="form-grid">
          <label>Latitude<input name="lat" type="number" step="any" min="-90" max="90" value={form.lat} onChange={field} /></label>
          <label>Longitude<input name="lng" type="number" step="any" min="-180" max="180" value={form.lng} onChange={field} /></label>
        </div>
      </details>
      {error && <Notice>{error}</Notice>}
      {saved && <Notice success>Profile saved.</Notice>}
      <div className="form-actions">
        <button className="button primary" disabled={saving || blocked}>{saving ? 'Saving…' : 'Save profile'}</button>
        <button type="button" className="button secondary" onClick={logout}><Icon name="logout" size={17} /> Log out</button>
      </div>
    </form>
  </section>
}
