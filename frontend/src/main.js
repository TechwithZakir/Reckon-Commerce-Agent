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

// Realtime: refetch on events, on the user's own socket room.
bindRealtime(initSocket(), { inbox: useInbox(), approvals: useApprovals() })
