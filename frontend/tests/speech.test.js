import assert from 'node:assert/strict'
import test from 'node:test'
import {
  chooseVoice, DEFAULT_VOICE_LANGUAGE, MAX_TRANSCRIPT_LENGTH, readTranscript,
  recognitionError, speechText, VOICE_LANGUAGES,
} from '../src/speech.js'

test('offers the six supported Indian language preferences', () => {
  assert.equal(DEFAULT_VOICE_LANGUAGE, 'en-IN')
  assert.deepEqual(Object.keys(VOICE_LANGUAGES), ['en-IN', 'hi-IN', 'ta-IN', 'te-IN', 'ml-IN', 'kn-IN'])
})

test('reads the current recognition snapshot without duplicating interim results', () => {
  const segment = transcript => [{ transcript }]
  assert.equal(readTranscript([segment('दो डोसे  '), segment('₹500')]), 'दो डोसे ₹500')
  assert.equal(readTranscript([segment('दो डोसे  '), segment('₹500 से कम')]), 'दो डोसे ₹500 से कम')
  assert.equal(readTranscript([segment('a'.repeat(MAX_TRANSCRIPT_LENGTH + 1))]).length, MAX_TRANSCRIPT_LENGTH)
  assert.equal(readTranscript([segment('  '), []]), '')
})

test('prefers a natural exact-locale voice and falls back only within the language', () => {
  const voices = [
    { lang: 'en-US', name: 'English Neural', default: true },
    { lang: 'EN_in', name: 'English India', default: true },
    { lang: 'en-IN', name: 'English India Natural' },
    { lang: 'ta-SG', name: 'Tamil' },
  ]
  assert.equal(chooseVoice(voices, 'en-IN'), voices[2])
  assert.equal(chooseVoice(voices, 'ta-IN'), voices[3])
  assert.equal(chooseVoice(voices, 'hi-IN'), undefined)
})

test('cleans speech formatting and explains microphone failures', () => {
  assert.equal(speechText('## आपका ऑर्डर\n- **दो डोसे**\n- [मेनू](https://example.com)'), 'आपका ऑर्डर दो डोसे मेनू')
  assert.match(recognitionError('not-allowed'), /denied/)
  assert.match(recognitionError('audio-capture'), /No microphone/)
  assert.match(recognitionError('network'), /could not connect/)
  assert.match(recognitionError('language-not-supported'), /does not support this language/)
  assert.match(recognitionError('no-speech'), /No speech/)
})
