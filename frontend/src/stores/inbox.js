import { defineStore } from 'pinia'
import { api } from '@/api'

export const useInbox = defineStore('inbox', {
  state: () => ({
    conversations: [],
    filter: null, // null = all, or 'ai' | 'human'
    current: null, // { conversation, profile, messages }
    currentName: null,
    loading: false,
    error: null,
    lastSend: null, // result of the last send, so a refusal can be shown
  }),
  getters: {
    draftCount: (s) => s.conversations.filter((c) => c.has_draft).length,
    draft: (s) => (s.current?.messages || []).find((m) => m.status === 'draft') || null,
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
    async loadList() {
      this.loading = true
      const rows = await this.run(() => api.listConversations(this.filter))
      if (rows) this.conversations = rows
      this.loading = false
    },
    async setFilter(filter) {
      this.filter = filter
      await this.loadList()
    },
    async open(name) {
      if (this.currentName !== name) this.lastSend = null // a send result belongs to the conversation it was made in
      this.currentName = name
      const data = await this.run(() => api.getConversation(name))
      if (data && this.currentName === name) this.current = data
    },
    close() {
      this.currentName = null
      this.current = null
      this.lastSend = null
    },
    async after(result) {
      const problem = this.error // the refetch below must not wipe the reason an action failed
      await this.open(this.currentName)
      await this.loadList()
      if (problem) this.error = problem
      return result
    },
    async takeOver() {
      return this.after(await this.run(() => api.takeOver(this.currentName)))
    },
    async returnToAi() {
      return this.after(await this.run(() => api.returnToAi(this.currentName)))
    },
    async reply(text) {
      const result = await this.run(() => api.sendReply(this.currentName, text))
      this.lastSend = result
      return this.after(result)
    },
    async approve(message, text) {
      const result = await this.run(() => api.approveDraft(message, text))
      this.lastSend = result
      return this.after(result)
    },
    async reject(message) {
      this.lastSend = null
      return this.after(await this.run(() => api.rejectDraft(message)))
    },
  },
})
