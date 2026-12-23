<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { theme, toggleTheme } from "./lib/theme";
import { useAuthStore } from "./store/auth";

const auth = useAuthStore();
const router = useRouter();

const content = ref<HTMLElement | null>(null);

function focusContent() {
  content.value?.focus();
}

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
      <a
        class="skip-link"
        href="#content"
        @click.prevent="focusContent"
      >Skip to content</a>
      <div class="topbar-inner">
        <strong>RetailOps AI</strong>
        <nav aria-label="Main">
          <RouterLink to="/">Overview</RouterLink>
          <RouterLink to="/workspace">Workspace</RouterLink>
          <RouterLink to="/runs">Runs</RouterLink>
          <RouterLink to="/approvals">Approvals</RouterLink>
          <RouterLink to="/knowledge">Knowledge</RouterLink>
          <RouterLink to="/evaluations">Evaluations</RouterLink>
        </nav>
        <div class="topbar-actions">
          <span class="user-chip">{{ auth.userId }} ({{ [auth.role, ...auth.regions].join(", ") }})</span>
          <button
            type="button"
            @click="toggleTheme"
          >
            {{ theme === "dark" ? "Light theme" : "Dark theme" }}
          </button>
          <button
            type="button"
            @click="logout"
          >
            Logout
          </button>
        </div>
      </div>
    </header>
    <main
      id="content"
      ref="content"
      tabindex="-1"
    >
      <RouterView />
    </main>
  </div>
</template>
