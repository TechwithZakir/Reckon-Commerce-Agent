<template>
  <div class="rounded-lg border border-gray-200 bg-white p-4" data-test="kpi">
    <div class="text-xs text-gray-600">{{ label }}</div>
    <div class="mt-1 text-2xl font-semibold text-gray-900">{{ value }}</div>
    <div v-if="hint" class="mt-1 text-xs text-gray-500">{{ hint }}</div>
  </div>
</template>

<script setup>
defineProps({ label: String, value: [String, Number], hint: String })
</script>
