import { BookOpen, ChevronDown, MessageCircle } from 'lucide-react'
import './Hint.css'

export type HintBlock = { kind: string; cells: string[] }
type Section = { title: string; number?: number; content: HintBlock[] }

const numbered = /^([①-⑳])\s*(.*)$/u
const nuance = /^(?:nuance|sắc thái)\b/iu

function sections(blocks: HintBlock[], text: string) {
  const groups: Section[] = []
  let group: Section = { title: '', content: [] }
  const initial = blocks.length ? blocks : [{ kind: 'text', cells: [text] }]
  for (const block of initial) {
    if (block.kind === 'row' || block.kind === 'header') {
      group.content.push(block)
      continue
    }
    for (const part of block.cells[0].split(/(?=[①-⑳]|Nuance của cả đoạn)/u)) {
      const line = part.trim()
      if (!line) continue
      const match = line.match(numbered)
      const previous = group.content.at(-1)
      if (line.startsWith('→') && previous && ['text', 'item', 'heading'].includes(previous.kind) &&
          !previous.cells[0].includes('→') && /[ぁ-んァ-ヶ一-龯]/u.test(previous.cells[0])) {
        previous.cells[0] += ' ' + line
      } else if (match || (block.kind === 'heading' && !line.includes('→') && !/[。！？]$/u.test(line)) || nuance.test(line)) {
        if (group.title || group.content.length) groups.push(group)
        const number = match ? match[1].charCodeAt(0) - 0x245f : undefined
        let title = match?.[2] ?? line
        // Saved sessions from older servers have no HTML block boundaries.
        const rest = (!blocks.length || block.kind === 'text') && match
          ? title.match(/^(\S+)\s+(.+)$/u) : null
        if (rest) title = rest[1]
        group = { title, number, content: [] }
        if (rest) group.content.push({ kind: 'text', cells: [rest[2]] })
        if (title.startsWith('Nuance của cả đoạn') && title.length > 'Nuance của cả đoạn'.length) {
          group.content.push({ kind: 'text', cells: [title.slice('Nuance của cả đoạn'.length).trim()] })
          group.title = 'Nuance của cả đoạn'
        }
      } else {
        group.content.push({ kind: block.kind, cells: [line] })
      }
    }
  }
  groups.push(group)
  return groups
}

function Content({ items }: { items: HintBlock[] }) {
  const nodes = []
  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    if (item.kind === 'header' || item.kind === 'row') {
      const rows = [item]
      while (items[i + 1]?.kind === 'row') rows.push(items[++i])
      const width = Math.max(...rows.map(row => row.cells.length))
      nodes.push(<div className="hint-table" key={i}><table><tbody>
        {rows.map((row, j) => {
          const Cell = row.kind === 'header' ? 'th' : 'td'
          return <tr key={j}>{row.cells.map((value, k) =>
            <Cell key={k} colSpan={row.cells.length === 1 ? width : 1}>{value}</Cell>)}</tr>
        })}
      </tbody></table></div>)
      continue
    }
    const line = item.cells[0]
    const arrow = line.indexOf('→')
    if (arrow >= 0) {
      const original = line.slice(0, arrow).replace(/^[-・]\s*/, '').trim()
      nodes.push(<div className="hint-example" key={i}>
        {original && <p lang="ja">{original}</p>}
        <p><span aria-hidden="true">→</span> {line.slice(arrow + 1).trim()}</p>
      </div>)
    } else {
      nodes.push(<p className={'hint-' + item.kind} key={i}>{line}</p>)
    }
  }
  return nodes
}

export function Hint({ blocks, text }: { blocks?: HintBlock[] | null; text: string }) {
  const groups = sections(blocks ?? [], text)
  return <details className="hint">
    <summary><BookOpen size={17} /> Gợi ý<ChevronDown size={16} className="hint-chevron" /></summary>
    {groups.map(({ title, number, content }, index) => {
      const context = nuance.test(title)
      const [, term, reading] = title.match(/^(.+?)（([^（）]+)）$/u) ?? []
      const body = <div className="hint-body"><Content items={content} /></div>
      if (!title) return <div key={index}>{body}</div>
      const label = <>
        {context ? <MessageCircle size={17} /> : number && <span className="hint-number">{number}</span>}
        <span>{term || title}{reading && <small lang="ja">{reading}</small>}</span>
      </>
      return content.length ? <details key={index} className={context ? 'hint-context' : ''} open>
        <summary>{label}<ChevronDown size={16} className="hint-chevron" /></summary>
        {body}
      </details> : <h4 key={index}>{label}</h4>
    })}
  </details>
}
