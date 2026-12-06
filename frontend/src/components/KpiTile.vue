<template>
  <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-4" data-test="kpi">
    <div class="text-xs text-ink-gray-6">{{ label }}</div>
    <div class="mt-1 text-2xl font-semibold text-ink-gray-9">{{ value }}</div>
    <div v-if="hint" class="mt-1 text-xs text-ink-gray-5">{{ hint }}</div>
  </div>
</template>

<script setup>
defineProps({ label: String, value: [String, Number], hint: String })
</script>
