import { defineStore } from 'pinia'
import { api } from '@/api'

export const useInbox = defineStore('inbox', {
  state: () => ({
    conversations: [],
    filter: null, // null = all, or 'ai' | 'human' | 'draft' | 'mine'
    query: '',
    page: 0,
    pageSize: 20,
    total: 0,
    draftsWaiting: 0,
    current: null, // { conversation, profile, messages }
    currentName: null,
    loading: false,
    error: null,
    lastSend: null, // result of the last send, so a refusal can be shown
  }),
  getters: {
    draftCount: (s) => s.draftsWaiting,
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
    filterParams() {
      const p = {}
      if (this.filter === 'ai' || this.filter === 'human') p.state = this.filter
      if (this.filter === 'draft') p.has_draft = 1
      if (this.filter === 'mine') p.assigned_to = 'me'
      if (this.query) p.q = this.query
      return p
    },
    async loadList() {
      this.loading = true
      const params = this.filterParams()
      const [rows, total, drafts] = await Promise.all([
        this.run(() => api.listConversations({ ...params, start: this.page * this.pageSize, limit: this.pageSize })),
        this.run(() => api.countConversations(params)),
        this.run(() => api.countConversations({ has_draft: 1 })),
      ])
      if (total !== null) this.total = total
      if (drafts !== null) this.draftsWaiting = drafts
      if (rows && !rows.length && this.page > 0) {
        // the last row of the last page went away: step back one page
        this.page = Math.max(0, Math.ceil(this.total / this.pageSize) - 1)
        this.loading = false
        return this.loadList()
      }
      if (rows) this.conversations = rows
      this.loading = false
    },
    async setFilter(filter) {
      this.filter = filter
      this.page = 0
      await this.loadList()
    },
    async setQuery(query) {
      this.query = (query || '').trim()
      this.page = 0
      await this.loadList()
    },
    async setPage(page) {
      this.page = Math.max(0, page)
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
    async assign(user) {
      return this.after(await this.run(() => api.assignConversation(this.currentName, user || null)))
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
