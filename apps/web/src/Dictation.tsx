import { useLayoutEffect, useRef, useState } from 'react'
import { Mic, Square, X } from 'lucide-react'

type Recognition = {
  lang: string
  interimResults: boolean
  onresult: (e: { results: ArrayLike<{ 0: { transcript: string }, isFinal: boolean }> }) => void
  onerror: (e: { error: string }) => void
  onend: () => void
  start(): void
  stop(): void
  abort(): void
}
type Engine = new () => Recognition
const browser = window as Window & { SpeechRecognition?: Engine; webkitSpeechRecognition?: Engine }
const errors: Record<string, string> = {
  'not-allowed': 'Hãy cho phép trang này sử dụng micro rồi thử lại.',
  'service-not-allowed': 'Trình duyệt đã chặn nhận dạng giọng nói.',
  'audio-capture': 'Không mở được micro. Hãy kiểm tra thiết bị và quyền truy cập.',
  'no-speech': 'Chưa nghe rõ. Bạn thử nói lại nhé.',
  network: 'Không kết nối được dịch vụ nhận dạng. Hãy kiểm tra mạng.',
  'language-not-supported': 'Trình duyệt này chưa hỗ trợ nhận dạng tiếng Nhật.',
}

export function Dictation({ disabled, onBusy, onText }: {
  disabled: boolean
  onBusy: (busy: boolean) => void
  onText: (text: string) => void
}) {
  const current = useRef<Pick<Recognition, 'abort' | 'stop'> | null>(null)
  const [phase, setPhase] = useState<'idle' | 'opening' | 'listening' | 'stopping'>('idle')
  const [message, setMessage] = useState('')
  const [preview, setPreview] = useState('')
  const Engine = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  const canRecord = !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined'
  const [local, setLocal] = useState(canRecord)
  const unavailable = !window.isSecureContext ? 'Mở bằng HTTPS hoặc localhost để dùng micro.'
    : !Engine && !canRecord ? 'Trình duyệt chưa hỗ trợ nhập giọng nói. Hãy thử Chrome hoặc gõ tay.' : ''

  useLayoutEffect(() => {
    function cancel() {
      const mic = current.current
      current.current = null
      if (mic) {
        mic.abort()
        onBusy(false)
        setPhase('idle')
        setPreview('')
      }
    }
    function hide() { if (document.hidden) cancel() }
    document.addEventListener('visibilitychange', hide)
    return () => {
      document.removeEventListener('visibilitychange', hide)
      cancel()
    }
  }, [onBusy])

  function finish(error = '') {
    current.current = null
    setPhase('idle')
    setPreview('')
    setMessage(error)
    onBusy(false)
  }

  async function record() {
    const controller = new AbortController()
    const signal = controller.signal
    let recorder: MediaRecorder | undefined
    let timer: number | undefined
    const session = {
      abort: () => controller.abort(),
      stop: () => recorder?.stop(),
    }
    current.current = session
    setPhase('opening')
    setMessage('')
    onBusy(true)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const release = () => {
        window.clearTimeout(timer)
        stream.getTracks().forEach(track => track.stop())
      }
      if (signal.aborted) return release()
      signal.addEventListener('abort', release, { once: true })
      recorder = new MediaRecorder(stream, { audioBitsPerSecond: 48000 })
      const chunks: Blob[] = []
      recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
      recorder.onerror = () => {
        if (!signal.aborted) {
          controller.abort()
          finish('Không ghi được âm thanh. Hãy kiểm tra micro.')
        }
      }
      recorder.onstop = async () => {
        release()
        if (signal.aborted) return
        setPhase('stopping')
        try {
          const response = await fetch('/api/dictation', {
            method: 'POST', headers: { 'X-Kiku': '1' },
            body: new Blob(chunks, { type: recorder?.mimeType }), signal,
          })
          if (response.status === 401) location.assign('/login')
          const data = await response.json().catch(() => null)
          if (signal.aborted) return
          if (!response.ok) return finish(data?.detail || 'Không xử lý được bản ghi. Kiểm tra máy chủ KikuTyping.')
          finish(data.text ? '' : errors['no-speech'])
          if (data.text) onText(data.text)
        } catch {
          if (!signal.aborted) finish('Không kết nối được máy chủ KikuTyping.')
        }
      }
      recorder.start()
      setPhase('listening')
      timer = window.setTimeout(() => session.stop(), 30000)
    } catch (error) {
      if (signal.aborted) return
      controller.abort()
      finish(error instanceof DOMException && error.name === 'NotAllowedError'
        ? errors['not-allowed'] : errors['audio-capture'])
    }
  }

  function start() {
    if (local) return void record()
    if (!Engine || current.current) return
    try {
      const mic = new Engine()
      current.current = mic
      mic.lang = 'ja-JP'
      mic.interimResults = true
      let final = ''
      mic.onresult = ({ results }) => {
        if (current.current !== mic) return
        const parts = Array.from(results)
        final = parts.filter(p => p.isFinal).map(p => p[0].transcript).join('').trim()
        setPreview(parts.map(p => p[0].transcript).join(''))
      }
      mic.onerror = ({ error }) => {
        if (current.current !== mic) return
        if (error === 'network' && canRecord) {
          setLocal(true)
          finish('Đã chuyển sang KikuTyping. Nhấn Nói để ghi lại.')
          return
        }
        finish(errors[error] ?? 'Không nhận dạng được. Hãy thử lại hoặc gõ tay.')
      }
      mic.onend = () => {
        if (current.current !== mic) return
        finish(final ? '' : errors['no-speech'])
        if (final) onText(final)
      }
      setMessage('')
      setPhase('listening')
      onBusy(true)
      mic.start()
    } catch {
      finish('Không bật được micro. Hãy kiểm tra quyền truy cập rồi thử lại.')
    }
  }

  return <div className="dictation">
    {phase === 'idle' ? <>
      {Engine && canRecord && <select aria-label="Nhận dạng giọng nói" value={local ? 'local' : 'browser'}
        onChange={e => { setLocal(e.target.value === 'local'); setMessage('') }}>
        <option value="local">KikuTyping</option>
        <option value="browser">Trình duyệt</option>
      </select>}
      <button type="button" disabled={disabled || !!unavailable} onClick={start}>
      <Mic size={17}/> Nói
    </button></> : <>
      <button type="button" className="mic-stop" disabled={phase !== 'listening'} onClick={() => {
        setPhase('stopping')
        current.current?.stop()
      }}><Square size={14} fill="currentColor"/> Dừng</button>
      <button type="button" onClick={() => {
        const mic = current.current
        finish()
        mic?.abort()
      }}><X size={16}/> Hủy</button>
    </>}
    <span role="status">{phase === 'idle' ? unavailable || message || (local ? 'Ghi tối đa 30 giây · Nhấn Dừng để chuyển thành chữ' : 'Nhận dạng trực tiếp · Tiếng Nhật')
      : phase === 'opening' ? 'Đang mở micro…' : phase === 'stopping' ? 'Đang chuyển thành chữ…' : 'Đang nghe…'}</span>
    {preview && <div lang="ja">{preview}</div>}
  </div>
}
