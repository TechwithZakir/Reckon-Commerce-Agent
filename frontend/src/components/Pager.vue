<template>
  <div v-if="total > 0" class="flex items-center justify-between gap-2 px-3 py-2 text-sm text-ink-gray-7" data-test="pager">
    <span data-test="range">{{ __('{0}–{1} of {2}', [from, to, total]) }}</span>
    <span class="flex gap-1">
      <Button size="sm" data-test="prev" :disabled="page <= 0" @click="$emit('page', page - 1)">{{ __('Previous') }}</Button>
      <Button size="sm" data-test="next" :disabled="to >= total" @click="$emit('page', page + 1)">{{ __('Next') }}</Button>
    </span>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Button } from 'frappe-ui'

const props = defineProps({ total: { type: Number, default: 0 }, page: { type: Number, default: 0 }, pageSize: { type: Number, default: 20 } })
defineEmits(['page'])
const from = computed(() => props.page * props.pageSize + 1)
const to = computed(() => Math.min(props.total, (props.page + 1) * props.pageSize))
</script>
