<template>
  <div class="mx-auto max-w-3xl space-y-4 p-4 md:p-6">
    <h1 class="text-xl font-semibold text-ink-gray-9">{{ __('Settings') }}</h1>
    <p v-if="!session.isAdmin" class="text-sm text-ink-gray-7" data-test="admin-only">{{ __('Only a Commerce Agent admin can change settings.') }}</p>
    <template v-else-if="form">
      <p v-if="store.error" class="rounded bg-red-50 p-2 text-sm text-red-700" data-test="error">{{ store.error }}</p>
      <p v-if="store.saved" class="rounded bg-green-50 p-2 text-sm text-green-800" data-test="saved">{{ __('Saved.') }}</p>

      <form class="space-y-4 rounded-lg border border-outline-gray-1 bg-surface-white p-4" @submit.prevent="save">
        <label class="block text-sm">
          <span class="text-ink-gray-7">{{ __('Your phone number') }}</span>
          <input v-model="form.owner_phone" data-test="owner_phone" class="mt-1 w-full rounded border border-outline-gray-2 px-3 py-2" />
        </label>
        <div class="grid gap-4 md:grid-cols-2">
          <label class="block text-sm">
            <span class="text-ink-gray-7">{{ __('Assistant name') }}</span>
            <input v-model="form.persona_name" data-test="persona_name" class="mt-1 w-full rounded border border-outline-gray-2 px-3 py-2" />
          </label>
          <label class="block text-sm">
            <span class="text-ink-gray-7">{{ __('Language') }}</span>
            <select v-model="form.default_language" data-test="default_language" class="mt-1 w-full rounded border border-outline-gray-2 px-3 py-2">
              <option value="bn">বাংলা</option>
              <option value="en">English</option>
            </select>
          </label>
        </div>
        <label class="block text-sm">
          <span class="text-ink-gray-7">{{ __('Selling price list') }}</span>
          <select v-model="form.selling_price_list" data-test="selling_price_list" class="mt-1 w-full rounded border border-outline-gray-2 px-3 py-2">
            <option :value="null">{{ __('None') }}</option>
            <option v-for="p in store.priceLists" :key="p.name" :value="p.name">{{ p.name }} ({{ p.currency }})</option>
          </select>
        </label>
        <label v-for="f in policies" :key="f.key" class="block text-sm">
          <span class="text-ink-gray-7">{{ f.label }}</span>
          <textarea v-model="form[f.key]" rows="3" :data-test="f.key" class="mt-1 w-full rounded border border-outline-gray-2 px-3 py-2" />
        </label>
        <Button variant="solid" type="submit" data-test="save" :disabled="store.saving">{{ __('Save') }}</Button>
      </form>

      <section class="rounded-lg border border-red-200 bg-surface-white p-4">
        <h2 class="font-medium text-ink-gray-9">{{ __('Stop the AI') }}</h2>
        <p class="mt-1 text-xs text-ink-gray-6">{{ __('With the kill switch on, the AI writes no new drafts for any customer. Staff can still reply.') }}</p>
        <p class="mt-2 text-sm" data-test="kill-state">{{ store.values.kill_switch ? __('The AI is stopped.') : __('The AI is running.') }}</p>
        <Button class="mt-2" data-test="kill" @click="toggleKill">
          {{ store.values.kill_switch ? __('Turn the AI back on') : __('Stop the AI') }}
        </Button>
      </section>

      <section class="rounded-lg border border-outline-gray-1 bg-surface-white p-4 text-sm" data-test="read-only">
        <h2 class="font-medium text-ink-gray-9">{{ __('Set by Reckon') }}</h2>
        <dl class="mt-2 grid grid-cols-2 gap-1 text-ink-gray-7">
          <dt>{{ __('Mode') }}</dt><dd data-test="mode">{{ store.readOnly.autonomy_mode }}</dd>
          <dt>{{ __('WhatsApp') }}</dt>
          <dd>{{ store.whatsapp ? `${store.whatsapp.display_name || ''} (${store.whatsapp.status})` : __('Not connected') }}</dd>
        </dl>
      </section>
    </template>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import { useSession } from '@/stores/session'
import { useSettings } from '@/stores/settings'

const FIELDS = ['owner_phone', 'persona_name', 'default_language', 'selling_price_list', 'return_policy', 'delivery_policy', 'payment_policy']
const store = useSettings()
const session = useSession()
const form = ref(null)
const policies = [
  { key: 'return_policy', label: __('Return policy') },
  { key: 'delivery_policy', label: __('Delivery policy') },
  { key: 'payment_policy', label: __('Payment policy') },
]

watch(() => store.values, (v) => { if (v) form.value = reactive(Object.fromEntries(FIELDS.map((k) => [k, v[k] ?? (k === 'selling_price_list' ? null : '')]))) })
onMounted(() => session.isAdmin && store.load())

const save = () => store.save({ ...form.value })
function toggleKill() {
  const turningOn = !store.values.kill_switch
  const ask = turningOn ? __('Stop the AI for all customers now?') : __('Turn the AI back on?')
  if (window.confirm(ask)) store.save({ kill_switch: turningOn ? 1 : 0 })
}
</script>
