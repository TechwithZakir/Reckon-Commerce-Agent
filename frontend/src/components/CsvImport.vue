<template>
  <section class="rounded-lg border border-outline-gray-1 bg-surface-white p-4" data-test="import">
    <h2 class="font-medium text-ink-gray-9">{{ __('Import products from a CSV file') }}</h2>
    <p class="mt-1 text-xs text-ink-gray-6">
      {{ __('Columns: item_code, item_name, price (required); aliases, item_group, uom, description (optional). Separate aliases with | or ;') }}
    </p>
    <input type="file" accept=".csv,text/csv" class="mt-3 block w-full text-sm" data-test="file" @change="pick" />
    <textarea
      v-model="csv"
      rows="5"
      class="mt-2 w-full rounded border border-outline-gray-2 p-2 font-mono text-xs"
      data-test="csv"
      :placeholder="__('or paste the CSV here')"
    />
    <div class="mt-2 flex flex-wrap gap-2">
      <Button data-test="check" :disabled="busy || !csv.trim()" @click="$emit('check', csv)">{{ __('Check only') }}</Button>
      <Button variant="solid" data-test="commit" :disabled="busy || !csv.trim()" @click="$emit('commit', csv)">{{ __('Import') }}</Button>
    </div>
    <div v-if="report" class="mt-3 text-sm" data-test="report">
      <p class="font-medium text-ink-gray-9" data-test="report-title">
        {{ report.dry_run ? __('Check result (nothing was saved)') : __('Import finished') }}
      </p>
      <p data-test="report-counts">
        {{ __('{0} new, {1} updated, {2} rejected', [report.created, report.updated, report.rejected]) }}
      </p>
      <ul v-if="report.problems?.length" class="mt-1 list-disc pl-5 text-red-700" data-test="problems">
        <li v-for="p in report.problems" :key="p.row + p.problem">{{ __('Row {0}: {1}', [p.row, p.problem]) }}</li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { Button } from 'frappe-ui'

defineProps({ report: Object, busy: Boolean })
defineEmits(['check', 'commit'])
const csv = ref('')

async function pick(event) {
  const file = event.target.files?.[0]
  if (file) csv.value = await file.text()
}
</script>
