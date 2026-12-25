import { useEffect, useId, useRef } from 'react'
import hero from './assets/tandoori-hero.jpg'
import thali from './assets/vegetarian-thali.jpg'
import rice from './assets/spiced-rice.jpg'
import samosaTable from './assets/samosa-table.jpg'
import { Notice } from './Account.jsx'
import { Icon } from './icons.jsx'
import { MAX_TRANSCRIPT_LENGTH, VOICE_LANGUAGES } from './speech.js'
import { useVoice } from './useVoice.js'
import { parseAssistantText, parseInlineText } from './chatFormatting.js'

const prompts = [
  { icon: 'leaf', color: 'green', title: 'Vegetarian favourites', text: 'Find vegetarian favourites near me.', photo: thali },
  { icon: 'clock', color: 'gold', title: 'A quick bite', text: 'What can get here the fastest?', photo: samosaTable },
  { icon: 'flame', color: 'rose', title: 'Turn up the heat', text: 'Find a spicy dish for dinner.', photo: rice },
]
const toolTitles = {
  search_restaurants: 'Search restaurants', get_menu: 'Get menu', add_to_cart: 'Update cart',
  view_cart: 'View cart', preview_order: 'Preview order', place_order: 'Place order',
  track_order: 'Track order', cancel_order: 'Cancel order', remember_restrictions: 'Save chat preferences',
}
const toolStates = {
  running: 'Running', success: 'Completed', failed: 'Rejected', interrupted: 'Interrupted',
}
const toolStateIcons = { running: 'clock', success: 'check', failed: 'alert', interrupted: 'close' }

function Trace({ calls, browse }) {
  const count = calls.length
  if (!count) return null
  return <details className="trace">
    <summary><Icon name="tool" size={17} /> <span>Tool activity</span><small>{count}</small>
      <Icon name="chevron" size={15} className="trace-chevron" />
    </summary>
    <ul>{calls.map((call, index) => <li key={index}>
      <span className={`trace-marker ${call.status}`}><Icon name={toolStateIcons[call.status]} size={14} /></span>
      <div>{toolTitles[call.name] || 'Commerce tool'}<code>{call.name}</code></div>
      <span className={`trace-status ${call.status}`}>{toolStates[call.status]}</span>
    </li>)}</ul>
    {calls.some(call => ['search_restaurants', 'get_menu'].includes(call.name) && call.status === 'success') &&
      <button type="button" className="text-button trace-link" onClick={() => browse()}>
        Browse live menu <Icon name="arrow" size={15} />
      </button>}
  </details>
}

function inlineText(text) {
  return parseInlineText(text).map((part, i) => part.type === 'bold'
    ? <strong key={i}>{part.text}</strong>
    : part.type === 'italic' ? <em key={i}>{part.text}</em> : part.text)
}

function AssistantText({ text }) {
  return <div className="assistant-text">{parseAssistantText(text).map((block, index) =>
    block.type === 'text' ? <span key={index}>{inlineText(block.text)}</span> :
      <div className="assistant-table-wrap" key={index} role="region" aria-label="Genie response table" tabIndex={0}>
        <table><thead><tr>{block.header.map((cell, i) => <th scope="col" key={i}>{inlineText(cell)}</th>)}</tr></thead>
          <tbody>{block.rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{inlineText(cell)}</td>)}</tr>)}</tbody>
        </table>
      </div>
  )}</div>
}

const recordingLabels = {
  starting: 'Waiting for microphone…', listening: 'Listening…',
  processing: 'Processing speech…', review: 'Review your transcript',
}

function VoiceReview({ voice, language, useTranscript, fits }) {
  if (voice.phase === 'idle') return null
  const review = voice.phase === 'review'
  return <div className="voice-review">
    <div className="voice-review-heading">
      <span className={`voice-waves ${voice.phase === 'listening' ? 'active' : ''}`} aria-hidden="true">
        <i /><i /><i /><i /><i />
      </span>
      <strong role="status">{recordingLabels[voice.phase]}</strong>
    </div>
    {review ? <textarea aria-label="Voice transcript" lang={language} rows={2} maxLength={MAX_TRANSCRIPT_LENGTH}
      value={voice.transcript} onChange={event => voice.setTranscript(event.target.value)} />
      : <p className="voice-live-transcript" aria-label="Live transcript" lang={language}>
        {voice.transcript || 'Recognized words will appear here.'}
      </p>}
    {review && !fits && <p className="field-hint">Shorten your transcript or message to fit in the composer.</p>}
    <div className="voice-review-actions">
      <button className="button secondary" type="button" onClick={voice.cancelRecording}>Cancel</button>
      {review ? <button className="button primary" type="button" disabled={!fits || !voice.transcript.trim()}
        onClick={useTranscript}>Use transcript</button>
        : <button className="button secondary" type="button" disabled={voice.phase === 'processing'}
          onClick={voice.stopRecording}><Icon name="stop" size={15} /> Stop recording</button>}
    </div>
  </div>
}

export function Chat({ turns, draft, setDraft, send, streaming, blocked, track, browse,
  voiceLanguage, setVoiceLanguage, readAloud, setReadAloud }) {
  const transcript = useRef(null)
  const editor = useRef(null)
  const following = useRef(true)
  const privacyId = useId()
  const voice = useVoice(voiceLanguage)
  const { speak } = voice
  const completedTurn = turns.findLast(turn => turn.complete && turn.text)
  const lastOffered = useRef(completedTurn?.id)
  const voiceOpen = voice.phase !== 'idle'
  const voiceDraft = [draft.trimEnd(), voice.transcript.trim()].filter(Boolean).join('\n')

  useEffect(() => {
    const box = transcript.current
    if (box && following.current) box.scrollTop = box.scrollHeight
  }, [turns, streaming])

  useEffect(() => {
    if (!completedTurn || lastOffered.current === completedTurn.id) return
    lastOffered.current = completedTurn.id
    if (readAloud && !voiceOpen) speak(completedTurn.text, completedTurn.language)
  }, [completedTurn, readAloud, speak, voiceOpen])

  function submit(event) {
    event.preventDefault()
    if (!draft.trim() || blocked || voiceOpen) return
    voice.stopSpeaking()
    following.current = true
    send(draft.trim())
  }

  function useTranscript() {
    if (!voice.transcript.trim() || voiceDraft.length > MAX_TRANSCRIPT_LENGTH) return
    setDraft(voiceDraft)
    voice.cancelRecording()
    editor.current?.focus()
  }

  return <section className="chat-screen" aria-label="Genie conversation">
    {!turns.length ? <div className="chat-welcome">
      <div className="welcome-hero">
        <img className="hero-photo" src={hero} alt="" fetchPriority="high" />
        <div className="hero-copy">
          <span className="hero-mark"><Icon name="spark" size={22} /></span>
          <h2>What are you<br /><em>craving today?</em></h2>
          <p>Tell Genie what sounds good. Find local dishes that fit your taste, timing, and budget.</p>
          <button className="hero-menu" onClick={() => browse()}><Icon name="fork" size={17} /> Explore the live menu <Icon name="arrow" size={17} /></button>
        </div>
      </div>
      <section className="suggestions" aria-label="Suggested prompts">
        <h3>Try asking Genie</h3>
        <div className="prompt-grid">
          {prompts.map(prompt => <button key={prompt.title} className="prompt" disabled={blocked} onClick={() => {
            setDraft(prompt.text)
            editor.current?.focus()
          }}>
            <span className="prompt-photo"><img src={prompt.photo} alt="" /></span>
            <span className="prompt-content">
              <span className="prompt-title"><Icon name={prompt.icon} size={16} /><strong>{prompt.title}</strong>
                <Icon className="prompt-arrow" name="arrow" size={17} /></span>
              <span>{prompt.text}</span>
            </span>
          </button>)}
        </div>
      </section>
    </div> : <div className="transcript" ref={transcript} onScroll={event => {
      const box = event.currentTarget
      following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 100
    }} role="log" aria-label="Conversation messages">
      {turns.map((turn, index) => <article className="turn" key={turn.id}>
        {turn.message && <div className="user-message">{turn.message}</div>}
        <div className="genie-message">
          <span className="genie-avatar"><Icon name="spark" size={17} /></span>
          <div className="turn-body">
            <div className="speaker">Genie</div>
            {turn.text && <div className="assistant-bubble" lang={turn.language}><AssistantText text={turn.text} /></div>}
            {voice.canSpeak && turn.complete && turn.text && <button className="text-button voice-replay" type="button"
              disabled={voiceOpen} onClick={() => speak(turn.text, turn.language)}>
              <Icon name="volume" size={16} /> Replay reply
            </button>}
            <Trace calls={turn.calls} browse={browse} />
            {turn.errors.map((error, i) => <Notice key={i}>{error}</Notice>)}
            {turn.order && <button className="order-link button secondary" onClick={() => track(turn.order.id)}>
              <Icon name="orders" size={17} /> View order #{turn.order.id} <Icon name="chevron" size={15} />
            </button>}
            {streaming && index === turns.length - 1 && !turn.text && <span className="thinking" role="status">
              <i />{turn.calls.length ? 'Working on your request…' : 'Genie is thinking…'}
            </span>}
          </div>
        </div>
      </article>)}
    </div>}
    <form className="composer" onSubmit={submit}>
      <VoiceReview voice={voice} language={voiceLanguage} useTranscript={useTranscript} fits={voiceDraft.length <= MAX_TRANSCRIPT_LENGTH} />
      <div className="composer-input">
        <span className="composer-spark"><Icon name="spark" size={21} /></span>
        <textarea ref={editor} aria-label="Message Genie" lang={voiceLanguage} placeholder="Ask Genie for something delicious…" rows={2}
          maxLength={MAX_TRANSCRIPT_LENGTH} value={draft} onChange={event => setDraft(event.target.value)}
          onKeyDown={event => {
            if (!event.nativeEvent.isComposing && event.key === 'Enter' && !event.shiftKey) submit(event)
          }} />
        <button className="icon-button mic-button" type="button" aria-label="Start voice input"
          aria-describedby={privacyId} disabled={!voice.canRecognize || blocked || voiceOpen}
          onClick={voice.startRecording}><Icon name="mic" size={21} /></button>
        <button className="send-button" type="submit" aria-label="Send message" disabled={blocked || voiceOpen || !draft.trim()}>
          <Icon name="send" size={20} /> <span>Send</span>
        </button>
      </div>
      <div className="voice-preferences">
        <label className="voice-language">Voice language
          <select value={voiceLanguage} disabled={voiceOpen || blocked} onChange={event => {
            voice.stopSpeaking()
            setVoiceLanguage(event.target.value)
          }}>
            {Object.entries(VOICE_LANGUAGES).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
          </select>
        </label>
        <button className="button secondary voice-toggle" type="button" aria-pressed={readAloud}
          disabled={!voice.canSpeak} onClick={() => {
            if (readAloud) voice.stopSpeaking()
            setReadAloud(!readAloud)
          }}>
          <Icon name={readAloud ? 'volume' : 'mute'} size={18} /> Read replies aloud
        </button>
        {voice.playback !== 'idle' && <div className="voice-playback">
          <span role="status">{voice.playback === 'speaking' ? 'Speaking…' : 'Preparing speech…'}</span>
          <button type="button" className="text-button" onClick={voice.stopSpeaking}>
            <Icon name="stop" size={15} /> Stop playback
          </button>
        </div>}
      </div>
      {voice.inputError && <Notice>{voice.inputError}</Notice>}
      {voice.playbackError && <Notice>{voice.playbackError}</Notice>}
      <p className="composer-hint" id={privacyId}>
        {voice.canRecognize
          ? 'Your browser may send microphone audio to its recognition service. Review the transcript before sending.'
          : 'Voice input requires a supported browser and HTTPS or localhost. You can still type.'}{' '}
        {!voice.canSpeak && 'Spoken replies are unavailable in this browser. '}
        Orders always require your confirmation.
      </p>
    </form>
  </section>
}
