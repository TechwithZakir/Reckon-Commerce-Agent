import { defineStore } from 'pinia'
import { api } from '@/api'

export const useTeam = defineStore('team', {
  state: () => ({ members: [], loaded: false, error: null }),
  actions: {
    async load() {
      this.error = null
      try {
        this.members = await api.listTeam()
        this.loaded = true
      } catch (e) {
        this.error = e?.messages?.[0] || e?.message || __('Something went wrong.')
      }
    },
  },
})
