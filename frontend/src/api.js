import { call as rawCall } from 'frappe-ui'

// A vendor user has no company of their own and picks one; the server checks it against real tenants.
// A tenant user never sends it (the server ignores it for them).
const chosen = () => {
  const list = window.companies || []
  if (!list.length) return ''
  const saved = localStorage.getItem('rai_company')
  return list.some((c) => c.name === saved) ? saved : window.company || ''
}
const call = (method, params = {}) => {
  const company = chosen()
  return rawCall(method, company ? { ...params, company } : params)
}

const INBOX = 'rai_commerce_agent.platform_api.inbox.'
const APPROVALS = 'rai_commerce_agent.platform_api.approvals.'
const SETUP = 'rai_commerce_agent.platform_api.setup.'
const TEAM = 'rai_commerce_agent.platform_api.team.'
const PRODUCTS = 'rai_commerce_agent.platform_api.products.'
const SETTINGS = 'rai_commerce_agent.platform_api.settings.'
const APP = 'rai_commerce_agent.platform_api.app.'

// Thin wrappers over the 1.3a methods. The company is never sent: the server takes it from the session.
export const api = {
  listConversations: (params) => call(INBOX + 'list_conversations', params || {}),
  countConversations: (params) => call(INBOX + 'count_conversations', params || {}),
  assignConversation: (name, user) => call(INBOX + 'assign_conversation', { name, user }),
  getConversation: (name) => call(INBOX + 'get_conversation', { name }),
  takeOver: (name) => call(INBOX + 'take_over', { name }),
  returnToAi: (name) => call(INBOX + 'return_to_ai', { name }),
  sendReply: (name, text) => call(INBOX + 'send_reply', { name, text }),
  approveDraft: (message, text) => call(INBOX + 'approve_draft', { message, text }),
  rejectDraft: (message) => call(INBOX + 'reject_draft', { message }),
  commandCenter: () => call(APPROVALS + 'command_center'),
  listPendingActions: () => call(APPROVALS + 'list_pending_actions'),
  approveAction: (name) => call(APPROVALS + 'approve_action', { name }),
  rejectAction: (name) => call(APPROVALS + 'reject_action', { name }),
  editAction: (name, payload) => call(APPROVALS + 'edit_action', { name, payload }),
  bulkApproveLowRisk: () => call(APPROVALS + 'bulk_approve_low_risk'),
  setupStatus: () => call(SETUP + 'setup_status'),
  listTeam: () => call(TEAM + 'list_team'),
  listProducts: (params) => call(PRODUCTS + 'list_products', params || {}),
  countProducts: (q) => call(PRODUCTS + 'count_products', { q }),
  importProducts: (csv_text, dry_run) => call(APP + 'import_products_csv', { csv_text, dry_run: dry_run ? 1 : 0 }),
  getSettings: () => call(SETTINGS + 'get_settings'),
  saveSettings: (values) => call(SETTINGS + 'save_settings', { values: JSON.stringify(values) }),
}
