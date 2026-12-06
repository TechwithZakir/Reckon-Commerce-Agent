<template>
  <div class="mx-auto max-w-4xl space-y-6 p-4 md:p-6">
    <h1 class="text-xl font-semibold text-ink-gray-9">{{ __('Command Center') }}</h1>
    <p v-if="approvals.error" class="text-sm text-red-700" data-test="error">{{ approvals.error }}</p>

    <SetupChecklist v-if="session.isAdmin" :status="approvals.setup" />

    <div v-if="c" class="grid grid-cols-2 gap-3 md:grid-cols-3">
      <KpiTile :label="__('Waiting for approval')" :value="c.pending_actions" />
      <KpiTile :label="__('Drafts waiting')" :value="c.drafts_waiting" />
      <KpiTile :label="__('AI handling')" :value="c.conversations_ai" :hint="__('{0} with staff', [c.conversations_human])" />
      <KpiTile :label="__('Handovers today')" :value="c.handovers_today" />
      <KpiTile :label="__('AI cost today')" :value="formatCost(c.ai_cost_today_micro)" />
      <KpiTile :label="__('Drafts approved (7 days)')" :value="formatPercent(c.draft_approval_rate)" />
    </div>

    <section>
      <div class="mb-2 flex items-center justify-between">
        <h2 class="font-medium text-ink-gray-9">{{ __('Needs your approval') }}</h2>
        <Button v-if="session.isAdmin && approvals.lowRiskCount" data-test="bulk" @click="approvals.bulkApprove()">
          {{ __('Approve all low-risk ({0})', [approvals.lowRiskCount]) }}
        </Button>
      </div>
      <p v-if="!approvals.actions.length" class="text-sm text-ink-gray-6" data-test="empty">
        {{ __('Nothing needs your approval right now.') }}
      </p>
      <div class="space-y-3">
        <ApprovalCard
          v-for="a in approvals.actions"
          :key="a.name"
          :action="a"
          :is-admin="session.isAdmin"
          @approve="approvals.approve(a.name)"
          @reject="approvals.reject(a.name)"
          @edit="(p) => approvals.edit(a.name, p)"
        />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { Button } from 'frappe-ui'
import ApprovalCard from '@/components/ApprovalCard.vue'
import KpiTile from '@/components/KpiTile.vue'
import SetupChecklist from '@/components/SetupChecklist.vue'
import { useApprovals } from '@/stores/approvals'
import { useSession } from '@/stores/session'
import { formatCost, formatPercent } from '@/utils/format'

const approvals = useApprovals()
const session = useSession()
const c = computed(() => approvals.center)
onMounted(() => approvals.load())
</script>
