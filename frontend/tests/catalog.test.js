import assert from 'node:assert/strict'
import { test } from 'node:test'
import { catalogArguments, catalogTool } from '../src/catalogApi.js'

test('catalog search preserves the stricter cart restrictions', () => {
  const search = { term: 'Dosa', kind: 'dishes', filter: 'vegetarian', offset: 0 }
  const limits = { diet: 'jain', allergens: ['peanut'], budget: 500, max_eta: 35 }
  assert.deepEqual(catalogArguments(search, limits), {
    offset: 0, limit: 4, sort: 'rating', diet: 'jain', allergens: ['peanut'],
    max_price: 500, max_eta: 35, dish_name: 'Dosa',
  })
  assert.deepEqual(catalogArguments({ ...search, restaurant: { id: 'R001' }, filter: 'fastest' }, limits), {
    offset: 0, limit: 9, sort: 'eta', diet: 'jain', allergens: ['peanut'],
    max_price: 500, max_eta: 35, restaurant_id: 'R001',
  })
})

test('catalog client sends a read-only modern MCP tool call and returns its structured page', async t => {
  const page = { items: [], limit: 4, offset: 0, total: 0 }
  const fetch = t.mock.method(globalThis, 'fetch', async (_, options) => {
    const data = JSON.parse(options.body)
    return Response.json({ jsonrpc: '2.0', id: data.id, result: { structuredContent: page } })
  })
  assert.deepEqual(await catalogTool('search_restaurants', { limit: 4 }, { token: 'test-token' }), page)
  const [url, options] = fetch.mock.calls[0].arguments
  assert.equal(url, '/mcp')
  assert.equal(options.headers.Authorization, 'Bearer test-token')
  assert.equal(options.headers['Mcp-Method'], 'tools/call')
  assert.equal(options.headers['Mcp-Name'], 'search_restaurants')
  const params = JSON.parse(options.body).params
  assert.deepEqual(params.arguments, { limit: 4 })
  assert.equal(params._meta['io.modelcontextprotocol/protocolVersion'], options.headers['MCP-Protocol-Version'])
  assert.deepEqual(params._meta['io.modelcontextprotocol/clientCapabilities'], {})
  await assert.rejects(catalogTool('place_order', {}, { token: 'test-token' }), /Choose a catalog tool/)
  assert.equal(fetch.mock.callCount(), 1)
})
