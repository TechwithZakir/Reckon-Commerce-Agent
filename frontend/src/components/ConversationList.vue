<template>
  <div class="flex h-full flex-col">
    <div class="border-b border-outline-gray-1 p-2">
      <SearchBox :model-value="query" :placeholder="__('Search name, phone or message')" @search="(q) => $emit('search', q)" />
    </div>
    <div class="flex gap-1 overflow-x-auto border-b border-outline-gray-1 p-2" role="tablist">
      <button
        v-for="f in filters"
        :key="f.key ?? 'all'"
        role="tab"
        :data-test="`filter-${f.key ?? 'all'}`"
        class="whitespace-nowrap rounded px-3 py-1 text-sm"
        :class="filter === f.key ? 'bg-surface-selected text-ink-gray-9 font-semibold' : 'text-ink-gray-7 hover:bg-surface-gray-2'"
        @click="$emit('filter', f.key)"
      >
        {{ f.label }}
      </button>
    </div>
    <p v-if="!conversations.length" class="p-4 text-sm text-ink-gray-6" data-test="empty">
      {{ __('No conversations found.') }}
    </p>
    <ul class="flex-1 overflow-y-auto">
      <li
        v-for="c in conversations"
        :key="c.name"
        data-test="conversation"
        class="cursor-pointer border-b border-outline-gray-1 px-3 py-3 hover:bg-surface-gray-1"
        :class="{ 'bg-surface-gray-2': c.name === selected }"
        @click="$emit('select', c.name)"
      >
        <div class="flex items-center justify-between">
          <span class="font-medium text-ink-gray-9">{{ c.customer_name || c.phone }}</span>
          <span v-if="c.has_draft" class="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800" data-test="draft-badge">
            {{ __('Draft waiting') }}
          </span>
          <span v-else-if="c.state === 'human'" class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-800" data-test="staff-badge">
            {{ __('With staff') }}
          </span>
        </div>
        <div class="mt-1 truncate text-sm text-ink-gray-6">{{ c.last_message }}</div>
      </li>
    </ul>
    <Pager :total="total" :page="page" :page-size="pageSize" class="border-t border-outline-gray-1" @page="(p) => $emit('page', p)" />
  </div>
</template>

<script setup>
import Pager from './Pager.vue'
import SearchBox from './SearchBox.vue'

defineProps({
  conversations: { type: Array, default: () => [] },
  selected: String,
  filter: String,
  query: { type: String, default: '' },
  total: { type: Number, default: 0 },
  page: { type: Number, default: 0 },
  pageSize: { type: Number, default: 20 },
})
defineEmits(['select', 'filter', 'search', 'page'])
const filters = [
  { key: null, label: __('All') },
  { key: 'ai', label: __('AI handling') },
  { key: 'human', label: __('With staff') },
  { key: 'draft', label: __('Drafts') },
  { key: 'mine', label: __('Mine') },
]
</script>
