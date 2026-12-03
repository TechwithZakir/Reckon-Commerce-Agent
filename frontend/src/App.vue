<template>
  <div class="flex h-full flex-col md:flex-row">
    <nav class="flex items-center gap-1 border-b border-gray-200 bg-white p-2 md:w-52 md:flex-col md:items-stretch md:border-b-0 md:border-r md:p-3">
      <div class="hidden px-2 pb-3 md:block">
        <div class="text-sm font-semibold text-gray-900">{{ __('Reckon AI - Commerce Agent') }}</div>
        <div class="text-xs text-gray-600">{{ session.companyName }}</div>
      </div>
      <RouterLink to="/" class="rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium" exact-active-class="bg-gray-100 font-medium">
        {{ __('Command Center') }}
      </RouterLink>
      <RouterLink to="/inbox" class="flex items-center justify-between rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium">
        {{ __('Inbox') }}
        <span v-if="inbox.draftCount" class="rounded-full bg-amber-500 px-2 text-xs text-white" data-test="nav-drafts">{{ inbox.draftCount }}</span>
      </RouterLink>
    </nav>
    <main class="min-h-0 flex-1 overflow-y-auto bg-gray-50"><RouterView /></main>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useInbox } from '@/stores/inbox'
import { useSession } from '@/stores/session'

const inbox = useInbox()
const session = useSession()
onMounted(() => inbox.loadList())
</script>
