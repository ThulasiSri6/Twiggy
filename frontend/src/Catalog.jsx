import { useEffect, useState } from 'react'
import { money } from './api.js'
import { catalogArguments, catalogTool } from './catalogApi.js'
import { Notice } from './Account.jsx'
import { Icon } from './icons.jsx'
import thali from './assets/vegetarian-thali.jpg'
import rice from './assets/spiced-rice.jpg'
import samosa from './assets/samosa-table.jpg'

const filters = [
  { id: 'all', label: 'All matches' }, { id: 'vegetarian', label: 'Vegetarian', icon: 'leaf' },
  { id: 'fastest', label: 'Fastest delivery', icon: 'clock' }, { id: 'spicy', label: 'Spicy', icon: 'flame' },
]
const dietLabels = { veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }
const photos = [thali, rice, samosa]

function Photo({ index }) {
  return <div className="catalog-photo">
    <img src={photos[index % photos.length]} alt="" loading="lazy" />
    <small>Illustrative photo</small>
  </div>
}

function Meta({ rating, eta }) {
  return <div className="dish-meta">
    {rating != null && <span aria-label={`Rated ${rating} out of 5`}><Icon name="star" size={15} /> {rating.toFixed(1)}</span>}
    {eta != null && <span><Icon name="clock" size={16} /> {eta} min</span>}
  </div>
}

function DishCard({ dish, index, ask }) {
  return <article className="catalog-card">
    <Photo index={index} />
    <div className="catalog-card-body">
      <div className="dish-card-title">
        <h3>{dish.name}</h3><strong>{money(dish.price)}</strong>
      </div>
      <p className="catalog-venue">{dish.restaurant_name}</p>
      <Meta rating={dish.rating} eta={dish.delivery?.eta_minutes} />
      <div className="diet-tags">
        {dish.veg_type in dietLabels && <span className={`diet-tag ${dish.veg_type}`}>{dietLabels[dish.veg_type]}</span>}
        {dish.jain_friendly && <span className="diet-tag veg">Jain-friendly</span>}
      </div>
      <button className="catalog-action" onClick={() => ask(dish)}>
        <Icon name="spark" size={16} /> Ask Genie <Icon name="arrow" size={16} />
      </button>
    </div>
  </article>
}

function RestaurantCard({ restaurant, index, open }) {
  const diets = [...new Set(restaurant.dishes.map(dish => dish.veg_type))]
  return <article className="catalog-card">
    <Photo index={index} />
    <div className="catalog-card-body">
      <div className="dish-card-title"><h3>{restaurant.name}</h3></div>
      <p className="catalog-venue">{restaurant.cuisine} · {restaurant.city}</p>
      <Meta rating={restaurant.rating} eta={restaurant.fastest_delivery?.eta_minutes} />
      <div className="diet-tags">{diets.filter(diet => diet in dietLabels).map(diet => (
        <span key={diet} className={`diet-tag ${diet}`}>{dietLabels[diet]}</span>
      ))}</div>
      <div className="restaurant-card-footer">
        <strong>From {money(restaurant.min_price)}</strong>
        <button className="catalog-action" onClick={() => open(restaurant)}>View menu <Icon name="chevron" size={15} /></button>
      </div>
    </div>
  </article>
}

export function Catalog({ token, limits, initialFilter, ask, expire }) {
  const [text, setText] = useState('')
  const [search, setSearch] = useState({
    term: '', kind: 'dishes', filter: initialFilter, offset: 0, restaurant: null,
  })
  const [page, setPage] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const restaurant = search.restaurant
  const showRestaurants = search.kind === 'restaurants' && !restaurant

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setPage(null)
    setError('')
    catalogTool(restaurant ? 'get_menu' : 'search_restaurants', catalogArguments(search, limits), {
      token, signal: controller.signal,
    }).then(result => {
      if (!controller.signal.aborted) setPage(result)
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error.status === 401) expire()
      else setError(error.message)
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [token, search, restaurant, limits, expire, attempt])

  function setQuery(update) {
    setSearch(current => ({ ...current, offset: 0, ...update }))
  }

  const dishes = restaurant ? page?.items : page?.items.flatMap(row => row.dishes.slice(0, 2))
  const empty = showRestaurants ? !page?.items.length : !dishes?.length
  return <section className="catalog" aria-label="Live MCP catalog">
    <div className="surface catalog-controls">
      <div className="catalog-top">
        <div className="segmented" aria-label="Browse by">
          {['dishes', 'restaurants'].map(kind => <button key={kind} type="button"
            aria-pressed={!restaurant && search.kind === kind} onClick={() => setQuery({ kind, restaurant: null })}>
            <Icon name={kind === 'dishes' ? 'fork' : 'pin'} size={16} />{kind === 'dishes' ? 'Dishes' : 'Restaurants'}
          </button>)}
        </div>
        <form className="catalog-search" onSubmit={event => {
          event.preventDefault()
          setQuery({ term: text.trim(), restaurant: null })
        }}>
          <Icon name="search" size={18} />
          <input aria-label={showRestaurants ? 'Search restaurants' : 'Search dishes'}
            placeholder={showRestaurants ? 'Search restaurants…' : 'Search dishes…'} value={text}
            onChange={event => setText(event.target.value)} maxLength={100} />
          <button className="button primary">Search</button>
        </form>
      </div>
      <div className="catalog-filters" aria-label="Catalog filters">
        {filters.map(filter => <button key={filter.id} type="button" className="filter-pill"
          aria-pressed={search.filter === filter.id} onClick={() => setQuery({ filter: filter.id })}>
          {filter.icon && <Icon name={filter.icon} size={15} />}{filter.label}
        </button>)}
      </div>
    </div>
    {restaurant && <div className="menu-heading">
      <button className="text-button" onClick={() => setQuery({ restaurant: null })}><Icon name="back" size={17} /> Back to results</button>
      <h2>{page?.restaurant?.name ?? restaurant.name}</h2>
      <p className="muted">{page?.restaurant?.is_open === false ? 'This restaurant is closed.' : restaurant.cuisine}</p>
    </div>}
    {loading ? <div className="catalog-loading" role="status"><Icon name="search" /> Finding live matches…</div>
      : error ? <div className="surface center-state"><Notice>{error}</Notice>
        <button className="button secondary" onClick={() => setAttempt(n => n + 1)}>Try again</button></div>
      : empty ? <div className="surface center-state"><span className="soft-icon"><Icon name="search" /></span>
        <h2>No matches found</h2><p>Try another search or filter.</p></div>
      : <div className="catalog-grid">
        {showRestaurants ? page.items.map((row, index) => <RestaurantCard key={row.id} restaurant={row}
          index={index} open={restaurant => setQuery({ restaurant })} />)
          : dishes.map((dish, index) => <DishCard key={dish.id} dish={dish} index={index} ask={ask} />)}
      </div>}
    {page && (page.total > page.limit || search.offset > 0) && <div className="catalog-pagination">
      <button className="button secondary" disabled={!search.offset || loading}
        onClick={() => setSearch(current => ({ ...current, offset: Math.max(0, current.offset - page.limit) }))}>
        <Icon name="back" size={15} /> Previous
      </button>
      <button className="button secondary" disabled={search.offset + page.limit >= page.total || loading}
        onClick={() => setSearch(current => ({ ...current, offset: current.offset + page.limit }))}>
        Next <Icon name="arrow" size={15} />
      </button>
    </div>}
  </section>
}
