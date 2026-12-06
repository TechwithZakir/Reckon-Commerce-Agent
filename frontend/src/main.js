import './index.css'
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { FrappeUI, setConfig, frappeRequest } from 'frappe-ui'
import App from './App.vue'
import router from './router'
import translationPlugin from './translation'
import { initSocket, bindRealtime } from './socket'
import { useInbox } from './stores/inbox'
import { useApprovals } from './stores/approvals'

setConfig('resourceFetcher', frappeRequest)
const pinia = createPinia()
const app = createApp(App)
app.use(FrappeUI).use(pinia).use(router).use(translationPlugin)
app.mount('#app')

// Inside the desk: follow its theme (light or dark) and let the desk background show through.
if (window.self !== window.top) {
  try {
    const desk = window.parent.document.documentElement
    const sync = () => { document.documentElement.dataset.theme = desk.dataset.theme || 'light' }
    sync()
    new MutationObserver(sync).observe(desk, { attributes: true, attributeFilter: ['data-theme'] })
    // Same typeface as the desk's Reckon Aura theme (it loads Geist and Sora from Google Fonts).
    const deskStyle = window.parent.getComputedStyle(desk)
    ;['--aura-font', '--aura-font-head', '--aura-font-mono'].forEach((v) => {
      const value = deskStyle.getPropertyValue(v).trim()
      if (value) document.documentElement.style.setProperty(v, value)
    })
    const fonts = document.createElement('link')
    fonts.rel = 'stylesheet'
    fonts.href = 'https://fonts.googleapis.com/css2?family=Sora:wght@400;500;600;700&family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@400;500&display=swap'
    document.head.appendChild(fonts)
    document.documentElement.style.background = 'transparent'
    document.body.style.background = 'transparent'
  } catch (e) { /* different origin: keep the default theme */ }
}

// Realtime: refetch on events, on the user's own socket room.
bindRealtime(initSocket(), { inbox: useInbox(), approvals: useApprovals() })
