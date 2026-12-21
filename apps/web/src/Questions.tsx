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
  const res = await fetch(path, post ? {method:'POST', headers:{'X-Kiku':'1'}, body:'{}'} : {})
  if (res.status === 401) location.assign('/login')
  if (!res.ok) throw Error(res.status === 403 ? 'Bạn không có quyền thực hiện thao tác này.' : 'Không thể tải dữ liệu. Hãy thử lại.')
  return res.json()
}

function Sentence({item}: {item: Item}) {
  if (!item.lines?.length) return item.title
  return item.lines.map((line, i) => <span key={i}>
    {i > 0 && <br/>}
    {line.map(({text, status, reading}, j) =>
      <span key={j} data-status={status} title={labels[status]}>
        {reading ? <ruby>{text}<rt>{reading}</rt></ruby> : text}
      </span>)}
  </span>)
}

function Word({item, index, word}: {item: Item; index: number; word: string}) {
  const status = item.word_status?.[index] ?? ''
  return <span data-status={status} title={labels[status]}>{word}</span>
}

function Preview({ item }: {item: Item}) {
  const [track, setTrack] = useState(0)
  const url = item.audio[track]
  return <div className="q-preview">
    {item.image && <img src={item.image} alt="Hình minh họa câu" loading="lazy" />}
    {url && <div className="q-player">
      {item.audio.length > 1 && <select aria-label="Đoạn âm thanh" value={track}
        onChange={e => setTrack(Number(e.target.value))}>
        {item.audio.map((_, i) => <option key={i} value={i}>Đoạn {i+1}/{item.audio.length}</option>)}
      </select>}
      <audio controls preload="none" src={url} onEnded={e => {
        if (track + 1 < item.audio.length) {
          setTrack(track+1)
          e.currentTarget.src = item.audio[track+1]
          void e.currentTarget.play().catch(()=>{})
        }
      }} onError={e => {
        if (/\.webm$/i.test(e.currentTarget.src)) e.currentTarget.src += '?mp3=true'
      }} />
    </div>}
    {item.words?.length ? <div className="q-words" lang="ja">{item.words.map((word,i)=><Word key={i} item={item} index={i} word={word}/>)}</div> : item.word && <p lang="ja">{item.word}</p>}
    {item.hint.length ? <Hint blocks={item.hint} text={item.meaning} /> : <p>{item.meaning}</p>}
  </div>
}

function Thumbnail({item}: {item: Item}) {
  const [failed, setFailed] = useState(false)
  const words = item.words?.length ? item.words : item.word ? [item.word] : []
  return <>
    <span className="q-thumb">
      {item.image && !failed
        ? <img src={item.image} loading="lazy" alt="" onError={()=>setFailed(true)} />
        : <ImageOff size={26} aria-label="Không có ảnh" />}
    </span>
    {words.length > 0 && <span className="q-words" lang="ja">
      {words.slice(0,4).map((word,i)=><Word key={i} item={item} index={i} word={word}/>)}
      {words.length > 4 && <small>+{words.length - 4}</small>}
    </span>}
  </>
}

function Detail({item, close}: {item: Item; close: ()=>void}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = dialog.current!
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog className="q-dialog" ref={dialog} onCancel={close} aria-label="Chi tiết câu hỏi"
    onClick={e=>{if (e.target === e.currentTarget) close()}}>
    <div>
      <header><strong>Chi tiết câu hỏi</strong><button aria-label="Đóng" onClick={close}><X size={19}/></button></header>
      <h2 lang="ja"><Sentence item={item}/></h2>
      <Preview item={item}/>
    </div>
  </dialog>
}

export default function Questions() {
  const [grid,setGrid] = useState(()=>{
    try { return localStorage.getItem('kiku.questions.view') !== 'list' }
    catch { return true }
  })
  function layout(value: boolean) {
    setOpen('')
    setGrid(value)
    try { localStorage.setItem('kiku.questions.view',value ? 'grid' : 'list') }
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
  const params = new URLSearchParams({mode,deck,q:query,page:String(page)}).toString()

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
    return () => {active = false; clearTimeout(timer)}
  }, [params,refresh])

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
        {result?.admin && <><a href="/learning">Luyện tập</a><a href="/admin">Quản lý</a></>}
        <button aria-label="Đăng xuất" title="Đăng xuất" onClick={()=>api('/logout',true).then(()=>location.assign('/login')).catch(e=>setError(e.message))}><LogOut size={17}/></button>
      </nav>
    </header>
    <section className="q-wrap">
      <div className="q-title"><h1>Kho câu hỏi</h1>{result && <span>{result.admin ? 'Quản trị viên' : 'Chỉ xem'}</span>}</div>
      <div className="q-tools">
        <label><Search size={17}/><input type="search" maxLength={150} placeholder="Tìm câu, từ vựng hoặc gợi ý" aria-label="Tìm câu" value={query} onChange={e=>{setQuery(e.target.value);reset()}} /></label>
        <select aria-label="Bộ thẻ" value={deck} onChange={e=>{setDeck(e.target.value);reset()}}>
          <option value="">Tất cả bộ thẻ</option>
          {Array.from(new Set([...(result?.decks ?? []), ...(deck ? [deck] : [])])).map(d=><option key={d}>{d}</option>)}
        </select>
      </div>
      <div className="q-tabs">
        {filters.filter(([key])=>key!=='trash' || result?.admin).map(([key,label])=>
          <button key={key} aria-pressed={mode===key} onClick={()=>{
            if (key === mode) return
            if ((key==='trash') !== trash) setDeck('')
            setMode(key);reset()
          }}>{label}</button>)}
      </div>
      <div className="q-legend subtitle-key" aria-label="Trạng thái từ vựng">
        {Object.entries(labels).map(([status,label])=><span key={status} data-status={status}>{label}</span>)}
      </div>
      <div className="q-layout">
        <p className="q-count">{!loading && result ? result.total + ' câu' : ''}</p>
        <div role="group" aria-label="Kiểu hiển thị">
          <button aria-pressed={grid} onClick={()=>layout(true)}><LayoutGrid size={16}/>Lưới</button>
          <button aria-pressed={!grid} onClick={()=>layout(false)}><List size={17}/>Danh sách</button>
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
            <button className="q-expand" aria-expanded={open===item.id} onClick={()=>setOpen(open===item.id?'':item.id)}>
              {grid && <Thumbnail item={item}/>}
              <span className="q-meta">
                <span data-state={String(item.correct)}>{item.correct===null?'Chưa học':item.correct?'Đúng':'Sai'}</span>
                {item.last && <time>Lần cuối · {new Date(item.last+'Z').toLocaleDateString('vi-VN')}</time>}
                {item.audio.length>0 && <span>{item.audio.length} audio</span>}
              </span>
              <span className="q-sentence" lang="ja"><Sentence item={item}/></span>
              {!grid && <ChevronDown size={17}/>}
            </button>
            {result.admin && <button className="q-action" aria-label={trash?'Khôi phục':'Xóa'} title={trash?'Khôi phục':'Xóa'} disabled={busy} onClick={()=>change(item)}>
              {trash?<RotateCcw size={17}/>:<Trash2 size={17}/>}
            </button>}
          </div>
          {open===item.id && (grid ? <Detail item={item} close={()=>setOpen('')}/> : <Preview item={item}/>)}
        </article>)}
        </div>
        {result.total>result.size && <nav className="q-pages">
          <button disabled={result.page<=1} onClick={()=>reset(result.page-1)}>← Trước</button>
          {result.page} / {Math.ceil(result.total/result.size)}
          <button disabled={result.page*result.size>=result.total} onClick={()=>reset(result.page+1)}>Sau →</button>
        </nav>}
      </>}
    </section>
  </main>
}
