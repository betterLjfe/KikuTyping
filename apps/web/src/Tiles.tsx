import { useRef, useState, type PointerEvent } from 'react'

type Props = {
  words: string[]
  rowSizes: number[]
  picks: number[]
  disabled: boolean
  pick: (ids: number[]) => void
}

type Target = 'bank' | number | null

function dropTarget(section: HTMLElement, x: number, y: number): Target {
  const zone = document.elementFromPoint(x, y)?.closest('[data-zone]')
  if (!zone || !section.contains(zone)) return null
  if (zone.getAttribute('data-zone') === 'bank') return 'bank'

  // Find the nearest gap, including both ends of each wrapped row.
  let distance = Infinity
  let gap = 0
  zone.querySelectorAll('button').forEach((button, i) => {
    const rect = button.getBoundingClientRect()
    const dy = Math.max(rect.top - y, y - rect.bottom, 0)
    const after = x >= rect.left + rect.width / 2
    const dx = x - (after ? rect.right : rect.left)
    const d = Math.hypot(dx, dy)
    if (d < distance) {
      distance = d
      gap = after ? i + 1 : i
    }
  })
  return gap
}

export function Tiles({ words, rowSizes, picks, disabled, pick }: Props) {
  const start = useRef<{ pointer: number, id: number, x: number, y: number } | null>(null)
  const dragged = useRef(false)
  const [preview, setPreview] = useState<{ id: number, x: number, y: number, target: Target } | null>(null)

  function begin(event: PointerEvent<HTMLButtonElement>, id: number) {
    if (disabled || event.currentTarget.disabled || event.button !== 0 || !event.isPrimary || start.current) return
    dragged.current = false
    start.current = { pointer: event.pointerId, id, x: event.clientX, y: event.clientY }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function track(event: PointerEvent<HTMLElement>) {
    const origin = start.current
    if (!origin || origin.pointer !== event.pointerId || disabled) return
    const { clientX: x, clientY: y } = event
    if (!dragged.current && Math.hypot(x - origin.x, y - origin.y) < 6) return
    dragged.current = true
    const target = dropTarget(event.currentTarget, x, y)
    if (event.type === 'pointermove') {
      setPreview({ id: origin.id, x, y, target })
      return
    }
    if (target === null) return
    const next = picks.filter(id => id !== origin.id)
    if (target !== 'bank') {
      const old = picks.indexOf(origin.id)
      next.splice(old >= 0 && old < target ? target - 1 : target, 0, origin.id)
    }
    pick(next)
  }

  function finish(event: PointerEvent<HTMLElement>) {
    if (start.current?.pointer !== event.pointerId) return
    start.current = null
    setPreview(null)
  }

  function renderRows(buttons: React.ReactElement[]) {
    let offset = 0
    return rowSizes.map((size, index) => {
      const row = buttons.slice(offset, offset + size)
      const sample = words.slice(offset, offset + size)
      offset += size
      return <span className="tile-row" key={index}>
        <span className="tile-measure" aria-hidden="true">
          {sample.map((word, i) => <span key={i}>{word}</span>)}
        </span>
        <span>{row}</span>
      </span>
    })
  }

  const gap = preview?.target
  return <section className="tiles" onPointerMove={track}
    onPointerUp={event => { track(event); finish(event) }}
    onPointerCancel={finish} onLostPointerCapture={finish}
    onClickCapture={event => {
      if (dragged.current && event.detail && (event.target as Element).closest('[data-zone]')) {
        event.stopPropagation()
      }
      dragged.current = false
    }}>
    <div lang="ja" data-zone="answer" aria-label="Câu đã ghép" aria-live="polite"
      className={typeof gap === 'number' ? 'drop-zone' : ''}>
      {!picks.length && <small lang="vi">Chạm hoặc kéo thẻ vào đây để ghép câu</small>}
      {renderRows(picks.map((id, i) => <button key={id} disabled={disabled}
        className={gap === i ? 'insert-before' : gap === i + 1 && gap === picks.length ? 'insert-after' : ''}
        onPointerDown={event => begin(event, id)}
        onClick={() => pick(picks.filter(value => value !== id))}>{words[id]}</button>))}
    </div>
    <footer>Kéo để đổi vị trí · Chạm để gỡ · {picks.length}/{words.length}
      <button disabled={!picks.length || disabled} onClick={() => pick([])}>Gỡ hết</button>
    </footer>
    <div lang="ja" data-zone="bank" aria-label="Thẻ từ" className={gap === 'bank' ? 'drop-zone' : ''}>
      {words.map((word, id) => <button key={id} disabled={disabled || picks.includes(id)}
        onPointerDown={event => begin(event, id)}
        onClick={() => pick([...picks, id])}>{word}</button>)}
    </div>
    {preview && <span lang="ja" aria-hidden="true" className="tile-preview"
      style={{ left: preview.x, top: preview.y }}>{words[preview.id]}</span>}
  </section>
}
