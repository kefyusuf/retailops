import { defineStore } from "pinia";

interface AuthState {
  token: string;
  userId: string;
  role: string;
  regions: string[];
}

export const useAuthStore = defineStore("auth", {
  state: (): AuthState => ({ token: "", userId: "", role: "", regions: [] }),
  getters: {
    isAuthenticated: (state) => state.token.length > 0,
    isManager: (state) => state.role === "manager",
    isAdmin: (state) => state.role === "admin",
  },
  actions: {
    setSession(token: string, userId: string, role: string, regions: string[]) {
      this.token = token;
      this.userId = userId;
      this.role = role;
      this.regions = regions;
    },
    clear() {
      this.token = "";
      this.userId = "";
      this.role = "";
      this.regions = [];
    },
    hasRegion(region: string): boolean {
      return this.role === "admin" || this.regions.includes(region);
    },
  },
});
