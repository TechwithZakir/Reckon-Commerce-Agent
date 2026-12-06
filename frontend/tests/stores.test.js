import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/api', () => ({
  api: {
    listConversations: vi.fn(),
    countConversations: vi.fn(),
    getConversation: vi.fn(),
    takeOver: vi.fn(),
    returnToAi: vi.fn(),
    sendReply: vi.fn(),
    approveDraft: vi.fn(),
    rejectDraft: vi.fn(),
    commandCenter: vi.fn(),
    setupStatus: vi.fn(),
    listPendingActions: vi.fn(),
    approveAction: vi.fn(),
    rejectAction: vi.fn(),
    editAction: vi.fn(),
    bulkApproveLowRisk: vi.fn(),
  },
}))
import { api } from '@/api'
import { useInbox } from '@/stores/inbox'
import { useApprovals } from '@/stores/approvals'

beforeEach(() => {
  setActivePinia(createPinia())
  Object.values(api).forEach((fn) => fn.mockReset())
})

describe('inbox store', () => {
  it('loads the list with the filter and counts drafts', async () => {
    api.listConversations.mockResolvedValue([{ name: 'C1', has_draft: true }, { name: 'C2', has_draft: false }])
    api.countConversations.mockResolvedValue(1)
    const s = useInbox()
    await s.setFilter('human')
    expect(api.listConversations).toHaveBeenCalledWith({ state: 'human', start: 0, limit: 20 })
    expect(s.draftCount).toBe(1)
  })

  it('approving sends the edited text, keeps the result and reloads', async () => {
    api.approveDraft.mockResolvedValue({ sent: false, refused: 'kill_switch' })
    api.getConversation.mockResolvedValue({ conversation: {}, messages: [] })
    api.listConversations.mockResolvedValue([])
    const s = useInbox()
    s.currentName = 'C1'
    await s.approve('M1', 'edited')
    expect(api.approveDraft).toHaveBeenCalledWith('M1', 'edited')
    expect(s.lastSend.refused).toBe('kill_switch')
    expect(api.getConversation).toHaveBeenCalledWith('C1')
  })

  it('keeps the server message when a call fails', async () => {
    api.rejectDraft.mockRejectedValue({ messages: ['This draft was already reviewed.'] })
    api.getConversation.mockResolvedValue(null)
    api.listConversations.mockResolvedValue([])
    const s = useInbox()
    s.currentName = 'C1'
    await s.reject('M1')
    expect(s.error).toBe('This draft was already reviewed.')
  })

  it('does not let an old response replace the open conversation', async () => {
    let resolveOld
    api.getConversation.mockImplementationOnce(() => new Promise((r) => (resolveOld = r)))
    api.getConversation.mockResolvedValueOnce({ conversation: { name: 'NEW' }, messages: [] })
    const s = useInbox()
    const old = s.open('OLD')
    await s.open('NEW')
    resolveOld({ conversation: { name: 'OLD' }, messages: [] })
    await old
    expect(s.current.conversation.name).toBe('NEW')
  })
})

describe('approvals store', () => {
  it('refetches after a decision so an expired action disappears', async () => {
    api.approveAction.mockRejectedValue({ messages: ['expired'] })
    api.commandCenter.mockResolvedValue({ pending_actions: 0 })
    api.listPendingActions.mockResolvedValue([])
    const s = useApprovals()
    s.actions = [{ name: 'A1', risk: 'low' }]
    await s.approve('A1')
    expect(s.error).toBe('expired')
    expect(s.actions).toEqual([])
  })

  it('counts low-risk actions for the bulk button', () => {
    const s = useApprovals()
    s.actions = [{ risk: 'low' }, { risk: 'high' }, { risk: 'low' }]
    expect(s.lowRiskCount).toBe(2)
  })
})

describe('approvals store: setup checklist', () => {
  it('keeps the checklist for an admin and hides it when the call is refused', async () => {
    api.setupStatus.mockResolvedValueOnce({ items: [], done: 0, total: 0 })
    const s = useApprovals()
    await s.loadSetup()
    expect(s.setup).toEqual({ items: [], done: 0, total: 0 })
    api.setupStatus.mockRejectedValueOnce({ messages: ['Only a Commerce Agent admin can do this.'] })
    await s.loadSetup()
    expect(s.setup).toBeNull()
    expect(s.error).toBeNull()
  })
})

describe('inbox store: send result', () => {
  it('forgets the last send result when another conversation is opened', async () => {
    api.getConversation.mockResolvedValue({ conversation: {}, messages: [] })
    const s = useInbox()
    await s.open('C1')
    s.lastSend = { sent: false, refused: 'kill_switch' }
    await s.open('C2')
    expect(s.lastSend).toBeNull()
  })
})
