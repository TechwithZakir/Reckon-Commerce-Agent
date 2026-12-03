import { io } from 'socket.io-client'

export const EVENTS = ['message', 'conversation_state', 'draft_ready', 'action_pending']

export function initSocket() {
  const port = window.location.port ? `:${window.socketio_port || 9000}` : ''
  const protocol = port ? 'http' : 'https'
  const url = `${protocol}://${window.location.hostname}${port}/${window.site_name}`
  return io(url, { withCredentials: true, reconnectionAttempts: 5 })
}

// Events carry ids only. Each one just makes the screen fetch fresh data through the permission-checked methods.
export function bindRealtime(socket, { inbox, approvals }) {
  const onConversation = (payload) => {
    inbox.loadList()
    if (inbox.currentName && (!payload || payload.conversation === inbox.currentName)) {
      inbox.open(inbox.currentName)
    }
    approvals.loadCenter()
  }
  const handlers = {
    message: onConversation,
    conversation_state: onConversation,
    draft_ready: onConversation,
    action_pending: () => approvals.load(),
  }
  for (const [event, fn] of Object.entries(handlers)) socket.on(event, fn)
  return () => {
    for (const [event, fn] of Object.entries(handlers)) socket.off(event, fn)
  }
}
