import { describe, expect, it, vi } from 'vitest'
import { bindRealtime, EVENTS } from '@/socket'
import { formatCost, formatPercent, sendProblem, timeLeft } from '@/utils/format'

function fakeSocket() {
  const handlers = {}
  return {
    handlers,
    on: (e, fn) => (handlers[e] = fn),
    off: (e) => delete handlers[e],
  }
}

describe('realtime', () => {
  const stores = () => ({
    inbox: { currentName: 'C1', loadList: vi.fn(), open: vi.fn() },
    approvals: { loadCenter: vi.fn(), load: vi.fn() },
  })

  it('listens for the four events', () => {
    const socket = fakeSocket()
    bindRealtime(socket, stores())
    expect(Object.keys(socket.handlers).sort()).toEqual([...EVENTS].sort())
  })

  it('a message for the open conversation reloads the list and the thread', () => {
    const socket = fakeSocket()
    const s = stores()
    bindRealtime(socket, s)
    socket.handlers.message({ conversation: 'C1' })
    expect(s.inbox.loadList).toHaveBeenCalled()
    expect(s.inbox.open).toHaveBeenCalledWith('C1')
  })

  it('a message for another conversation reloads only the list', () => {
    const socket = fakeSocket()
    const s = stores()
    bindRealtime(socket, s)
    socket.handlers.draft_ready({ conversation: 'OTHER' })
    expect(s.inbox.loadList).toHaveBeenCalled()
    expect(s.inbox.open).not.toHaveBeenCalled()
  })

  it('action_pending reloads approvals; the returned function unbinds', () => {
    const socket = fakeSocket()
    const s = stores()
    const off = bindRealtime(socket, s)
    socket.handlers.action_pending({ action: 'A1' })
    expect(s.approvals.load).toHaveBeenCalled()
    off()
    expect(Object.keys(socket.handlers)).toEqual([])
  })
})

describe('format', () => {
  it('formats cost, percent and time left', () => {
    expect(formatCost(2500000)).toBe('2.50')
    expect(formatCost(null)).toBe('0.00')
    expect(formatPercent(0.756)).toBe('76%')
    expect(formatPercent(null)).toBe('-')
    expect(timeLeft('2000-01-01 00:00:00')).toBeNull()
    expect(timeLeft('2030-01-01 10:30:00', new Date('2030-01-01T08:00:00'))).toEqual({ hours: 2, minutes: 30 })
  })
  it('sendProblem is null when sent', () => {
    expect(sendProblem({ sent: true })).toBeNull()
    expect(sendProblem({ sent: false, refused: 'opted_out' })).toContain('opted out')
  })
})
