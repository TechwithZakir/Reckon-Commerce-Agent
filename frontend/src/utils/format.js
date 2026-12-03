// Display helpers. Cost arrives in micro units; the screen formats it.
export function formatCost(micro) {
  return (Number(micro || 0) / 1_000_000).toFixed(2)
}

export function formatPercent(rate) {
  return rate === null || rate === undefined ? '-' : `${Math.round(rate * 100)}%`
}

const REFUSED = {
  kill_switch: 'Sending is paused for this shop (kill switch is on).',
  opted_out: 'This customer opted out of messages.',
  outside_window: 'The 24-hour reply window has closed. Only an approved template can be sent.',
  empty_content: 'The message is empty.',
  content_too_long: 'The message is too long.',
  rate_limited: 'Too many messages were sent in the last minute. Try again shortly.',
  not_configured: 'The channel is not connected yet.',
}

// A readable reason for a send that did not go out.
export function sendProblem(result) {
  if (!result || result.sent) return null
  if (result.refused) return __(REFUSED[result.refused] || 'The message was not sent.')
  return __('The message could not be delivered: {0}', [result.error || __('unknown error')])
}

// Whole hours and minutes left until an expiry time (a "YYYY-MM-DD HH:MM:SS" string), or null when expired.
export function timeLeft(expiresAt, now = new Date()) {
  if (!expiresAt) return null
  const ms = new Date(String(expiresAt).replace(' ', 'T')) - now
  if (Number.isNaN(ms) || ms <= 0) return null
  const minutes = Math.floor(ms / 60000)
  return { hours: Math.floor(minutes / 60), minutes: minutes % 60 }
}

export function windowOpen(windowExpiresAt, now = new Date()) {
  if (!windowExpiresAt) return false
  return new Date(String(windowExpiresAt).replace(' ', 'T')) > now
}

export function shortTime(value) {
  if (!value) return ''
  const d = new Date(String(value).replace(' ', 'T'))
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
