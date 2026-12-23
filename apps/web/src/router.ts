import { createRouter, createWebHistory } from "vue-router";

import { useAuthStore } from "./store/auth";
import ApprovalsView from "./views/ApprovalsView.vue";
import EvaluationsView from "./views/EvaluationsView.vue";
import KnowledgeView from "./views/KnowledgeView.vue";
import LoginView from "./views/LoginView.vue";
import OverviewView from "./views/OverviewView.vue";
import RunsView from "./views/RunsView.vue";
import WorkspaceView from "./views/WorkspaceView.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", name: "login", component: LoginView },
    { path: "/", name: "overview", component: OverviewView },
    { path: "/workspace", name: "workspace", component: WorkspaceView },
    { path: "/runs", name: "runs", component: RunsView },
    { path: "/approvals", name: "approvals", component: ApprovalsView },
    { path: "/knowledge", name: "knowledge", component: KnowledgeView },
    { path: "/evaluations", name: "evaluations", component: EvaluationsView },
  ],
});

// The page that was opened without a session. It stays in memory, so that a
// link cannot choose where the user goes after signing in.
let requestedPage = "";

/** The page to show after signing in. */
export function takeRequestedPage(): string {
  const page = requestedPage || "/";
  requestedPage = "";
  return page;
}

router.beforeEach((to) => {
  const auth = useAuthStore();
  if (!auth.isAuthenticated && to.name !== "login") {
    requestedPage = to.fullPath;
    return { name: "login" };
  }
  if (auth.isAuthenticated && to.name === "login") {
    return { name: "overview" };
  }
  return true;
});
