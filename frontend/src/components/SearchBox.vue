<template>
  <div class="relative">
    <input
      v-model="text"
      type="search"
      data-test="search"
      class="w-full rounded border border-outline-gray-2 px-3 py-2 text-sm"
      :placeholder="placeholder"
      :aria-label="placeholder"
      @input="schedule"
      @keydown.enter.prevent="flush"
    />
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({ modelValue: { type: String, default: '' }, placeholder: String, delay: { type: Number, default: 300 } })
const emit = defineEmits(['search'])
const text = ref(props.modelValue)
let timer = null

watch(() => props.modelValue, (v) => { if (v !== text.value.trim()) text.value = v })

function flush() {
  clearTimeout(timer)
  emit('search', text.value.trim())
}
function schedule() {
  clearTimeout(timer)
  timer = setTimeout(flush, props.delay)
}
onBeforeUnmount(() => clearTimeout(timer))
</script>
