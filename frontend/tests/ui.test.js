import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/api', () => ({
  api: { listProducts: vi.fn(), countProducts: vi.fn(), importProducts: vi.fn(), getSettings: vi.fn(), saveSettings: vi.fn(), listTeam: vi.fn() },
}))
import { api } from '@/api'
import Pager from '@/components/Pager.vue'
import SearchBox from '@/components/SearchBox.vue'
import CsvImport from '@/components/CsvImport.vue'
import AssignSelect from '@/components/AssignSelect.vue'
import { useProducts } from '@/stores/products'

beforeEach(() => {
  setActivePinia(createPinia())
  Object.values(api).forEach((f) => f.mockReset())
})

describe('Pager', () => {
  it('disables Previous on the first page and Next on the last', async () => {
    const first = mount(Pager, { props: { total: 45, page: 0, pageSize: 20 } })
    expect(first.find('[data-test=prev]').attributes('disabled')).toBeDefined()
    await first.find('[data-test=next]').trigger('click')
    expect(first.emitted('page')[0]).toEqual([1])
    const last = mount(Pager, { props: { total: 45, page: 2, pageSize: 20 } })
    expect(last.find('[data-test=next]').attributes('disabled')).toBeDefined()
  })
  it('is hidden with no rows', () => {
    expect(mount(Pager, { props: { total: 0 } }).find('[data-test=pager]').exists()).toBe(false)
  })
})

describe('SearchBox', () => {
  it('emits one trimmed search after the delay', async () => {
    vi.useFakeTimers()
    const w = mount(SearchBox, { props: { placeholder: 'x', delay: 100 } })
    await w.find('input').setValue('  blue ')
    expect(w.emitted('search')).toBeUndefined()
    vi.advanceTimersByTime(150)
    expect(w.emitted('search')).toEqual([['blue']])
    vi.useRealTimers()
  })
})

describe('CsvImport', () => {
  it('emits check and import with the text, and shows problems', async () => {
    const w = mount(CsvImport, { props: { report: { dry_run: true, created: 1, updated: 0, rejected: 1, problems: [{ row: 3, problem: 'bad price' }] } } })
    await w.find('[data-test=csv]').setValue('a,b')
    await w.find('[data-test=check]').trigger('click')
    await w.find('[data-test=commit]').trigger('click')
    expect(w.emitted('check')[0]).toEqual(['a,b'])
    expect(w.emitted('commit')[0]).toEqual(['a,b'])
    expect(w.find('[data-test=problems]').text()).toContain('bad price')
  })
})

describe('AssignSelect', () => {
  it('emits the user, or null for nobody', async () => {
    const w = mount(AssignSelect, { props: { team: [{ user: 'a@x.com', full_name: 'A' }], modelValue: null } })
    await w.find('select').setValue('a@x.com')
    await w.find('select').setValue('')
    expect(w.emitted('assign')).toEqual([['a@x.com'], [null]])
  })
})

describe('products store', () => {
  it('searches from page 0 and reloads after a real import only', async () => {
    api.listProducts.mockResolvedValue([])
    api.countProducts.mockResolvedValue(0)
    api.importProducts.mockResolvedValue({ created: 1, updated: 0, rejected: 0, problems: [] })
    const s = useProducts()
    s.page = 3
    await s.setQuery(' shirt ')
    expect(s.page).toBe(0)
    expect(api.listProducts).toHaveBeenLastCalledWith({ q: 'shirt', start: 0, limit: 20 })
    api.listProducts.mockClear()
    await s.runImport('csv', true)
    expect(api.listProducts).not.toHaveBeenCalled()
    expect(s.report.dry_run).toBe(true)
    await s.runImport('csv', false)
    expect(api.listProducts).toHaveBeenCalled()
  })
})
