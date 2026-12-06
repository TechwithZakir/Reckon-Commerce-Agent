import { defineStore } from 'pinia'
import { api } from '@/api'

export const useApprovals = defineStore('approvals', {
  state: () => ({ setup: null, center: null, actions: [], error: null, bulkResult: null }),
  getters: {
    lowRiskCount: (s) => s.actions.filter((a) => a.risk === 'low').length,
  },
  actions: {
    async run(fn) {
      this.error = null
      try {
        return await fn()
      } catch (e) {
        this.error = e?.messages?.[0] || e?.message || __('Something went wrong.')
        return null
      }
    },
    async loadCenter() {
      const data = await this.run(() => api.commandCenter())
      if (data) this.center = data
    },
    async loadSetup() {
      // Only admins may read it; for anyone else the card simply does not appear.
      try {
        this.setup = await api.setupStatus()
      } catch {
        this.setup = null
      }
    },
    async loadActions() {
      const rows = await this.run(() => api.listPendingActions())
      if (rows) this.actions = rows
    },
    async load() {
      await Promise.all([this.loadCenter(), this.loadActions(), this.loadSetup()])
    },
    async decide(fn) {
      const result = await this.run(fn)
      const problem = this.error
      await this.load() // an expired or already-decided action is dropped by the refetch
      if (problem) this.error = problem
      return result
    },
    approve(name) {
      return this.decide(() => api.approveAction(name))
    },
    reject(name) {
      return this.decide(() => api.rejectAction(name))
    },
    edit(name, payload) {
      return this.decide(() => api.editAction(name, payload))
    },
    async bulkApprove() {
      this.bulkResult = await this.decide(() => api.bulkApproveLowRisk())
    },
  },
})
