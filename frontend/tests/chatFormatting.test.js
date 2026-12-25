import assert from 'node:assert/strict'
import test from 'node:test'
import { parseAssistantText, parseInlineText } from '../src/chatFormatting.js'
import { speechText } from '../src/speech.js'

test('renders streamed markdown tables as structured rows and preserves surrounding text', () => {
  const text = 'Options:\n\n| Dish | Price |\n|---|---:|\n| **Dosa** | 343 |\n| Idli | 100 |\n\nChoose one.'
  const blocks = parseAssistantText(text)
  assert.deepEqual(blocks[1], { type: 'table', header: ['Dish', 'Price'], rows: [['**Dosa**', '343'], ['Idli', '100']] })
  assert.match(blocks[0].text, /Options:/)
  assert.match(blocks[2].text, /Choose one/)
  assert.doesNotMatch(speechText(text), /\||---/)
})

test('keeps incomplete tables and ordinary pipe text as text', () => {
  assert.deepEqual(parseAssistantText('a | b\n|--'), [{ type: 'text', text: 'a | b\n|--' }])
  assert.deepEqual(parseAssistantText('a | b'), [{ type: 'text', text: 'a | b' }])
})

test('renders bold dish names and italic catalog IDs without showing their markers', () => {
  assert.deepEqual(parseInlineText('**Masala Dosa** – *D0018*'), [
    { type: 'bold', text: 'Masala Dosa' },
    { type: 'text', text: ' – ' },
    { type: 'italic', text: 'D0018' },
  ])
  assert.deepEqual(parseInlineText('An unfinished *marker'), [{ type: 'text', text: 'An unfinished *marker' }])
})
