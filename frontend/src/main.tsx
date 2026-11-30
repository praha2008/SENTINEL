import { MotionConfig } from 'framer-motion'
import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthProvider } from './lib/auth'
import { DataProvider } from './lib/data'
import { ToastProvider } from './lib/toast'
import './index.css'

// Apply the last-used theme before first paint to avoid a flash.
try {
  const t = localStorage.getItem('sentinel-theme')
  if (t === 'jarvis' || t === 'spider') document.documentElement.dataset.theme = t
} catch {
  /* storage unavailable */
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    {/* Honour the OS "reduce motion" setting for every Framer Motion animation. */}
    <MotionConfig reducedMotion="user">
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <DataProvider>
            <App />
          </DataProvider>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
    </MotionConfig>
  </React.StrictMode>,
)

// Installable app + instant startup. Only in production builds: a service worker in
// dev would serve stale files while you edit.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => undefined)
  })
}
