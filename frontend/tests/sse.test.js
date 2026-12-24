import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readEvents } from '../src/api.js'

test('handles split UTF-8 and frame boundaries in a chat response', async () => {
  const encode = new TextEncoder()
  const wire = encode.encode(
    'event: start\r\ndata: {"conversation_id":"test"}\r\n\r\n' +
    'event: assistant_delta\ndata: {"text":"₹343"}\n\n' +
    'event: done\ndata: {}\n\n',
  )
  const body = new ReadableStream({
    start(controller) {
      for (let i = 0; i < wire.length; i += 2) controller.enqueue(wire.slice(i, i + 2))
      controller.close()
    },
  })
  const received = []
  await readEvents(body, (name, value) => received.push([name, value]))
  assert.deepEqual(received, [
    ['start', { conversation_id: 'test' }], ['assistant_delta', { text: '₹343' }], ['done', {}],
  ])
})

test('reports a lost connection when the stream ends before done', async () => {
  const body = new Response('event: assistant_delta\ndata: {"text":"partial"}\n\n').body
  await assert.rejects(readEvents(body, () => {}), /stream ended early/)
})
