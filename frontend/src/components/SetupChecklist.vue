<template>
  <section v-if="status && status.done < status.total" class="rounded-lg border border-amber-200 bg-amber-50 p-4" data-test="setup">
    <h2 class="font-medium text-ink-gray-9">{{ __('Finish setting up ({0} of {1} done)', [status.done, status.total]) }}</h2>
    <p class="mt-1 text-xs text-ink-gray-6">{{ __('Your Reckon contact completes these with you before the first customer messages.') }}</p>
    <ul class="mt-3 space-y-1 text-sm">
      <li v-for="i in status.items" :key="i.key" :data-test="'setup-' + i.key" :data-done="i.done">
        <span :class="i.done ? 'text-green-700' : 'text-amber-800'">{{ i.done ? '✓' : '○' }}</span>
        {{ label(i.key) }}
        <span v-if="!i.done && i.key === 'policies' && i.detail" class="text-xs text-ink-gray-6">
          ({{ missingPolicies(i.detail) }})
        </span>
      </li>
    </ul>
  </section>
</template>

<script setup>
defineProps({ status: Object })

function label(key) {
  const labels = {
    whatsapp_connected: __('WhatsApp number connected'),
    webhook_subscribed: __('Messages from customers reach us'),
    products_loaded: __('Products loaded'),
    price_list: __('Selling price list chosen'),
    policies: __('Return, delivery and payment policies written'),
    owner_phone: __('Your phone number saved'),
    budget: __('Daily AI budget set'),
    queue_worker: __('Background worker running'),
  }
  return labels[key] || key
}

function missingPolicies(detail) {
  const names = {
    return_policy: __('return'),
    delivery_policy: __('delivery'),
    payment_policy: __('payment'),
  }
  return detail.split(',').map((f) => names[f] || f).join(', ')
}
</script>
