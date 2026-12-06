<template>
  <div class="mx-auto max-w-4xl space-y-4 p-4 md:p-6">
    <h1 class="text-xl font-semibold text-ink-gray-9">{{ __('Products') }}</h1>
    <p v-if="products.error" class="text-sm text-red-700" data-test="error">{{ products.error }}</p>

    <CsvImport
      v-if="session.isAdmin"
      :report="products.report"
      :busy="products.importing"
      @check="(csv) => products.runImport(csv, true)"
      @commit="(csv) => products.runImport(csv, false)"
    />

    <section class="rounded-lg border border-outline-gray-1 bg-surface-white">
      <div class="p-3"><SearchBox :model-value="products.query" :placeholder="__('Search code, name or alias')" @search="products.setQuery" /></div>
      <p v-if="!products.rows.length" class="px-4 pb-4 text-sm text-ink-gray-6" data-test="empty">{{ __('No products found.') }}</p>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-left text-sm" data-test="products">
          <thead class="border-y border-outline-gray-1 bg-surface-gray-1 text-xs text-ink-gray-6">
            <tr>
              <th class="px-3 py-2">{{ __('Code') }}</th>
              <th class="px-3 py-2">{{ __('Name') }}</th>
              <th class="px-3 py-2 text-right">{{ __('Price') }}</th>
              <th class="px-3 py-2">{{ __('Availability') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in products.rows" :key="p.item_code" class="border-b border-outline-gray-1" data-test="product">
              <td class="whitespace-nowrap px-3 py-2 font-mono text-xs">{{ p.item_code }}</td>
              <td class="px-3 py-2">{{ p.item_name }}</td>
              <td class="whitespace-nowrap px-3 py-2 text-right">{{ p.price === null ? '—' : p.price }}</td>
              <td class="whitespace-nowrap px-3 py-2">{{ availability(p) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pager :total="products.total" :page="products.page" :page-size="products.pageSize" @page="products.setPage" />
    </section>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import CsvImport from '@/components/CsvImport.vue'
import Pager from '@/components/Pager.vue'
import SearchBox from '@/components/SearchBox.vue'
import { useProducts } from '@/stores/products'
import { useSession } from '@/stores/session'

const products = useProducts()
const session = useSession()
onMounted(() => products.load())

function availability(p) {
  if (p.availability === 'in_stock') return __('In stock ({0})', [p.available_qty])
  if (p.availability === 'out_of_stock') return __('Out of stock')
  return __('Stock unknown')
}
</script>
