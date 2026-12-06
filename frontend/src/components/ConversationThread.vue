<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center justify-between border-b border-outline-gray-1 px-4 py-3">
      <div>
        <div class="font-medium text-ink-gray-9">{{ data.profile?.customer_name }}</div>
        <div class="text-xs text-ink-gray-6" data-test="state">
          {{ data.conversation.state === 'ai' ? __('AI is handling this') : __('With staff') }}
        </div>
      </div>
      <div class="flex flex-wrap items-center justify-end gap-2">
        <AssignSelect
          v-if="data.conversation.state !== 'closed'"
          :team="team"
          :model-value="data.conversation.assigned_to"
          @assign="(u) => $emit('assign', u)"
        />
        <Button v-if="data.conversation.state === 'ai'" data-test="take-over" @click="$emit('take-over')">
          {{ __('Take over') }}
        </Button>
        <Button v-else-if="isAdmin" data-test="return-to-ai" @click="$emit('return-to-ai')">
          {{ __('Hand back to AI') }}
        </Button>
      </div>
    </header>

    <div class="flex-1 overflow-y-auto px-4 py-3">
      <template v-for="m in data.messages" :key="m.name">
        <DraftCard
          v-if="m.status === 'draft'"
          :message="m"
          :is-admin="isAdmin"
          :busy="busy"
          @approve="(text) => $emit('approve', m.name, text)"
          @reject="$emit('reject', m.name)"
        />
        <div v-else class="my-2 flex" :class="m.direction === 'inbound' ? 'justify-start' : 'justify-end'">
          <div
            class="max-w-[80%] whitespace-pre-wrap rounded-lg px-3 py-2 text-sm"
            :class="m.direction === 'inbound' ? 'bg-surface-gray-2 text-ink-gray-9' : 'bg-blue-600 text-white'"
            data-test="bubble"
          >
            {{ m.text || `[${m.type}]` }}
            <div v-if="m.status === 'failed'" class="mt-1 text-xs text-red-200" data-test="failed">
              {{ __('Not delivered') }}
            </div>
          </div>
        </div>
      </template>
    </div>

    <p v-if="problem" class="mx-4 mb-2 rounded bg-red-50 p-2 text-sm text-red-700" data-test="problem">{{ problem }}</p>

    <footer v-if="data.conversation.state === 'human'" class="border-t border-outline-gray-1 p-3">
      <textarea
        v-model="text"
        rows="2"
        data-test="reply-text"
        class="w-full rounded border border-outline-gray-2 p-2 text-sm"
        :placeholder="__('Type a reply')"
      />
      <div class="mt-2 flex justify-end">
        <Button variant="solid" :disabled="!text.trim()" data-test="send" @click="send">{{ __('Send') }}</Button>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Button } from 'frappe-ui'
import AssignSelect from './AssignSelect.vue'
import DraftCard from './DraftCard.vue'
import { sendProblem } from '@/utils/format'

const props = defineProps({ data: Object, isAdmin: Boolean, lastSend: Object, busy: Boolean, team: { type: Array, default: () => [] } })
const emit = defineEmits(['take-over', 'return-to-ai', 'reply', 'approve', 'reject', 'assign'])
const text = ref('')
const problem = computed(() => sendProblem(props.lastSend))
function send() {
  emit('reply', text.value.trim())
  text.value = ''
}
</script>
