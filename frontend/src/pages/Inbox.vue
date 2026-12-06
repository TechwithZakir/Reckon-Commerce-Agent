<template>
  <div class="flex h-full">
    <aside class="w-full border-r border-outline-gray-1 md:w-80" :class="{ 'hidden md:block': name }">
      <ConversationList
        :conversations="inbox.conversations"
        :selected="name"
        :filter="inbox.filter"
        :query="inbox.query"
        :total="inbox.total"
        :page="inbox.page"
        :page-size="inbox.pageSize"
        @select="(n) => router.push(`/inbox/${n}`)"
        @filter="inbox.setFilter"
        @search="inbox.setQuery"
        @page="inbox.setPage"
      />
    </aside>
    <section class="min-w-0 flex-1" :class="{ 'hidden md:block': !name }">
      <button v-if="name" class="px-4 pt-2 text-sm text-blue-700 md:hidden" data-test="back" @click="router.push('/inbox')">
        {{ __('Back to inbox') }}
      </button>
      <p v-if="!name" class="p-6 text-sm text-ink-gray-6">{{ __('Choose a conversation.') }}</p>
      <p v-else-if="inbox.error" class="p-6 text-sm text-red-700" data-test="error">{{ inbox.error }}</p>
      <ConversationThread
        v-else-if="inbox.current"
        :data="inbox.current"
        :is-admin="session.isAdmin"
        :last-send="inbox.lastSend"
        :team="team.members"
        @assign="inbox.assign"
        @take-over="inbox.takeOver()"
        @return-to-ai="inbox.returnToAi()"
        @reply="inbox.reply"
        @approve="inbox.approve"
        @reject="inbox.reject"
      />
    </section>
    <aside v-if="inbox.current" class="hidden w-64 border-l border-outline-gray-1 lg:block">
      <CustomerPanel :profile="inbox.current.profile" :conversation="inbox.current.conversation" />
    </aside>
  </div>
</template>

<script setup>
import { onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import ConversationList from '@/components/ConversationList.vue'
import ConversationThread from '@/components/ConversationThread.vue'
import CustomerPanel from '@/components/CustomerPanel.vue'
import { useInbox } from '@/stores/inbox'
import { useTeam } from '@/stores/team'
import { useSession } from '@/stores/session'

const props = defineProps({ name: String })
const router = useRouter()
const inbox = useInbox()
const team = useTeam()
const session = useSession()

onMounted(() => {
  inbox.loadList()
  team.load()
})
watch(
  () => props.name,
  (n) => (n ? inbox.open(n) : inbox.close()),
  { immediate: true },
)
</script>
