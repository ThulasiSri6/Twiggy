function cells(line) {
  const content = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return content.split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, '|'))
}

export function parseInlineText(text) {
  return text.split(/(\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g).filter(Boolean).map(part => {
    if (part.startsWith('**') && part.endsWith('**')) return { type: 'bold', text: part.slice(2, -2) }
    if (part.startsWith('*') && part.endsWith('*')) return { type: 'italic', text: part.slice(1, -1) }
    return { type: 'text', text: part }
  })
}

export function parseAssistantText(text) {
  const lines = text.split('\n')
  const blocks = []
  let plain = []
  const flush = () => {
    if (plain.length) blocks.push({ type: 'text', text: plain.join('\n') })
    plain = []
  }
  for (let i = 0; i < lines.length; i++) {
    const header = cells(lines[i])
    const separator = i + 1 < lines.length ? cells(lines[i + 1]) : []
    if (lines[i].includes('|') && header.length > 1 && separator.length === header.length &&
      separator.every(cell => /^:?-{3,}:?$/.test(cell))) {
      flush()
      const rows = []
      i++
      while (i + 1 < lines.length && lines[i + 1].trim() && lines[i + 1].includes('|')) {
        const row = cells(lines[++i])
        rows.push(header.map((_, column) => row[column] ?? ''))
      }
      blocks.push({ type: 'table', header, rows })
    } else plain.push(lines[i])
  }
  flush()
  return blocks
}
