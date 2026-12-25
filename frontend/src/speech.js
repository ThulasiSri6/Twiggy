export const DEFAULT_VOICE_LANGUAGE = 'en-IN'
export const VOICE_LANGUAGES = {
  'en-IN': 'English (India)',
  'hi-IN': 'Hindi',
  'ta-IN': 'Tamil',
  'te-IN': 'Telugu',
  'ml-IN': 'Malayalam',
  'kn-IN': 'Kannada',
}

export const MAX_TRANSCRIPT_LENGTH = 2000

export function readTranscript(results) {
  return Array.from(results, result => result[0]?.transcript?.trim() ?? '')
    .filter(Boolean).join(' ').slice(0, MAX_TRANSCRIPT_LENGTH)
}

export function recognitionError(code) {
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Microphone access was denied. Allow it in your browser settings, or type your request.'
    case 'audio-capture':
      return 'No microphone was available. Check your device or type your request.'
    case 'network':
      return 'The browser’s recognition service could not connect. Try again or type your request.'
    case 'language-not-supported':
      return 'The browser’s recognition service does not support this language. Choose another language or type.'
    case 'no-speech':
      return 'No speech was recognized. Try again or type your request.'
    default:
      return 'Speech recognition stopped. Try again or type your request.'
  }
}

function languageTag(value) {
  return value.toLowerCase().replaceAll('_', '-')
}

export function chooseVoice(voices, locale) {
  const tag = languageTag(locale)
  const language = tag.split('-')[0]
  const exact = voices.filter(voice => languageTag(voice.lang) === tag)
  const matches = exact.length ? exact : voices.filter(voice => languageTag(voice.lang).split('-')[0] === language)
  return matches.find(voice => /natural|neural/i.test(voice.name))
    ?? matches.find(voice => voice.default)
    ?? matches[0]
}

export function speechText(text) {
  return text.replace(/^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/gm, '')
    .replace(/^\s*\|\s*|\s*\|\s*$/gm, '')
    .replace(/\|/g, ', ')
    .replace(/^\s*(?:#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)/gm, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[*_`]/g, '').replace(/\s*\n\s*/g, ' ').trim()
}
