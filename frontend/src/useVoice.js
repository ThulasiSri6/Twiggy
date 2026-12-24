import { useCallback, useEffect, useRef, useState } from 'react'
import { chooseVoice, readTranscript, recognitionError, speechText, VOICE_LANGUAGES } from './speech.js'

function releaseRecording(recording, session) {
  if (recording.current !== session) return false
  recording.current = null
  clearTimeout(session.timer)
  const recognition = session.recognition
  recognition.onstart = recognition.onresult = recognition.onerror = recognition.onend = null
  return true
}

function abortRecognition(recognition) {
  try {
    recognition.abort()
  } catch {
    // Some browsers have already closed the recognizer when an error arrives.
  }
}

export function useVoice(locale) {
  const [phase, setPhase] = useState('idle')
  const [transcript, setTranscript] = useState('')
  const [inputError, setInputError] = useState('')
  const [playbackError, setPlaybackError] = useState('')
  const [playback, setPlayback] = useState('idle')
  const recording = useRef(null)
  const utterance = useRef(null)
  const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
  const canRecognize = Boolean(Recognition && window.isSecureContext)
  const canSpeak = Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance)

  const stopSpeaking = useCallback(() => {
    if (utterance.current) {
      utterance.current = null
      window.speechSynthesis.cancel()
    }
    setPlayback('idle')
  }, [])

  const abortRecording = useCallback(() => {
    const session = recording.current
    if (session && releaseRecording(recording, session)) abortRecognition(session.recognition)
  }, [])

  useEffect(() => () => {
    abortRecording()
    if (utterance.current) {
      utterance.current = null
      window.speechSynthesis.cancel()
    }
  }, [abortRecording])

  function cancelRecording() {
    abortRecording()
    setPhase('idle')
    setTranscript('')
    setInputError('')
  }

  function startRecording() {
    if (!canRecognize || recording.current) return
    setInputError('')
    if (utterance.current || window.speechSynthesis?.speaking) {
      stopSpeaking()
      setInputError('Playback stopped. Press the microphone again when you’re ready to record.')
      return
    }
    setTranscript('')
    let session
    try {
      const recognition = new Recognition()
      session = { recognition, text: '', stopping: false }
      recording.current = session
      session.finish = (error = '') => {
        if (!releaseRecording(recording, session)) return
        setPhase(session.text ? 'review' : 'idle')
        setInputError(error || (session.text ? '' : recognitionError('no-speech')))
      }
      recognition.lang = locale
      recognition.continuous = true
      recognition.interimResults = true
      recognition.onstart = () => {
        if (recording.current === session && !session.stopping) setPhase('listening')
      }
      recognition.onresult = event => {
        if (recording.current !== session) return
        session.text = readTranscript(event.results)
        setTranscript(session.text)
      }
      recognition.onerror = event => {
        session.finish(recognitionError(event.error))
        abortRecognition(recognition)
      }
      recognition.onend = () => session.finish()
      setPhase('starting')
      recognition.start()
    } catch {
      if (session) releaseRecording(recording, session)
      setPhase('idle')
      setInputError('The microphone could not start. Check your browser permissions or type your request.')
    }
  }

  function stopRecording() {
    const session = recording.current
    if (!session || session.stopping) return
    session.stopping = true
    setPhase('processing')
    session.timer = setTimeout(() => {
      session.finish('The recognition service stopped responding. You can use any text it captured.')
      abortRecognition(session.recognition)
    }, 5000)
    try {
      session.recognition.stop()
    } catch {
      session.finish('The microphone stopped before it could finish processing.')
      abortRecognition(session.recognition)
    }
  }

  const speak = useCallback((text, language) => {
    if (!canSpeak || recording.current) return
    const content = speechText(text)
    if (!content) return
    const synth = window.speechSynthesis
    stopSpeaking()
    const voice = chooseVoice(synth.getVoices(), language)
    if (!voice) {
      setPlaybackError(`No ${VOICE_LANGUAGES[language]} voice is available yet. Try replaying after your browser loads its voices, or read the reply.`)
      return
    }
    const request = new window.SpeechSynthesisUtterance(content)
    request.voice = voice
    request.lang = voice.lang
    request.rate = 0.97
    utterance.current = request
    setPlaybackError('')
    setPlayback('starting')
    const finish = (error = '') => {
      if (utterance.current !== request) return
      utterance.current = null
      setPlayback('idle')
      setPlaybackError(error)
    }
    request.onstart = () => { if (utterance.current === request) setPlayback('speaking') }
    request.onend = () => finish()
    request.onerror = () => finish('Speech playback could not start. Try Replay or read the reply.')
    try {
      synth.speak(request)
    } catch {
      finish('Speech playback could not start. Try Replay or read the reply.')
    }
  }, [canSpeak, stopSpeaking])

  return {
    canRecognize, canSpeak, phase, transcript, setTranscript, inputError, playback, playbackError,
    startRecording, stopRecording, cancelRecording, speak, stopSpeaking,
  }
}
