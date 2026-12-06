import { defineStore } from 'pinia'
import { api } from '@/api'

export const useProducts = defineStore('products', {
  state: () => ({
    rows: [],
    total: 0,
    query: '',
    page: 0,
    pageSize: 20,
    error: null,
    importing: false,
    report: null, // { dry_run, created, updated, rejected, problems }
  }),
  actions: {
    problem(e) {
      this.error = e?.messages?.[0] || e?.message || __('Something went wrong.')
    },
    async load() {
      this.error = null
      try {
        const [rows, total] = await Promise.all([
          api.listProducts({ q: this.query, start: this.page * this.pageSize, limit: this.pageSize }),
          api.countProducts(this.query),
        ])
        this.rows = rows
        this.total = total
      } catch (e) {
        this.problem(e)
      }
    },
    async setQuery(q) {
      this.query = (q || '').trim()
      this.page = 0
      await this.load()
    },
    async setPage(page) {
      this.page = Math.max(0, page)
      await this.load()
    },
    async runImport(csv, dryRun) {
      this.error = null
      this.importing = true
      try {
        const report = await api.importProducts(csv, dryRun)
        this.report = { ...report, dry_run: dryRun }
        if (!dryRun) await this.load()
      } catch (e) {
        this.report = null
        this.problem(e)
      } finally {
        this.importing = false
      }
    },
    clearReport() {
      this.report = null
    },
  },
})
