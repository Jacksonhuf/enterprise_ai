import { createRouter, createWebHistory } from "vue-router";
import { legacyTarget } from "./auth";
import { useSession } from "./stores/session";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: () => import("./views/LoginView.vue"), meta: { public: true } },
    { path: "/auth/oidc/complete", component: () => import("./views/AuthCallbackView.vue"), meta: { public: true } },
    {
      path: "/",
      component: () => import("./views/ShellView.vue"),
      children: [
        { path: "", component: () => import("./views/HomeView.vue") },
        { path: "assets", component: () => import("./views/AssetBrowseView.vue") },
        { path: "assets/ontology", component: () => import("./views/OntologyListView.vue") },
        { path: "assets/ontology/import", component: () => import("./views/OntologyImportView.vue"), meta: { build: true } },
        { path: "assets/ontology/models/:domain/:model/:version", component: () => import("./views/OntologyModelView.vue") },
        { path: "assets/ontology/:id", component: () => import("./views/OntologyModelView.vue") },
        { path: "assets/ontology/:id/edit", component: () => import("./views/OntologyModelView.vue") },
        { path: "assets/:kind", component: () => import("./views/AssetKindView.vue") },
        { path: "assets/:kind/new", component: () => import("./views/AssetEditView.vue"), meta: { build: true } },
        { path: "assets/:kind/:id", component: () => import("./views/AssetDetailView.vue") },
        { path: "assets/:kind/:id/edit", component: () => import("./views/AssetEditView.vue") },
        { path: "data/sources", component: () => import("./views/DataView.vue") },
        { path: "data/mappings", component: () => import("./views/DataView.vue") },
        { path: "data/sources/new", component: () => import("./views/DataEditView.vue"), meta: { build: true } },
        { path: "data/mappings/new", component: () => import("./views/DataEditView.vue"), meta: { build: true } },
        { path: "data/sources/:id", component: () => import("./views/DataDetailView.vue") },
        { path: "data/mappings/:id", component: () => import("./views/DataDetailView.vue") },
        { path: "data/sources/:id/edit", component: () => import("./views/DataEditView.vue") },
        { path: "data/mappings/:id/edit", component: () => import("./views/DataEditView.vue") },
        { path: "data/sources/:id/docs", component: () => import("./views/DocumentListView.vue") },
        { path: "data/sources/:id/docs/new", component: () => import("./views/DocumentEditView.vue") },
        { path: "data/sources/:id/docs/:docId", component: () => import("./views/DocumentEditView.vue") },
        { path: "dev/:section", component: () => import("./views/PendingView.vue"), meta: { build: true } },
        { path: "recent", component: () => import("./views/RecentView.vue") },
        { path: "chat/:appId/:sessionId", component: () => import("./views/ChatView.vue") },
        { path: "settings", component: () => import("./views/SettingsView.vue") },
      ],
    },
    { path: "/:pathMatch(.*)*", redirect: (to) => legacyTarget(to.path) },
  ],
});

router.beforeEach(async (to) => {
  if (to.meta.public) return true;
  const session = useSession();
  if (!session.user) {
    try {
      await session.loadUser();
    } catch {
      return { path: "/login", query: { next: to.fullPath } };
    }
  }
  if (to.meta.build && !session.build) return { path: "/" };
  return true;
});
