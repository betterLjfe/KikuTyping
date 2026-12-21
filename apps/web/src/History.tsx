import { useEffect, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import './History.css'

type Session = {
  id: string
  deck_name: string
  started_at: string
  finished_at: string | null
  total_questions: number
  answered_count: number
  correct_count: number
  accuracy: number
}

const size = 20
const format = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'short' })

function localTime(value: string) {
  const utc = /Z|[+-]\d\d:\d\d$/.test(value) ? value : value + 'Z'
  return format.format(new Date(utc))
}

export default function History() {
  const [rows, setRows] = useState<Session[]>()
  const [page, setPage] = useState(0)
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetch(`/api/history?limit=${size+1}&offset=${page*size}`, { signal: controller.signal })
      .then(response => {
        if (response.status === 401) location.assign('/login')
        if (!response.ok) throw Error()
        return response.json()
      })
      .then(setRows)
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [page])

  function go(next: number) {
    setRows(undefined)
    setPage(next)
    window.scrollTo(0,0)
  }

  return <main className="catalog">
    <header className="topbar">
      <a href="/learning" className="brand"><span className="brand-mark">菊</span><span>kiku<span className="brand-light">typing</span></span></a>
      <nav><a href="/learning">Luyện tập</a><a href="/admin">Quản lý</a></nav>
    </header>
    <section className="q-wrap history">
      <div className="q-title"><h1>Lịch sử luyện tập</h1></div>
      {error ? <p role="alert">Không tải được lịch sử. <button onClick={()=>location.reload()}>Thử lại</button></p>
        : !rows ? <p role="status">Đang tải…</p>
        : !rows.length && <p className="q-empty">Bạn chưa có phiên luyện tập nào.</p>}
      {rows?.slice(0,size).map(row => {
        const answered = row.answered_count
        return <article key={row.id}>
          <header>
            <h2>{row.deck_name}</h2>
            <span data-done={!!row.finished_at}>{row.finished_at ? 'Hoàn thành' : answered ? 'Chưa hoàn thành' : 'Chưa trả lời'}</span>
          </header>
          <time><CalendarDays size={14}/>{localTime(row.started_at)}</time>
          <dl>
            <div><dt>Đã nộp</dt><dd>{answered}/{row.total_questions}</dd></div>
            <div><dt>Đúng</dt><dd>{row.correct_count}</dd></div>
            <div><dt>Sai</dt><dd>{answered-row.correct_count}</dd></div>
            <div><dt>Chính xác</dt><dd>{answered ? row.accuracy+'%' : '—'}</dd></div>
          </dl>
          <progress aria-label="Tiến độ" value={answered} max={row.total_questions}/>
        </article>
      })}
      {rows && (page > 0 || rows.length > size) && <nav className="q-pages">
        <button disabled={!page} onClick={()=>go(page-1)}>← Trước</button>
        Trang {page+1}
        <button disabled={rows.length<=size} onClick={()=>go(page+1)}>Sau →</button>
      </nav>}
    </section>
  </main>
}
