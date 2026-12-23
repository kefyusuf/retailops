<script setup lang="ts">
// Codes such as SKU-1042 must not break at the hyphen in large headings.
defineProps<{ text: string }>();
</script>

<template>
  <template
    v-for="(word, index) in text.split(' ')"
    :key="index"
  >
    {{ index ? " " : "" }}<span class="nowrap">{{ word }}</span>
  </template>
</template>
