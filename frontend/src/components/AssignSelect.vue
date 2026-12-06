<template>
  <label class="flex items-center gap-2 text-xs text-ink-gray-6">
    {{ __('Assigned to') }}
    <select
      data-test="assign"
      class="rounded border border-outline-gray-2 px-2 py-1 text-sm text-ink-gray-9"
      :value="modelValue || ''"
      :disabled="disabled"
      @change="$emit('assign', $event.target.value || null)"
    >
      <option value="">{{ __('Nobody') }}</option>
      <option v-for="m in team" :key="m.user" :value="m.user">{{ m.full_name }}</option>
    </select>
  </label>
</template>

<script setup>
defineProps({ team: { type: Array, default: () => [] }, modelValue: String, disabled: Boolean })
defineEmits(['assign'])
</script>
