import { defineStore } from 'pinia'
import { api } from '@/api'

export const useSettings = defineStore('settings', {
  state: () => ({ values: null, readOnly: {}, whatsapp: null, priceLists: [], error: null, saved: false, saving: false }),
  actions: {
    apply(data) {
      this.values = { ...data.values }
      this.readOnly = data.read_only || {}
      this.whatsapp = data.whatsapp || null
      this.priceLists = data.price_lists || []
    },
    problem(e) {
      this.error = e?.messages?.[0] || e?.message || __('Something went wrong.')
    },
    async load() {
      this.error = null
      try {
        this.apply(await api.getSettings())
      } catch (e) {
        this.problem(e)
      }
    },
    async save(values) {
      this.error = null
      this.saved = false
      this.saving = true
      try {
        this.apply(await api.saveSettings(values))
        this.saved = true
      } catch (e) {
        this.problem(e)
      } finally {
        this.saving = false
      }
    },
  },
})
