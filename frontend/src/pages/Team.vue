<template>
  <div class="mx-auto max-w-3xl space-y-4 p-4 md:p-6">
    <h1 class="text-xl font-semibold text-ink-gray-9">{{ __('Team') }}</h1>
    <p v-if="team.error" class="text-sm text-red-700" data-test="error">{{ team.error }}</p>
    <p v-else-if="team.loaded && !team.members.length" class="text-sm text-ink-gray-6" data-test="empty">{{ __('Nobody has access yet.') }}</p>
    <ul class="divide-y divide-outline-gray-1 rounded-lg border border-outline-gray-1 bg-surface-white">
      <li v-for="m in team.members" :key="m.user" class="flex items-center justify-between gap-2 px-4 py-3" data-test="member">
        <div class="min-w-0">
          <div class="truncate font-medium text-ink-gray-9">{{ m.full_name }}</div>
          <div class="truncate text-xs text-ink-gray-6">{{ m.user }}</div>
        </div>
        <div class="shrink-0 text-right text-xs text-ink-gray-7">
          <div data-test="role">{{ m.role === 'admin' ? __('Admin') : __('Staff') }}</div>
          <div data-test="assigned">{{ __('{0} assigned', [m.assigned]) }}</div>
        </div>
      </li>
    </ul>
    <p class="text-xs text-ink-gray-6">{{ __('To add or remove people, use the Team page of your Reckon account.') }}</p>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useTeam } from '@/stores/team'

const team = useTeam()
onMounted(() => team.load())
</script>
