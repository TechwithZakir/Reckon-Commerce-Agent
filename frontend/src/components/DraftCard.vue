<template>
  <div class="my-3 rounded-lg border border-amber-300 bg-amber-50 p-3" data-test="draft">
    <div class="mb-1 text-xs font-medium text-amber-800">{{ __('Suggested reply') }}</div>
    <textarea
      v-if="editing"
      v-model="text"
      rows="4"
      data-test="draft-text"
      class="w-full rounded border border-outline-gray-2 p-2 text-sm"
    />
    <p v-else class="whitespace-pre-wrap text-sm text-ink-gray-9" data-test="draft-body">{{ message.text }}</p>
    <div v-if="isAdmin" class="mt-3 flex flex-wrap gap-2">
      <Button variant="solid" :loading="busy" data-test="approve" @click="$emit('approve', editing ? text : undefined)">
        {{ editing ? __('Send edited reply') : __('Approve and send') }}
      </Button>
      <Button v-if="!editing" data-test="edit" @click="startEdit">{{ __('Edit') }}</Button>
      <Button v-else @click="editing = false">{{ __('Cancel edit') }}</Button>
      <Button theme="red" data-test="reject" @click="$emit('reject')">{{ __('Reject') }}</Button>
    </div>
    <p v-else class="mt-2 text-xs text-ink-gray-6" data-test="admin-only">
      {{ __('An admin has to approve this reply.') }}
    </p>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Button } from 'frappe-ui'

const props = defineProps({ message: Object, isAdmin: Boolean, busy: Boolean })
defineEmits(['approve', 'reject'])
const editing = ref(false)
const text = ref('')
function startEdit() {
  text.value = props.message.text || ''
  editing.value = true
}
</script>
