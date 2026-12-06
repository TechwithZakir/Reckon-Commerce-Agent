<template>
  <div class="flex h-full flex-col md:flex-row">
    <!-- Inside the desk the desk sidebar is the menu; only a vendor user still needs the company choice. -->
    <nav v-if="!embedded" class="flex items-center gap-1 overflow-x-auto border-b border-gray-200 bg-white p-2 md:w-52 md:flex-col md:items-stretch md:border-b-0 md:border-r md:p-3">
      <div class="hidden px-2 pb-3 md:block">
        <div class="text-sm font-semibold text-gray-900">{{ __('Reckon AI - Commerce Agent') }}</div>
        <select
          v-if="session.companies.length"
          data-test="company-select"
          class="mt-1 w-full rounded border border-gray-300 px-1 py-1 text-xs"
          :value="session.companyId"
          :aria-label="__('Company')"
          @change="switchCompany($event.target.value)"
        >
          <option v-for="c in session.companies" :key="c.name" :value="c.name">{{ c.company_name }}</option>
        </select>
        <div v-else class="text-xs text-gray-600">{{ session.companyName }}</div>
      </div>
      <RouterLink to="/" class="rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium" exact-active-class="bg-gray-100 font-medium">
        {{ __('Command Center') }}
      </RouterLink>
      <RouterLink to="/inbox" class="flex items-center justify-between rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium">
        {{ __('Inbox') }}
        <span v-if="inbox.draftCount" class="rounded-full bg-amber-500 px-2 text-xs text-white" data-test="nav-drafts">{{ inbox.draftCount }}</span>
      </RouterLink>
      <RouterLink to="/products" class="whitespace-nowrap rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium">
        {{ __('Products') }}
      </RouterLink>
      <RouterLink to="/team" class="whitespace-nowrap rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium">
        {{ __('Team') }}
      </RouterLink>
      <RouterLink v-if="session.isAdmin" to="/settings" class="whitespace-nowrap rounded px-3 py-2 text-sm hover:bg-gray-100" active-class="bg-gray-100 font-medium">
        {{ __('Settings') }}
      </RouterLink>
    </nav>
    <main class="min-h-0 flex-1 overflow-y-auto bg-gray-50">
      <div v-if="embedded && session.companies.length" class="flex items-center justify-end gap-2 border-b border-gray-200 bg-white px-3 py-1 text-xs text-gray-600">
        {{ __('Company') }}
        <select data-test="company-select" class="rounded border border-gray-300 px-1 py-1" :value="session.companyId" @change="switchCompany($event.target.value)">
          <option v-for="c in session.companies" :key="c.name" :value="c.name">{{ c.company_name }}</option>
        </select>
      </div>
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

function switchCompany(name) {
  localStorage.setItem('rai_company', name)
  window.location.assign(window.location.pathname + '?company=' + encodeURIComponent(name))
}
onMounted(() => inbox.loadList())
</script>
