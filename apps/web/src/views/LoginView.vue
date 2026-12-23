<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError, login } from "../api/client";
import { takeRequestedPage } from "../router";
import { useAuthStore } from "../store/auth";

const router = useRouter();
const auth = useAuthStore();
const userId = ref("analyst-ist");
const password = ref("");
const error = ref("");

async function submit() {
  error.value = "";
  try {
    const session = await login(userId.value, password.value);
    auth.setSession(session.access_token, session.user_id, session.role, session.regions);
    void router.push(takeRequestedPage());
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Login failed";
  }
}
</script>

<template>
  <section
    class="card"
    style="max-width: 420px; margin: 48px auto"
  >
    <h1>Sign in</h1>
    <p>Seeded demo users only (no public signup). Tokens stay in memory.</p>
    <div
      v-if="error"
      role="alert"
      class="alert"
    >
      {{ error }}
    </div>
    <form @submit.prevent="submit">
      <label for="user">User</label>
      <input
        id="user"
        v-model="userId"
        autocomplete="username"
      >
      <label for="password">Password</label>
      <input
        id="password"
        v-model="password"
        type="password"
        autocomplete="current-password"
      >
      <p>
        <button type="submit">
          Sign in
        </button>
      </p>
    </form>
  </section>
</template>
