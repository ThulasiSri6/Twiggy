import { ApiError } from './api.js'

const MCP_VERSION = '2026-07-28'

export async function catalogTool(name, args, { token, signal }) {
  if (name !== 'search_restaurants' && name !== 'get_menu') {
    throw new Error('Choose a catalog tool.')
  }
  // The existing MCP v2 endpoint serves stateless Streamable HTTP in JSON mode.
  const response = await fetch('/mcp', {
    method: 'POST', signal, cache: 'no-store',
    headers: {
      Authorization: `Bearer ${token}`, 'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': MCP_VERSION,
      'Mcp-Method': 'tools/call', 'Mcp-Name': name,
    },
    body: JSON.stringify({
      jsonrpc: '2.0', id: 1, method: 'tools/call',
      params: {
        name, arguments: args,
        _meta: {
          'io.modelcontextprotocol/protocolVersion': MCP_VERSION,
          'io.modelcontextprotocol/clientInfo': { name: 'twiggy-genie-web', version: '1.0.0' },
          'io.modelcontextprotocol/clientCapabilities': {},
        },
      },
    }),
  }).catch(error => {
    if (signal?.aborted) throw error
    throw new Error('Could not reach the live menu. Try again.')
  })
  const payload = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, payload?.detail)
  const result = payload?.result
  if (result?.isError) throw new ApiError(response.status, result.structuredContent)
  const page = result?.structuredContent
  if (payload?.id !== 1 || !Array.isArray(page?.items)) {
    throw new Error('The live menu did not return a catalog page.')
  }
  return page
}

const dietOrder = ['nonveg', 'eggetarian', 'veg', 'jain']

export function catalogArguments(search, limits = {}) {
  const { term, kind, filter, offset, restaurant } = search
  const diet = dietOrder[Math.max(dietOrder.indexOf(limits.diet), filter === 'vegetarian' ? 2 : -1)]
  return {
    offset, limit: restaurant ? 9 : 4, sort: filter === 'fastest' ? 'eta' : 'rating',
    ...(diet && { diet }),
    ...(limits.allergens?.length && { allergens: limits.allergens }),
    ...(limits.budget && { max_price: limits.budget }),
    ...(limits.max_eta && { max_eta: limits.max_eta }),
    ...(filter === 'spicy' && { min_spice: 4 }),
    ...(restaurant ? { restaurant_id: restaurant.id } : term && {
      [kind === 'restaurants' ? 'restaurant_name' : 'dish_name']: term,
    }),
  }
}
