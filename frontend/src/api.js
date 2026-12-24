export class ApiError extends Error {
  constructor(status, detail) {
    const first = Array.isArray(detail) ? detail[0] : detail
    super(typeof first === 'string' ? first : first?.message || first?.msg || 'The request could not be completed.')
    this.status = status
    this.code = first?.code
  }
}

async function request(path, { token, method = 'GET', body, signal, accept = 'application/json' } = {}) {
  let response
  try {
    response = await fetch('/api' + path, {
      method, signal, cache: 'no-store',
      headers: {
        Accept: accept,
        ...(token && { Authorization: 'Bearer ' + token }),
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('Could not reach Twiggy Genie. Check the connection and try again.')
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new ApiError(response.status, payload?.detail)
  }
  return response
}

export async function api(path, options) {
  return (await request(path, options)).json()
}

export async function readEvents(body, onEvent) {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let completed = false

  try {
    while (!completed) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop()
      for (const frame of frames) {
        let name = 'message'
        const data = []
        for (const line of frame.split(/\r?\n/)) {
          if (line.startsWith('event:')) name = line.slice(6).trim()
          if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
        }
        if (!data.length) continue
        onEvent(name, JSON.parse(data.join('\n')))
        if (name === 'done') {
          completed = true
          break
        }
      }
      if (done) break
    }
    if (!completed) throw new Error('The chat stream ended early. Check your cart or orders before retrying.')
  } finally {
    try {
      await reader.cancel().catch(() => {})
    } finally {
      reader.releaseLock()
    }
  }
}

export async function streamChat(body, options, onEvent) {
  const response = await request('/chat', { ...options, method: 'POST', body, accept: 'text/event-stream' })
  if (!response.headers.get('content-type')?.startsWith('text/event-stream') || !response.body) {
    throw new Error('Twiggy Genie did not return a chat stream.')
  }
  await readEvents(response.body, onEvent)
}

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
})
export const money = (amount) => currency.format(amount)
