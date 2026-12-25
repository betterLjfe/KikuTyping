import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import Listening from './Listening'
import Admin from './Admin'
import History from './History'
import Questions from './Questions.tsx'

const path = location.pathname.replace(/\/$/, '')
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {path === '/listening' ? <Listening /> : path === '/admin' ? <Admin /> : path === '/history' ? <History /> : path === '/questions' ? <Questions /> : <App />}
  </StrictMode>,
)
