<template>
  <div class="flex h-full flex-col">
    <div class="flex gap-1 border-b border-gray-200 p-2" role="tablist">
      <button
        v-for="f in filters"
        :key="f.key ?? 'all'"
        role="tab"
        :data-test="`filter-${f.key ?? 'all'}`"
        class="rounded px-3 py-1 text-sm"
        :class="filter === f.key ? 'bg-gray-900 text-white' : 'text-gray-700 hover:bg-gray-100'"
        @click="$emit('filter', f.key)"
      >
        {{ f.label }}
      </button>
    </div>
    <p v-if="!conversations.length" class="p-4 text-sm text-gray-600" data-test="empty">
      {{ __('No conversations yet.') }}
    </p>
    <ul class="flex-1 overflow-y-auto">
      <li
        v-for="c in conversations"
        :key="c.name"
        data-test="conversation"
        class="cursor-pointer border-b border-gray-100 px-3 py-3 hover:bg-gray-50"
        :class="{ 'bg-gray-100': c.name === selected }"
        @click="$emit('select', c.name)"
      >
        <div class="flex items-center justify-between">
          <span class="font-medium text-gray-900">{{ c.customer_name || c.phone }}</span>
          <span v-if="c.has_draft" class="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800" data-test="draft-badge">
            {{ __('Draft waiting') }}
          </span>
          <span v-else-if="c.state === 'human'" class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-800">
            {{ __('With staff') }}
          </span>
        </div>
        <div class="mt-1 truncate text-sm text-gray-600">{{ c.last_message }}</div>
      </li>
    </ul>
  </div>
</template>

<script setup>
defineProps({ conversations: { type: Array, default: () => [] }, selected: String, filter: String })
defineEmits(['select', 'filter'])
const filters = [
  { key: null, label: __('All') },
  { key: 'ai', label: __('AI handling') },
  { key: 'human', label: __('With staff') },
]
</script>
