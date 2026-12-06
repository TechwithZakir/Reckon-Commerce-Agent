<template>
  <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-4" data-test="approval">
    <div class="flex items-center justify-between">
      <span class="text-xs uppercase text-ink-gray-5">{{ action.kind }}</span>
      <span class="rounded px-2 py-0.5 text-xs" :class="riskClass" data-test="risk">{{ action.risk }}</span>
    </div>
    <p class="mt-2 text-sm text-ink-gray-9">{{ action.summary }}</p>
    <p class="mt-1 text-xs text-ink-gray-5" data-test="expiry">{{ expiryText }}</p>
    <div v-if="isAdmin && left" class="mt-3 flex flex-wrap gap-2">
      <Button variant="solid" data-test="approve" @click="$emit('approve')">{{ __('Approve') }}</Button>
      <Button data-test="edit" @click="editing = !editing">{{ __('Edit') }}</Button>
      <Button theme="red" data-test="reject" @click="$emit('reject')">{{ __('Reject') }}</Button>
    </div>
    <div v-if="editing" class="mt-3">
      <textarea v-model="payload" rows="3" data-test="payload" class="w-full rounded border border-outline-gray-2 p-2 font-mono text-xs" />
      <Button class="mt-2" data-test="save" @click="save">{{ __('Save details') }}</Button>
    </div>
    <p v-if="!isAdmin" class="mt-2 text-xs text-ink-gray-6">{{ __('An admin has to decide this.') }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Button } from 'frappe-ui'
import { timeLeft } from '@/utils/format'

const props = defineProps({ action: Object, isAdmin: Boolean, now: { type: Date, default: () => new Date() } })
const emit = defineEmits(['approve', 'reject', 'edit'])
const editing = ref(false)
const payload = ref(props.action.payload || '{}')
const left = computed(() => timeLeft(props.action.expires_at, props.now))
const expiryText = computed(() =>
  left.value
    ? __('Expires in {0}h {1}m', [left.value.hours, left.value.minutes])
    : __('Expired. The assistant will ask again if it is still needed.'),
)
const riskClass = computed(
  () => ({ low: 'bg-green-100 text-green-800', medium: 'bg-amber-100 text-amber-800' })[props.action.risk] || 'bg-red-100 text-red-800',
)
function save() {
  try {
    emit('edit', JSON.parse(payload.value))
    editing.value = false
  } catch {
    payload.value = props.action.payload || '{}'
  }
}
</script>
