<script setup lang="ts">
import { computed } from "vue";

import type { StoreStock } from "../api/client";
import { formatDays } from "../lib/ratio";
import { formatDate, storeName, type StoreNames } from "../lib/run";

const props = defineProps<{
  source: StoreStock;
  target: StoreStock;
  sourceId: string;
  targetId: string;
  quantity: number;
  salesUntil: string;
  names: StoreNames;
}>();

// Above this number single marks are too thin to see, so the bars are solid.
const MAX_MARKS = 150;

/** Both stores share one scale, so that the bars can be compared. */
const scale = computed(() =>
  Math.max(
    1,
    ...[props.source, props.target].flatMap((s) => [s.units_now, s.units_after, s.sold_in_window]),
  ),
);
const showMarks = computed(() => scale.value <= MAX_MARKS);
const percent = (units: number) => `${Math.round((units / scale.value) * 10000) / 100}%`;

function days(value: string | null, stock: StoreStock): string {
  if (stock.sold_in_window === 0) return " (no sales)";
  const text = formatDays(value);
  return text ? ` (${text})` : "";
}

function bar(units: number) {
  return { width: percent(units), "--count": units };
}

const rows = computed(() => {
  const target = storeName(props.targetId, props.names);
  const source = storeName(props.sourceId, props.names);
  return [
    {
      id: props.targetId,
      name: target,
      stock: props.target,
      kept: props.target.units_now,
      keptClass: "low",
      label: `${target} has ${props.target.units_now} units. The transfer adds ${props.quantity}.`,
    },
    {
      id: props.sourceId,
      name: source,
      stock: props.source,
      kept: props.source.units_after,
      keptClass: "",
      label: `${source} has ${props.source.units_now} units. The transfer takes ${props.quantity} and leaves ${props.source.units_after}.`,
    },
  ];
});
</script>

<template>
  <div class="shelves">
    <div
      v-for="row in rows"
      :key="row.id"
    >
      <div class="shelf-text">
        <div class="shelf-name">
          <strong>{{ row.name }}</strong>
          <span
            v-if="row.name !== row.id"
            class="muted"
          >{{ ` ${row.id}` }}</span>
        </div>
        <div>{{ row.stock.units_now }} units{{ days(row.stock.days_now, row.stock) }} <span class="muted">now</span></div>
        <div>{{ row.stock.units_after }}{{ days(row.stock.days_after, row.stock) }} <span class="muted">after the move</span></div>
      </div>
      <div
        :class="['shelf', { marks: showMarks }]"
        role="img"
        :aria-label="row.label"
      >
        <div
          :class="['units', row.keptClass]"
          :style="bar(row.kept)"
        />
        <div
          class="units moved"
          :style="bar(quantity)"
        />
        <div
          v-if="row.stock.sold_in_window"
          class="week"
          :style="{ left: percent(row.stock.sold_in_window) }"
        />
      </div>
    </div>
    <p class="muted small">
      {{ showMarks ? "Each mark is one unit. The short blue marks" : "The short blue bars" }}
      are the {{ quantity }} units to move. The dashed line is 7 days of sales, up to {{ formatDate(salesUntil) }}.
    </p>
  </div>
</template>
