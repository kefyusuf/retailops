<script setup lang="ts">
import { useRouter } from "vue-router";

import { useAuthStore } from "./store/auth";

const auth = useAuthStore();
const router = useRouter();

function logout() {
  auth.clear();
  void router.push({ name: "login" });
}
</script>

<template>
  <div class="shell">
    <header
      v-if="auth.isAuthenticated"
      class="topbar"
    >
      <strong>RetailOps AI</strong>
      <nav>
        <RouterLink to="/">Overview</RouterLink>
        <RouterLink to="/workspace">Workspace</RouterLink>
        <RouterLink to="/runs">Runs</RouterLink>
        <RouterLink to="/approvals">Approvals</RouterLink>
        <RouterLink to="/knowledge">Knowledge</RouterLink>
        <RouterLink to="/evaluations">Evaluations</RouterLink>
      </nav>
      <span class="user-chip">{{ auth.userId }} · {{ auth.role }} · {{ auth.regions.join(",") }}</span>
      <button
        type="button"
        @click="logout"
      >
        Logout
      </button>
    </header>
    <main>
      <RouterView />
    </main>
  </div>
</template>
