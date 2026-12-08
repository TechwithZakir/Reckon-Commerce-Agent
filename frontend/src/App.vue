<template>
  <div class="flex h-full flex-col md:flex-row">
    <!-- Inside the desk the desk sidebar is the menu; the company comes from the session. -->
    <nav v-if="!embedded" class="flex items-center gap-1 overflow-x-auto border-b border-outline-gray-1 bg-surface-white p-2 md:w-52 md:flex-col md:items-stretch md:border-b-0 md:border-r md:p-3">
      <div class="hidden px-2 pb-3 md:block">
        <div class="text-sm font-semibold text-ink-gray-9">{{ __('Reckon AI - Commerce Agent') }}</div>
        <div class="text-xs text-ink-gray-6">{{ session.companyName }}</div>
      </div>
      <RouterLink to="/" class="rounded px-3 py-2 text-sm hover:bg-surface-gray-2" active-class="bg-surface-gray-2 font-medium" exact-active-class="bg-surface-gray-2 font-medium">
        {{ __('Command Center') }}
      </RouterLink>
      <RouterLink to="/inbox" class="flex items-center justify-between rounded px-3 py-2 text-sm hover:bg-surface-gray-2" active-class="bg-surface-gray-2 font-medium">
        {{ __('Inbox') }}
        <span v-if="inbox.draftCount" class="rounded-full bg-amber-500 px-2 text-xs text-white" data-test="nav-drafts">{{ inbox.draftCount }}</span>
      </RouterLink>
      <RouterLink to="/products" class="whitespace-nowrap rounded px-3 py-2 text-sm hover:bg-surface-gray-2" active-class="bg-surface-gray-2 font-medium">
        {{ __('Products') }}
      </RouterLink>
      <RouterLink v-if="session.isAdmin" to="/settings" class="whitespace-nowrap rounded px-3 py-2 text-sm hover:bg-surface-gray-2" active-class="bg-surface-gray-2 font-medium">
        {{ __('Settings') }}
      </RouterLink>
    </nav>
    <main class="min-h-0 flex-1 overflow-y-auto bg-surface-gray-1">
      <RouterView />
    </main>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useInbox } from '@/stores/inbox'
import { useSession } from '@/stores/session'

const inbox = useInbox()
const session = useSession()
const embedded = window.self !== window.top // shown inside the desk page

onMounted(() => inbox.loadList())
</script>
