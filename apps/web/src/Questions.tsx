import { useEffect, useRef, useState } from 'react'
import { ChevronDown, ImageOff, LayoutGrid, List, X, LogOut, RotateCcw, Search, Trash2 } from 'lucide-react'
import { Hint, type HintBlock } from './Hint'
import './Questions.css'

const labels: Record<string, string> = {
  learning: 'Đang học', new: 'Chưa biết', remembered: 'Đã học', ignored: 'Bỏ qua',
}
type Segment = { text: string; reading: string; status: string }
type Item = {
  lines?: Segment[][]; word_status?: string[]
  id: string; title: string; word: string; words?: string[]; meaning: string; hint: HintBlock[]
  image: string | null; audio: string[]; correct: boolean | null; last: string | null
}
type Result = { admin: boolean; decks: string[]; items: Item[]; total: number; page: number; size: number }
const filters = [
  ['newest', 'Mới nhất'], ['oldest', 'Cũ nhất'], ['unseen', 'Chưa học'],
  ['wrong', 'Sai lần gần nhất'], ['review', 'Lâu chưa ôn'], ['trash', 'Thùng rác'],
]

async function api(path: string, post = false) {
  const res = await fetch(path, post ? { method: 'POST', headers: { 'X-Kiku': '1' }, body: '{}' } : {})
  if (res.status === 401) location.assign('/login')
  if (!res.ok) throw Error(res.status === 403 ? 'Bạn không có quyền thực hiện thao tác này.' : 'Không thể tải dữ liệu. Hãy thử lại.')
  return res.json()
}

function Sentence({ item }: { item: Item }) {
  if (!item.lines?.length) return item.title
  return item.lines.map((line, i) => <span key={i}>
    {i > 0 && <br />}
    {line.map(({ text, status, reading }, j) =>
      <span key={j} data-status={status} title={labels[status]}>
        {reading ? <ruby>{text}<rt>{reading}</rt></ruby> : text}
      </span>)}
  </span>)
}

function Word({ item, index, word }: { item: Item; index: number; word: string }) {
  const status = item.word_status?.[index] ?? ''
  return <span data-status={status} title={labels[status]}>{word}</span>
}

function Preview({ item }: { item: Item }) {
  const [track, setTrack] = useState(0)
  const player = useRef<HTMLAudioElement>(null)
  const [speed, setSpeed] = useState(1)
  const [failed, setFailed] = useState(false)
  const url = item.audio[track]
  return <div className="q-preview">
    {item.image && <img src={item.image} alt="Hình minh họa câu" loading="lazy" />}
    {url && <div className="q-player">
      {item.audio.length > 1 && <select aria-label="Đoạn âm thanh" value={track}
        onChange={e => setTrack(Number(e.target.value))}>
        {item.audio.map((_, i) => <option key={i} value={i}>Đoạn {i + 1}/{item.audio.length}</option>)}
      </select>}
      <select aria-label="Tốc độ nghe" value={speed} onChange={e => {
        setSpeed(Number(e.target.value))
        if (player.current) player.current.playbackRate = Number(e.target.value)
      }}>
        {[0.5, 0.75, 1, 1.25, 1.5].map(rate => <option key={rate} value={rate}>{rate}×</option>)}
      </select>
      <button onClick={() => {
        const audio = player.current!
        audio.currentTime = 0
        void audio.play().catch(() => setFailed(true))
      }}>↺ Nghe lại</button>
      <audio ref={player} controls preload="metadata"
        onLoadedMetadata={e => { e.currentTarget.playbackRate = speed; setFailed(false) }}
        onPlaying={() => setFailed(false)} src={url} onEnded={e => {
          if (track + 1 < item.audio.length) {
            setTrack(track + 1)
            e.currentTarget.src = item.audio[track + 1]
            void e.currentTarget.play().catch(() => { })
          }
        }} onError={e => {
          if (/\.webm$/i.test(e.currentTarget.src)) e.currentTarget.src += '?mp3=true'
          else setFailed(true)
        }} />
      {failed && <span role="alert">Không phát được đoạn âm thanh này.</span>}
    </div>}
    {item.words?.length ? <div className="q-words" lang="ja">{item.words.map((word, i) => <Word key={i} item={item} index={i} word={word} />)}</div> : item.word && <p lang="ja">{item.word}</p>}
    {item.meaning && <p>{item.meaning}</p>}
    {!!item.hint.length && <Hint key={item.id} blocks={item.hint} text={item.meaning} />}
  </div>
}

function Thumbnail({ item }: { item: Item }) {
  const [failed, setFailed] = useState(false)
  const words = item.words?.length ? item.words : item.word ? [item.word] : []
  return <>
    <span className="q-thumb">
      {item.image && !failed
        ? <img src={item.image} loading="lazy" alt="" onError={() => setFailed(true)} />
        : <ImageOff size={26} aria-label="Không có ảnh" />}
    </span>
    {words.length > 0 && <span className="q-words" lang="ja">
      {words.slice(0, 4).map((word, i) => <Word key={i} item={item} index={i} word={word} />)}
      {words.length > 4 && <small>+{words.length - 4}</small>}
    </span>}
  </>
}

function Detail({ item, close }: { item: Item; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = dialog.current!
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog className="q-dialog" ref={dialog} onCancel={close} aria-label="Chi tiết câu hỏi"
    onClick={e => { if (e.target === e.currentTarget) close() }}>
    <div>
      <header><strong>Chi tiết câu hỏi</strong><button aria-label="Đóng" onClick={close}><X size={19} /></button></header>
      <h2 lang="ja"><Sentence item={item} /></h2>
      <Preview item={item} />
    </div>
  </dialog>
}

const csvStatuses = { all: 'Tất cả từ', new: 'Chưa biết', learning: 'Đang học', remembered: 'Đã biết' }
const csvFields = { word: 'Từ', status: 'Trạng thái', meaning: 'Nghĩa', day: 'Ngày nguồn', sentence: 'Câu', source: 'Nguồn' }

function VocabularyExport({ deck }: { deck: string }) {
  const [statuses, setStatuses] = useState<string[]>(['all'])
  const [fields, setFields] = useState(Object.keys(csvFields))
  const [period, setPeriod] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return <section className="q-export" aria-label="Xuất từ vựng CSV">
    <h2>Xuất từ vựng CSV</h2>
    <p>{deck || 'Tất cả bộ thẻ'} · Mỗi từ một dòng theo từng câu. Lọc ngày theo Source, bỏ qua câu thiếu ngày khi lọc.</p>
    <form onSubmit={async e => {
      e.preventDefault()
      const data = new FormData(e.currentTarget)
      if (!fields.length || busy) return
      const status = statuses.join('-')
      const date = String(data.get('period') || '')
      setBusy(true)
      setError('')
      try {
        const params = new URLSearchParams({ deck, period: date })
        statuses.forEach(value => params.append('status', value))
        fields.forEach(value => params.append('fields', value))
        const res = await fetch('/api/vocabulary.csv?' + params)
        if (res.status === 204) return setError('Không có từ phù hợp.')
        if (res.status === 401) return setError('Phiên đã hết hạn. Hãy đăng nhập lại.')
        if (res.status === 403) return setError('Chỉ quản trị viên được xuất từ vựng.')
        if (res.status === 404) return setError('Máy chủ chưa có chức năng xuất CSV (404). Hãy cập nhật và khởi động lại máy chủ.')
        if (res.status === 422) return setError('Kiểm tra lại ngày hoặc tháng đã chọn.')
        if (!res.ok) return setError(`Máy chủ không xuất được CSV (HTTP ${res.status}).`)
        if (!res.headers.get('content-type')?.includes('text/csv')) return setError('Máy chủ trả về sai định dạng tệp CSV.')
        const link = document.createElement('a')
        link.href = URL.createObjectURL(await res.blob())
        link.download = ['kiku', status, date].filter(Boolean).join('-') + '.csv'
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
      } catch {
        setError('Tải CSV bị gián đoạn. Hãy kiểm tra kết nối tới máy chủ.')
      } finally {
        setBusy(false)
      }
    }}>
      <fieldset className="q-status-options">
        <legend>Trạng thái từ</legend>
        {Object.entries(csvStatuses).map(([key, label]) =>
          <label key={key}><input type="checkbox" checked={statuses.includes(key)} onChange={e => {
            const others = statuses.filter(value => value !== 'all' && value !== key)
            if (key === 'all') setStatuses(['all'])
            else if (e.target.checked) setStatuses([...others, key])
            else setStatuses(others.length ? others : ['all'])
          }} />{label}</label>)}
      </fieldset>
      <fieldset>
        <legend>Cột xuất CSV</legend>
        {Object.entries(csvFields).map(([key, label]) =>
          <label key={key}><input type="checkbox" checked={fields.includes(key)}
            onChange={e => setFields(e.target.checked ? [...fields, key] : fields.filter(value => value !== key))} />{label}</label>)}
        {!fields.length && <span role="alert">Chọn ít nhất một cột.</span>}
      </fieldset>
      <select aria-label="Khoảng thời gian" value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="">Mọi thời điểm</option><option value="date">Theo ngày</option><option value="month">Theo tháng</option>
      </select>
      {period && <input key={period} type={period} name="period" aria-label="Thời gian nguồn" required placeholder="YYYY-MM" />}
      <button disabled={busy || !fields.length}>{busy ? 'Đang xuất…' : 'Tải CSV'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
  </section>
}

export default function Questions() {
  const [grid, setGrid] = useState(() => {
    try { return localStorage.getItem('kiku.questions.view') !== 'list' }
    catch { return true }
  })
  function layout(value: boolean) {
    setOpen('')
    setGrid(value)
    try { localStorage.setItem('kiku.questions.view', value ? 'grid' : 'list') }
    catch { /* Private browsing can disable storage. */ }
  }
  const [mode, setMode] = useState(new URLSearchParams(location.search).get('mode') === 'review' ? 'review' : 'newest')
  const [deck, setDeck] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [refresh, setRefresh] = useState(0)
  const [result, setResult] = useState<Result>()
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const trash = mode === 'trash'
  const params = new URLSearchParams({ mode, deck, q: query, page: String(page) }).toString()

  useEffect(() => {
    let active = true
    const timer = setTimeout(() => {
      api('/api/questions?' + params).then(data => {
        if (active) {
          setResult(data)
          setLoading(false)
          setError('')
        }
      }).catch(e => { if (active) setError(e.message) })
    }, 180)
    return () => { active = false; clearTimeout(timer) }
  }, [params, refresh])

  function reset(next = 1) {
    setOpen('')
    setPage(next)
    setLoading(true)
    setError('')
  }

  async function change(item: Item) {
    if (!trash && !confirm('Chuyển câu này vào thùng rác trên KikuTyping? Anki và lịch sử học vẫn được giữ.\n\n' + item.title)) return
    setBusy(true)
    try {
      await api('/api/questions/' + item.id + (trash ? '/restore' : '/delete'), true)
      reset(page)
      setRefresh(n => n + 1)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return <main className="catalog">
    <header className="topbar">
      <a href="/questions" className="brand"><span className="brand-mark">菊</span><span>kiku<span className="brand-light">typing</span></span></a>
      <nav>
        <a href="/listening">Nghe</a>
        {result?.admin && <><a href="/learning">Luyện tập</a><a href="/admin">Quản lý</a></>}
        <button aria-label="Đăng xuất" title="Đăng xuất" onClick={() => api('/logout', true).then(() => location.assign('/login')).catch(e => setError(e.message))}><LogOut size={17} /></button>
      </nav>
    </header>
    <section className="q-wrap">
      <div className="q-title"><h1>Kho câu hỏi</h1>{result && <span>{result.admin ? 'Quản trị viên' : 'Chỉ xem'}</span>}</div>
      <div className="q-tools">
        <label><Search size={17} /><input type="search" maxLength={150} placeholder="Tìm câu, từ vựng hoặc gợi ý" aria-label="Tìm câu" value={query} onChange={e => { setQuery(e.target.value); reset() }} /></label>
        <select aria-label="Bộ thẻ" value={deck} onChange={e => { setDeck(e.target.value); reset() }}>
          <option value="">Tất cả bộ thẻ</option>
          {Array.from(new Set([...(result?.decks ?? []), ...(deck ? [deck] : [])])).map(d => <option key={d}>{d}</option>)}
        </select>
      </div>
      {result?.admin && <VocabularyExport deck={deck} />}
      <div className="q-tabs">
        {filters.filter(([key]) => key !== 'trash' || result?.admin).map(([key, label]) =>
          <button key={key} aria-pressed={mode === key} onClick={() => {
            if (key === mode) return
            if ((key === 'trash') !== trash) setDeck('')
            setMode(key); reset()
          }}>{label}</button>)}
      </div>
      <div className="q-legend subtitle-key" aria-label="Trạng thái từ vựng">
        {Object.entries(labels).map(([status, label]) => <span key={status} data-status={status}>{label}</span>)}
      </div>
      <div className="q-layout">
        <p className="q-count">{!loading && result ? result.total + ' câu' : ''}</p>
        <div role="group" aria-label="Kiểu hiển thị">
          <button aria-pressed={grid} onClick={() => layout(true)}><LayoutGrid size={16} />Lưới</button>
          <button aria-pressed={!grid} onClick={() => layout(false)}><List size={17} />Danh sách</button>
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      {loading && !error && <p role="status">Đang tải…</p>}
      {!loading && result && <>
        {trash && <p className="q-count">Khôi phục để đưa câu trở lại bộ thẻ</p>}
        {!result.total && <p className="q-empty">Không có câu nào phù hợp.</p>}
        <div className={grid ? 'q-grid' : 'q-list'}>
          {result.items.map(item => <article key={item.id}>
            <div className="q-row">
              <button className="q-expand" aria-expanded={open === item.id} onClick={() => setOpen(open === item.id ? '' : item.id)}>
                {grid && <Thumbnail item={item} />}
                <span className="q-meta">
                  <span data-state={String(item.correct)}>{item.correct === null ? 'Chưa học' : item.correct ? 'Đúng' : 'Sai'}</span>
                  {item.last && <time>Lần cuối · {new Date(item.last + 'Z').toLocaleDateString('vi-VN')}</time>}
                  {item.audio.length > 0 && <span>{item.audio.length} audio</span>}
                </span>
                <span className="q-sentence" lang="ja"><Sentence item={item} /></span>
                {!grid && <ChevronDown size={17} />}
              </button>
              {result.admin && <button className="q-action" aria-label={trash ? 'Khôi phục' : 'Xóa'} title={trash ? 'Khôi phục' : 'Xóa'} disabled={busy} onClick={() => change(item)}>
                {trash ? <RotateCcw size={17} /> : <Trash2 size={17} />}
              </button>}
            </div>
            {open === item.id && (grid ? <Detail item={item} close={() => setOpen('')} /> : <Preview item={item} />)}
          </article>)}
        </div>
        {result.total > result.size && <nav className="q-pages">
          <button disabled={result.page <= 1} onClick={() => reset(result.page - 1)}>← Trước</button>
          {result.page} / {Math.ceil(result.total / result.size)}
          <button disabled={result.page * result.size >= result.total} onClick={() => reset(result.page + 1)}>Sau →</button>
        </nav>}
      </>}
    </section>
  </main>
}
