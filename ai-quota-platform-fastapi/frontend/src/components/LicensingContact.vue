<template>
  <div class="licensing-contact">
    <p>{{ t('licensing.lifecycle.contact') }}</p>
    <a :href="`https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/?lang=${locale.startsWith('en') ? 'en' : 'zh'}`"
      target="_blank" rel="noopener noreferrer">{{ t('licensing.lifecycle.contactAction') }}</a>
    <p>{{ t('licensing.lifecycle.contactPrivacy') }}</p>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
const { t, locale } = useI18n()
</script>
