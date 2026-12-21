import { useEffect, useState } from 'react'
import { ArrowUpRight, AudioLines, BookOpenCheck, Download, FileArchive, History, Layers, LogOut, ShieldCheck } from 'lucide-react'
import './Admin.css'

const shortcuts = [
  { href: '/learning', label: 'Luyện tập', icon: AudioLines },
  { href: '/questions', label: 'Kho câu hỏi', icon: Layers },
  { href: '/history', label: 'Lịch sử', icon: History },
  { href: '/questions?mode=review', label: 'Câu đã học', icon: BookOpenCheck },
]

async function send(url: string, body = {}) {
  const response = await fetch(url, {
    method: 'POST', headers: {'Content-Type':'application/json', 'X-Kiku':'1'},
    body: JSON.stringify(body),
  })
  if (response.status === 401) location.assign('/login')
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw Error(error.detail || 'Không thể thực hiện. Vui lòng thử lại.')
  }
  return response
}

export default function Admin() {
  const [decks, setDecks] = useState<string[]>([])
  const [deck, setDeck] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('Đang đọc bộ thẻ…')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    fetch('/api/decks').then(r => r.json()).then(data => {
      setDecks(data.decks)
      setNotice(data.decks.length ? '' : 'Chưa có thẻ. Hãy đồng bộ bằng KikuSync.')
    }).catch(() => setNotice('Không tải được danh sách bộ thẻ.'))
  }, [])

  async function download() {
    setBusy(true)
    setNotice('Đang đóng gói thẻ và media…')
    try {
      const response = await send('/api/admin/export?' + new URLSearchParams({deck}))
      const link = document.createElement('a')
      link.href = URL.createObjectURL(await response.blob())
      link.download = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'KikuTyping.apkg'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 60000)
      setNotice('Đã tạo ' + link.download)
    } catch (error) {
      setNotice((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function viewer(disable: boolean) {
    if (disable && !confirm('Đăng xuất tất cả người chỉ xem và tắt quyền truy cập?')) return
    try {
      const response = await send('/api/admin/viewer', disable ? {disable} : {password})
      setMessage((await response.json()).message)
      setPassword('')
    } catch (error) { setMessage((error as Error).message) }
  }

  return <main className="catalog admin">
    <header className="topbar">
      <a href="/learning" className="brand"><span className="brand-mark">菊</span><span>kiku<span className="brand-light">typing</span></span></a>
      <button onClick={() => send('/logout').then(()=>location.assign('/login')).catch(e=>setMessage(e.message))}><LogOut size={16}/>Đăng xuất</button>
    </header>
    <div className="q-wrap">
      <div className="q-title"><h1>Quản lý</h1><span>Quản trị viên</span></div>
      <nav aria-label="Điều hướng">
        {shortcuts.map(({href,label,icon:Icon}) => <a key={href} href={href}>
          <Icon size={21}/><ArrowUpRight size={16}/><span>{label}</span>
        </a>)}
      </nav>
      <section>
        <h2><FileArchive size={21}/>Xuất bộ thẻ Anki</h2>
        <p>Tải các câu đang dùng cùng hình ảnh và âm thanh đã đồng bộ từ KikuSync.</p>
        <div className="admin-controls">
          <select aria-label="Bộ thẻ xuất" value={deck} disabled={busy} onChange={e=>{setDeck(e.target.value);setNotice('')}}>
            <option value="">Tất cả bộ thẻ</option>
            {decks.map(name=><option key={name}>{name}</option>)}
          </select>
          <button className="admin-primary" disabled={busy || !decks.length} onClick={download}>
            <Download size={17}/>{busy?'Đang xuất…':'Xuất APKG'}
          </button>
        </div>
        <small>Gói dùng mẫu thẻ cơ bản, không kèm lịch ôn Anki, tiến độ luyện tập hay thẻ trong thùng rác.</small>
        {notice && <div role="status">{notice}</div>}
      </section>
      <section>
        <h2><ShieldCheck size={21}/>Quyền chỉ xem</h2>
        <p>Chia sẻ kho câu hỏi bằng mật khẩu riêng. Đổi hoặc tắt mật khẩu sẽ đăng xuất tất cả người chỉ xem.</p>
        <form className="admin-controls" onSubmit={e=>{e.preventDefault();void viewer(false)}}>
          <input type="password" id="viewer" aria-label="Mật khẩu chỉ xem" placeholder="Tối thiểu 14 ký tự" minLength={14} maxLength={256} required autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)}/>
          <button id="save-viewer">Đặt mật khẩu</button>
          <button type="button" className="admin-disable" onClick={()=>viewer(true)}>Tắt quyền xem</button>
        </form>
        <div role="status">{message}</div>
      </section>
    </div>
  </main>
}
