import { call } from 'frappe-ui'

const INBOX = 'rai_commerce_agent.platform_api.inbox.'
const APPROVALS = 'rai_commerce_agent.platform_api.approvals.'
const SETUP = 'rai_commerce_agent.platform_api.setup.'

// Thin wrappers over the 1.3a methods. The company is never sent: the server takes it from the session.
export const api = {
  listConversations: (state) => call(INBOX + 'list_conversations', { state }),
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
}
