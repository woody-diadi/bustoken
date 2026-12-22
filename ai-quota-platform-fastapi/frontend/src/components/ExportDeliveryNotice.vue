<template>
  <el-alert :type="severity" :title="t('common.delivery.' + status)" show-icon @close="emit('close')">
    <span>{{ t('common.delivery.job', { id: jobId }) }}</span>
    <el-button v-if="!complete" size="small" link :loading="loading" @click="refresh">
      {{ t('common.delivery.refresh') }}
    </el-button>
  </el-alert>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from '../composables/useI18n.js'
import request from '../utils/request'

const props = defineProps({ jobId: { type: String, required: true } })
const emit = defineEmits(['close'])
const { t } = useI18n()
const status = ref('queued')
const loading = ref(false)
const controller = new AbortController()
const complete = computed(() => ['accepted', 'failed', 'unconfirmed'].includes(status.value))
const severity = computed(() => {
  if (status.value === 'accepted') return 'success'
  if (status.value === 'failed') return 'error'
  return status.value === 'unconfirmed' ? 'warning' : 'info'
})

async function refresh() {
  if (loading.value) return
  loading.value = true
  try {
    const result = await request.get(`/export-jobs/${encodeURIComponent(props.jobId)}`, { signal: controller.signal })
    if (!controller.signal.aborted && result.data?.job_id === props.jobId) status.value = result.data.status
  } catch {
    if (!controller.signal.aborted) status.value = 'unavailable'
  } finally {
    loading.value = false
  }
}

onBeforeUnmount(() => controller.abort())
</script>
