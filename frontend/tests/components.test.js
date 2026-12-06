import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ConversationList from '@/components/ConversationList.vue'
import ConversationThread from '@/components/ConversationThread.vue'
import ApprovalCard from '@/components/ApprovalCard.vue'
import KpiTile from '@/components/KpiTile.vue'
import SetupChecklist from '@/components/SetupChecklist.vue'

const conv = (extra = {}) => ({ name: 'C1', customer_name: 'Rahim', phone: '1', state: 'ai', last_message: 'hello', has_draft: false, ...extra })
const thread = (state = 'ai', messages = []) => ({
  conversation: { name: 'C1', state, window_expires_at: null },
  profile: { customer_name: 'Rahim' },
  messages,
})
const draft = { name: 'M2', direction: 'outbound', status: 'draft', text: 'We have it.' }
const inbound = { name: 'M1', direction: 'inbound', status: 'received', text: 'Do you have blue?' }

describe('ConversationList', () => {
  it('shows rows, a draft badge and the empty state', () => {
    const w = mount(ConversationList, { props: { conversations: [conv({ has_draft: true }), conv({ name: 'C2' })] } })
    expect(w.findAll('[data-test=conversation]')).toHaveLength(2)
    expect(w.findAll('[data-test=draft-badge]')).toHaveLength(1)
    const empty = mount(ConversationList, { props: { conversations: [] } })
    expect(empty.find('[data-test=empty]').exists()).toBe(true)
  })
  it('emits select and filter', async () => {
    const w = mount(ConversationList, { props: { conversations: [conv()] } })
    await w.find('[data-test=conversation]').trigger('click')
    await w.find('[data-test=filter-human]').trigger('click')
    expect(w.emitted('select')[0]).toEqual(['C1'])
    expect(w.emitted('filter')[0]).toEqual(['human'])
  })
})

describe('ConversationThread', () => {
  const mountThread = (props) => mount(ConversationThread, { props: { isAdmin: true, ...props } })

  it('shows the draft as a suggested reply, not a bubble, and lets an admin approve', async () => {
    const w = mountThread({ data: thread('ai', [inbound, draft]) })
    expect(w.findAll('[data-test=bubble]')).toHaveLength(1)
    expect(w.find('[data-test=draft-body]').text()).toBe('We have it.')
    await w.find('[data-test=approve]').trigger('click')
    expect(w.findComponent({ name: 'DraftCard' }).emitted('approve')[0]).toEqual([undefined])
    expect(w.emitted('approve')[0]).toEqual(['M2', undefined])
  })

  it('sends edited text when the draft was edited', async () => {
    const w = mountThread({ data: thread('ai', [draft]) })
    await w.find('[data-test=edit]').trigger('click')
    await w.find('[data-test=draft-text]').setValue('Edited.')
    await w.find('[data-test=approve]').trigger('click')
    expect(w.emitted('approve')[0]).toEqual(['M2', 'Edited.'])
  })

  it('hides approve and return-to-AI from a staff user', () => {
    const w = mountThread({ isAdmin: false, data: thread('human', [draft]) })
    expect(w.find('[data-test=approve]').exists()).toBe(false)
    expect(w.find('[data-test=admin-only]').exists()).toBe(true)
    expect(w.find('[data-test=return-to-ai]').exists()).toBe(false)
  })

  it('offers take over while the AI handles it, and a reply box only when with staff', async () => {
    const ai = mountThread({ data: thread('ai', [inbound]) })
    expect(ai.find('[data-test=take-over]').exists()).toBe(true)
    expect(ai.find('[data-test=reply-text]').exists()).toBe(false)
    const human = mountThread({ data: thread('human', [inbound]) })
    await human.find('[data-test=reply-text]').setValue('Hi')
    await human.find('[data-test=send]').trigger('click')
    expect(human.emitted('reply')[0]).toEqual(['Hi'])
    expect(human.find('[data-test=return-to-ai]').exists()).toBe(true)
  })

  it('explains a refused or failed send', () => {
    const refused = mountThread({ data: thread('ai', [inbound]), lastSend: { sent: false, refused: 'kill_switch' } })
    expect(refused.find('[data-test=problem]').text()).toContain('paused')
    const failed = mountThread({ data: thread('ai', [inbound]), lastSend: { sent: false, refused: null, error: 'no graph version' } })
    expect(failed.find('[data-test=problem]').text()).toContain('no graph version')
    const ok = mountThread({ data: thread('ai', [inbound]), lastSend: { sent: true } })
    expect(ok.find('[data-test=problem]').exists()).toBe(false)
  })
})

describe('ApprovalCard', () => {
  const soon = new Date(Date.now() + 5 * 3600 * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  const stamp = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:00`
  const action = (extra = {}) => ({ name: 'A1', kind: 'request_handover', summary: 'Hand over', risk: 'low', payload: '{"reason":"complaint"}', expires_at: stamp(soon), ...extra })

  it('shows buttons and time left for an admin', async () => {
    const w = mount(ApprovalCard, { props: { action: action(), isAdmin: true } })
    expect(w.find('[data-test=expiry]').text()).toContain('Expires in 4h')
    await w.find('[data-test=approve]').trigger('click')
    await w.find('[data-test=reject]').trigger('click')
    expect(w.emitted('approve')).toHaveLength(1)
    expect(w.emitted('reject')).toHaveLength(1)
  })

  it('shows no buttons once expired, and none for a staff user', () => {
    const old = stamp(new Date(Date.now() - 3600 * 1000))
    const expired = mount(ApprovalCard, { props: { action: action({ expires_at: old }), isAdmin: true } })
    expect(expired.find('[data-test=approve]').exists()).toBe(false)
    expect(expired.find('[data-test=expiry]').text()).toContain('Expired')
    const staff = mount(ApprovalCard, { props: { action: action(), isAdmin: false } })
    expect(staff.find('[data-test=approve]').exists()).toBe(false)
  })

  it('emits parsed edited details and ignores invalid JSON', async () => {
    const w = mount(ApprovalCard, { props: { action: action(), isAdmin: true } })
    await w.find('[data-test=edit]').trigger('click')
    await w.find('[data-test=payload]').setValue('{"reason":"customer_request"}')
    await w.find('[data-test=save]').trigger('click')
    expect(w.emitted('edit')[0]).toEqual([{ reason: 'customer_request' }])
    await w.find('[data-test=edit]').trigger('click')
    await w.find('[data-test=payload]').setValue('not json')
    await w.find('[data-test=save]').trigger('click')
    expect(w.emitted('edit')).toHaveLength(1)
  })
})

describe('KpiTile', () => {
  it('renders label, value and hint', () => {
    const w = mount(KpiTile, { props: { label: 'Drafts', value: 3, hint: 'x' } })
    expect(w.text()).toContain('Drafts')
    expect(w.text()).toContain('3')
  })
})

describe('SetupChecklist', () => {
  const item = (key, done, detail = null) => ({ key, done, detail })
  const status = (items) => ({ items, done: items.filter((i) => i.done).length, total: items.length })

  it('lists the steps, marks done ones, and names missing policies', () => {
    const w = mount(SetupChecklist, {
      props: { status: status([item('products_loaded', true, '12'), item('policies', false, 'delivery_policy,payment_policy')]) },
    })
    expect(w.find('[data-test=setup-products_loaded]').attributes('data-done')).toBe('true')
    expect(w.find('[data-test=setup-policies]').attributes('data-done')).toBe('false')
    expect(w.find('[data-test=setup-policies]').text()).toContain('delivery, payment')
  })

  it('is hidden when everything is done or nothing was loaded', () => {
    expect(mount(SetupChecklist, { props: { status: status([item('budget', true)]) } }).find('[data-test=setup]').exists()).toBe(false)
    expect(mount(SetupChecklist, { props: { status: null } }).find('[data-test=setup]').exists()).toBe(false)
  })
})
