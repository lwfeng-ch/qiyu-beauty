<script setup lang="ts">
defineProps<{ as?: string }>()
</script>

<template>
  <component :is="as || 'section'" class="qiyu-page-shell">
    <slot />
  </component>
</template>
