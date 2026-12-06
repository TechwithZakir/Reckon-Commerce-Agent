<template>
  <div class="space-y-3 p-4 text-sm" data-test="customer">
    <div class="font-medium text-ink-gray-9">{{ profile?.customer_name }}</div>
    <div class="text-ink-gray-6">{{ profile?.phone }}</div>
    <dl class="space-y-2">
      <div>
        <dt class="text-xs text-ink-gray-5">{{ __('Language') }}</dt>
        <dd>{{ profile?.language || '-' }}</dd>
      </div>
      <div>
        <dt class="text-xs text-ink-gray-5">{{ __('Messages') }}</dt>
        <dd data-test="opt">{{ profile?.opted_out ? __('Opted out') : __('Can receive messages') }}</dd>
      </div>
      <div>
        <dt class="text-xs text-ink-gray-5">{{ __('Reply window') }}</dt>
        <dd data-test="window">{{ open ? __('Open') : __('Closed (template only)') }}</dd>
      </div>
      <div v-if="conversation?.handover_reason">
        <dt class="text-xs text-ink-gray-5">{{ __('Handover reason') }}</dt>
        <dd>{{ conversation.handover_reason }}</dd>
      </div>
    </dl>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { windowOpen } from '@/utils/format'

const props = defineProps({ profile: Object, conversation: Object })
const open = computed(() => windowOpen(props.conversation?.window_expires_at))
</script>
