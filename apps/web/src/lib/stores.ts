import { onMounted, ref, type Ref } from "vue";

import { listStores } from "../api/client";
import type { StoreNames } from "./run";

/** Store names for display. Screens show the store ids until, or unless, the names arrive. */
export function useStoreNames(): Ref<StoreNames> {
  const names = ref<StoreNames>({});
  onMounted(async () => {
    try {
      names.value = Object.fromEntries((await listStores()).map((s) => [s.store_id, s.name]));
    } catch {
      // The ERP is unavailable; the ids are enough to continue.
    }
  });
  return names;
}
