<script setup lang="ts">
import { statusLabel } from "../lib/run";

defineProps<{ status: string }>();
</script>

<template>
  <span :class="['pill', statusLabel(status).tone]">{{ statusLabel(status).text }}</span>
</template>
