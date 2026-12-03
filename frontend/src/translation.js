// Strings go through __(). Messages come from the server boot data (the user's language).
function format(message, replace) {
  return message.replace(/{(\d+)}/g, (m, i) => (replace && replace[i] !== undefined ? replace[i] : m))
}

export function translate(message, replace) {
  const messages = (typeof window !== 'undefined' && window.translated_messages) || {}
  return format(messages[message] || message, replace)
}

export default function translationPlugin(app) {
  app.config.globalProperties.__ = translate
  window.__ = translate
}
