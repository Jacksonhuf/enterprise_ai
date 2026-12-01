<template>
  <section :aria-busy="loading">
    <header class="page-header governance-header">
      <div>
        <span class="governance-eyebrow">企业治理</span>
        <h1>{{ pageTitle }}</h1>
        <p class="muted">{{ pageDescription }}</p>
      </div>
      <t-button
        v-if="section === 'grants'"
        theme="primary"
        @click="openGrant"
        :disabled="grantMutation.saving || grantMutation.blocked || (hasGrantTarget && !canOpenTargetGrant)"
        >新增授权</t-button
      ><t-button v-else :loading="loading" :disabled="loading" @click="load">刷新</t-button>
    </header>
    <template v-if="section === 'grants' && hasGrantTarget">
      <t-alert
        v-if="grantTarget"
        :theme="canOpenTargetGrant ? 'info' : 'warning'"
        :message="runtimeGrant
          ? canOpenTargetGrant ? '运行授权：' + grantTarget.draft.basic.name : '当前发布没有可在此配置运行授权的资源。'
          : '授权应用：' + grantTarget.draft.basic.name"
      >
        <template #operation>
          <router-link :to="{ path: '/build/apps/' + encodeURIComponent(grantTarget.app_id) }">返回应用详情</router-link>
        </template>
      </t-alert>
      <t-alert v-else-if="appsError" theme="error" :message="appsError">
        <template #operation><t-button variant="text" @click="loadApps">重新加载应用选项</t-button></template>
      </t-alert>
      <t-alert v-else-if="appsLoading" theme="info" message="正在核对授权应用。" />
      <t-alert v-else theme="warning" message="当前应用未发布或不可管理，无法从此入口新增授权。" />
    </template>
    <t-alert v-if="section === 'grants' && grantMutation.error && !grantVisible && !grantMutation.visible" theme="error" :message="grantMutation.error" /><t-button v-if="section === 'grants' && grantMutation.blocked && !grantVisible && !grantMutation.visible"  :loading="reloadingGrant" @click="reloadGrantState">重新加载授权列表</t-button>
    <t-alert v-if="exceptionChange.error && !exceptionChange.visible" theme="error" :message="exceptionChange.error" />
    <t-button v-if="exceptionChange.blocked && !exceptionChange.visible" :loading="reloadingException" @click="reloadExceptionState">重新加载异常列表</t-button>
    <t-alert v-if="section === 'settings'" theme="info" message="这里展示当前企业已保存的公告；尚未提供面向所有用户的公告分发。"><template #operation><router-link to="/settings/public">编辑公共配置</router-link></template></t-alert>
    <t-alert v-if="error" theme="error" :message="error" /><accessible-tabs
      v-if="isAccess"
      class="governance-tabs"
      label="身份与权限分区"
      panel-id="governance-content-panel"
      :value="section"
      @change="changeTab"
      ><t-tab-panel
        v-for="(label, key) in accessTabs"
        :key="key"
        :value="key"
        :label="label" /></accessible-tabs
    ><accessible-tabs v-if="isOperations" class="governance-tabs" label="平台运营分区" panel-id="governance-content-panel" :value="section" @change="changeTab"
      ><t-tab-panel
        v-for="(label, key) in operationTabs"
        :key="key"
        :value="key"
        :label="label"
    /></accessible-tabs><div id="governance-content-panel" class="governance-content-panel">
    <div class="list-toolbar governance-toolbar">
      <t-input
        v-model="query"
        :aria-label="`搜索${pageTitle}`"
        placeholder="搜索请求编号、用户标识、应用或资源"
        clearable
      /><span class="sync-pill">{{
        data.sampled_at ? formatDateTime(data.sampled_at, preferences.timezone) : ""
      }}</span>
    </div>
    <div v-if="paged" class="list-toolbar governance-filters governance-filter-panel">
      <t-select v-if="section === 'audit'" v-model="outcomeFilter" :options="outcomeOptions" aria-label="按审计结果筛选" placeholder="审计结果" />
      <t-select v-if="section === 'exceptions' || section === 'grants'" v-model="statusFilter" :options="statusOptions" aria-label="按处理状态筛选" placeholder="处理状态" />
      <t-select v-if="section === 'usage'" v-model="unitFilter" :options="unitOptions" aria-label="按用量单位筛选" placeholder="用量单位" />
      <span v-if="section !== 'grants'" class="meta">筛选时区：{{ browserTimeZone() }}（浏览器）</span>
      <t-date-range-picker v-if="section !== 'grants'" v-model="timeRange" aria-label="按时间范围筛选" enable-time-picker clearable value-type="time-stamp" />
      <t-button variant="text" :disabled="!hasActiveFilters" @click="clearFilters">清空筛选</t-button>
      <span class="meta">已加载 {{ collection.items.length }} 条 · 按接收顺序排列</span>
    </div>
    <t-alert v-if="paged && collection.error" theme="error" :message="collection.error" />
    <t-button v-if="paged && collection.error" variant="text" :loading="loading" :disabled="loading" @click="load">重新加载列表</t-button>
    <t-loading :loading="loading"
      ><div v-if="dataSection === 'status'" class="status-grid">
        <EmptyState
          v-if="!loading && !error && !(data.modules || []).length"
          class="full-width"
          title="当前没有服务状态记录"
          description="仅展示实际接收到的服务状态，不用固定状态填充空视图。"
        />
        <article
          v-for="(m, i) in data.modules || []"
          :key="m.module"
          class="status-card"
        >
          <div class="card-top">
            <div class="status-title">
              <span class="status-indicator" :class="m.status === 'UP' ? 'up' : 'warning'" aria-hidden="true"></span>
              <h2>{{ moduleName(m.module) }}</h2>
            </div>
            <span
              class="badge"
              :class="m.status === 'UP' ? 'success' : 'warning'"
              >{{ statusName(m.status) }}</span
            >
          </div>
          <p class="muted">{{ m.summary }}</p>
        </article>
        <t-alert
          v-if="(data.modules || []).length"
          class="full-width"
          theme="warning"
          message="当前是验证适配器状态；原文档解析服务未启用，不能据此判断生产服务可用。"
        />
      </div>
      <template v-else-if="filtered.length"
        ><div class="governance-table-scroll" role="region" tabindex="0" :aria-label="pageTitle + '列表，可左右滚动'" @keydown="scrollGovernanceTable"><table class="data-table governance-table" :aria-label="pageTitle + '列表'">
          <thead>
            <tr>
              <th v-for="c in columns" :key="c.key" scope="col">{{ c.label }}</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, i) in filtered"
              :key="row.id || row.grant_id || row.event_id || i"
            >
              <td v-for="c in columns" :key="c.key">
                <span
                  v-if="c.key === 'active'"
                  class="badge"
                  :class="row.active ? 'success' : ''"
                  >{{ row.active ? "有效" : "已撤销" }}</span><template
                  v-else-if="c.key === 'status' || c.key === 'outcome'"
                  ><span class="badge" :class="resultTone(row[c.key])">{{ display(row[c.key], c.key) }}</span></template
                ><template v-else>{{ display(row[c.key], c.key) }}</template>
              </td>
              <td class="table-actions">
                <t-button variant="text" @click="selected = row">详情</t-button
                ><t-button v-if="section === 'exceptions' && auditTraceLocation(row.request_id)" variant="text" @click="showRequestAudit(row.request_id)">关联审计</t-button><t-button
                  v-if="section === 'grants' && row.active"
                  variant="text"
                  theme="danger"
                  @click="confirmRevoke(row)"
                  >撤销</t-button
                ><t-button
                  v-for="action in exceptionActions(row)"
                  :key="action.status"
                  variant="text"
                  :disabled="exceptionChange.saving || exceptionChange.blocked" @click="transitionException(row, action)"
                  >{{ action.label }}</t-button
                >
              </td>
            </tr>
          </tbody>
        </table></div></template
      ><EmptyState
        v-else-if="!loading && !collection.error && !error"
        :title="
          section === 'exceptions'
            ? '当前没有已记录异常'
            : section === 'usage'
              ? '当前尚无用量事件'
              : '没有匹配记录'
        "
        description="仅展示实际接收到的记录，不用固定统计填充空状态。"
        ><t-button
          v-if="hasActiveFilters"
          variant="outline"
          @click="clearFilters"
          >清除筛选条件</t-button
        ></EmptyState
      ></t-loading
    >
    <div v-if="paged && collection.nextCursor !== null" class="governance-pagination">
      <t-button :loading="loading" @click="collection.next()">加载更多记录</t-button>
    </div><t-alert
      v-if="section === 'grants'"
      class="spaced"
      theme="info"
      message="用户的应用使用权、应用的服务调用权和实际数据范围分别检查。管理角色不自动授予全部数据。"
    /></div><accessible-drawer
      :visible="!!selected"
      :label="section === 'audit' ? '审计事件详情' : '对象详情'"
      :header="section === 'audit' ? '审计事件详情' : '对象详情'"
      size="640px"
      :footer="false"
      role="dialog"
      aria-modal="true"
      :aria-label="section === 'audit' ? '审计事件详情' : '对象详情'"
      :close-on-esc-keydown="true"
      @close="selected = null"
      ><div v-if="selected" class="detail-list">
        <div v-for="c in columns" :key="c.key">
          <span>{{ c.label }}</span><strong>{{
            display(selected[c.key], c.key)
          }}</strong>
        </div>
        <div v-if="selected.request_id">
          <span>请求编号</span><code>{{ selected.request_id }}</code>
          <t-button v-if="section === 'exceptions' && auditTraceLocation(selected.request_id)" variant="text" @click="showRequestAudit(selected.request_id)">查看关联审计</t-button>
        </div>
        <div v-if="selected.code">
          <span>错误类型</span><strong>{{ selected.code }}</strong>
        </div>
        <div v-if="selected.route">
          <span>接口</span><code>{{ selected.route }}</code>
        </div>
        <div v-if="selected.execution_id">
          <span>执行关联</span><code>{{ selected.execution_id }}</code>
        </div>
      </div>
      <t-alert
        theme="info"
        message="关键审计记录与业务执行证据分别管理，不能据此读取完整原始业务结果。" /></accessible-drawer
    ><accessible-drawer
       :visible="grantVisible"
       label="新增资源授权"
      :close-btn="!grantMutation.saving" :close-on-overlay-click="false" :close-on-esc-keydown="!grantMutation.saving" @close="closeGrant" @cancel="closeGrant"
      :cancel-btn="{content:'取消',disabled:grantMutation.saving}"
      header="新增资源授权"
      size="640px"
      role="dialog"
      aria-modal="true"
      aria-label="新增资源授权"
      :confirm-btn="{ content: grantMutation.visible ? '确认授权' : '审阅授权', loading: grantMutation.saving, disabled: appsLoading || directoryLoading || !!appsError || !!directoryError || !grant.subject_id || !grant.resource_id || grantMutation.blocked }"
      @confirm="saveGrant"
      ><section class="drawer-intro">
        <span>资源授权</span>
        <h2>选择主体、资源与数据范围</h2>
        <p>授权创建前会先展示内容审阅；管理角色不会自动获得全部数据范围。</p>
      </section>
      <t-alert v-if="appsError" theme="error" :message="appsError" />
      <t-button v-if="appsError" variant="text" @click="loadApps">重新加载应用选项</t-button>
      <t-alert v-if="directoryError" theme="error" :message="directoryError" />
      <t-button v-if="directoryError" variant="text" @click="loadDirectorySubjects">重新加载身份目录</t-button>
      <t-loading :loading="appsLoading || directoryLoading"><t-form class="grant-form" label-align="top" :disabled="grantMutation.visible || grantMutation.saving || grantMutation.blocked"
        ><t-form-item label="主体类型"
          ><t-select
            v-model="grant.subject_type"
            :disabled="runtimeGrant"
            :options="grantSubjectTypes"
            @change="resetGrant" /></t-form-item
        ><t-form-item label="授权主体"
          ><t-select
            v-model="grant.subject_id"
            :disabled="runtimeGrant"
            filterable
            :options="subjectOptions" /></t-form-item
        ><t-form-item label="资源类型"
          ><t-select
            v-model="grant.resource_type"
            :disabled="!!grantTarget && !runtimeGrant"
            :options="grantResourceTypes"
            @change="resetResource" /></t-form-item
        ><t-form-item label="资源"
          ><t-select
            v-model="grant.resource_id"
            :disabled="!!grantTarget && !runtimeGrant"
            filterable
            :options="resourceOptions"
            @change="resetAction" /></t-form-item
        ><t-form-item label="允许操作"
          ><t-select
            v-model="grant.action"
            :options="grantActions" /></t-form-item
        ><t-form-item label="数据范围"
          ><t-select
            v-model="grant.scope"
            :options="[
              { label: '华东渠道 · 验证范围', value: 'east' },
            ]" /></t-form-item></t-form></t-loading
      ><t-alert
        theme="info"
        message="当前验证集只支持显式列出的主体、资源和操作；不接受任意范围表达式。"
    />
      <section v-if="grantMutation.visible && grantMutation.kind === 'CREATE'" class="grant-review">
        <h2>授权内容审阅</h2>
        <div class="detail-list"><div v-for="row in grantMutation.rows" :key="row.label"><span>{{ row.label }}</span><strong>{{ row.value }}</strong></div></div>
        <t-button v-if="!grantMutation.blocked" variant="text" :disabled="grantMutation.saving" @click="grantMutation.close()">返回修改</t-button>
      </section>
      <t-alert v-if="grantMutation.error" class="spaced" theme="error" :message="grantMutation.error" />
      <t-button v-if="grantMutation.blocked" class="spaced"  :loading="reloadingGrant" @click="reloadGrantState">重新加载授权列表</t-button>
    </accessible-drawer>
    <accessible-dialog :visible="grantMutation.visible && grantMutation.kind === 'REVOKE'" label="撤销授权" header="撤销授权" :footer="false"
      :close-btn="!grantMutation.saving" :close-on-overlay-click="false" :close-on-esc-keydown="!grantMutation.saving" @close="grantMutation.close()">
      <div class="detail-list"><div v-for="row in grantMutation.rows" :key="row.label"><span>{{ row.label }}</span><strong>{{ row.value }}</strong></div></div>
      <p>只撤销本条授权。若仍有其他有效授权，访问可能继续允许。</p>
      <t-alert v-if="grantMutation.error" class="spaced" theme="error" :message="grantMutation.error" />
      <t-button v-if="grantMutation.blocked"  :loading="reloadingGrant" @click="reloadGrantState">重新加载授权列表</t-button>
      <t-button v-else theme="danger" :loading="grantMutation.saving" @click="commitGrantMutation">确认撤销</t-button>
      <t-button variant="text" :disabled="grantMutation.saving" @click="grantMutation.close()">取消</t-button>
    </accessible-dialog>
    <accessible-dialog :visible="exceptionChange.visible" label="更新异常状态" header="更新异常状态" :footer="false"
      :close-btn="!exceptionChange.saving" :close-on-overlay-click="false" :close-on-esc-keydown="!exceptionChange.saving" @close="exceptionChange.close()">
      <section class="drawer-intro compact">
        <span>异常处理</span>
        <h2>更新记录状态</h2>
        <p>只更新治理记录，不会重试或重新执行已失败的业务请求。</p>
      </section>
      <div v-if="exceptionChange.record" class="exception-review detail-list">
        <div><span>异常</span><strong>{{ exceptionChange.record.name }}</strong></div>
        <div><span>当前状态</span><strong>{{ display(exceptionChange.record.status) }}</strong></div>
        <div><span>目标状态</span><strong>{{ display(exceptionChange.targetStatus) }}</strong></div>
        <div><span>记录版本</span><code>{{ exceptionChange.record.revision }}</code></div>
        <div><span>关联请求</span><code>{{ exceptionChange.record.request_id || "未提供" }}</code></div>
      </div>
      <p>状态处理仅更新记录，不会重试业务执行。</p>
      <t-alert v-if="exceptionChange.error" class="spaced" theme="error" :message="exceptionChange.error" />
      <t-button v-if="exceptionChange.blocked" :loading="reloadingException" @click="reloadExceptionState">重新加载异常列表</t-button>
      <t-button v-else theme="primary" :loading="exceptionChange.saving" :disabled="!exceptionChange.canConfirm" @click="commitExceptionTransition">确认更新</t-button>
      <t-button variant="text" :disabled="exceptionChange.saving" @click="exceptionChange.close()">取消</t-button>
    </accessible-dialog>
  </section>
</template>
<script setup lang="ts">
import { formatDateTime, browserTimeZone } from "../dateTime";
import { useCognaraAuth } from "../stores/auth";
const preferences = useCognaraAuth();
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { DateRangePicker as TDateRangePicker } from "tdesign-vue-next/es/date-picker";
import { Form as TForm } from "tdesign-vue-next/es/form";
import { FormItem as TFormItem } from "tdesign-vue-next/es/form";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import { ref, computed, reactive, watch, onMounted, onBeforeUnmount, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import { MessagePlugin } from "tdesign-vue-next/es/message";
import { api, prefix, formatAPIError } from "../api";
import {ExceptionTransition,exceptionTransitions} from "../exceptionTransition";
import {auditRequestId,auditTraceLocation} from "../auditTrace";
import {GrantMutation,type GrantInput,type GrantReviewRow} from "../grantMutation";
import { PagedCollection } from "../pagedCollection";
import {
  governanceDataSection,
  governanceOperationSection,
  governanceParams,
  pagedGovernance,
  shouldClearGovernanceData,
} from "../governanceFilters";
import { loadApplicationOptions } from "../applicationOptions";
import type { Application } from "../types";
import {
  buildGrantSubjectOptions,
  normalizeDirectorySubjects,
  resolveDirectorySubjectLabel,
  type DirectorySubjectRow,
} from "../governanceSubjects";
import { RequestGeneration } from "../requestGeneration";
import { DebouncedRunner } from "../debouncedRunner";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import AccessibleDialog from "../components/AccessibleDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
const route = useRoute(),
  router = useRouter(),
  staticLoading = ref(true),
  error = ref(""),
  data = ref<any>({ items: [] }),
  query = ref(route.path.endsWith("/audit") ? auditRequestId(route.query.request_id) : ""),
  statusFilter = ref(""), outcomeFilter = ref(""), unitFilter = ref(""),
  timeRange = ref<(string|number|Date)[]>([]),
  selected = ref<any>(null),
  grantVisible = ref(false),
  apps = ref<Application[]>([]),
  appsLoading = ref(false),
  appsError = ref(""),
  directoryUsers = ref<DirectorySubjectRow[]>([]),
  directoryGroups = ref<DirectorySubjectRow[]>([]),
  directoryLoading = ref(false),
  directoryError = ref(""),
  grant = ref({
    subject_type: "GROUP",
    subject_id: "",
    resource_type: "APPLICATION",
    resource_id: "",
    action: "application.use",
    scope: "east",
  });
const runtimeGrant = computed(() => route.query.grant === "runtime");
const hasGrantTarget = computed(() => route.query.app_id !== undefined || route.query.grant !== undefined);
const grantTarget = computed(() => {
  const id = route.query.app_id;
  return typeof id === "string" && (route.query.grant === undefined || runtimeGrant.value)
    ? apps.value.find(app => app.app_id === id && app.current_release_id)
    : undefined;
});
const supportedGrantServices = [{ label: "补货缺口分析", value: "replenishment-gap" }];
const supportedGrantAssets = [
  { label: "物料原始缺口", value: "chip-gap-metric" },
  { label: "渠道库存管理制度", value: "inventory-policy" },
];
const applicationGrantResourceTypes = [
  { label: "认知服务", value: "SERVICE" },
  { label: "认知资产", value: "ASSET" },
];
const runtimeGrantOptions = computed(() => {
  const app = grantTarget.value;
  const refs = app?.releases.find(release => release.release_id === app.current_release_id)?.config_snapshot.capability_refs;
  return {
    SERVICE: refs?.tool_names.includes("cognitive_call_service")
      ? supportedGrantServices.filter(option => refs.service_refs.some(ref => ref.service_id === option.value))
      : [],
    ASSET: supportedGrantAssets.filter(option => option.value === "chip-gap-metric" &&
      refs?.asset_refs.some(ref => ref.asset_id === option.value)),
  };
});
const runtimeGrantResourceTypes = computed(() => applicationGrantResourceTypes.filter(
  option => runtimeGrantOptions.value[option.value as "ASSET" | "SERVICE"].length > 0,
));
const canOpenTargetGrant = computed(() =>
  !!grantTarget.value && (!runtimeGrant.value || runtimeGrantResourceTypes.value.length > 0),
);
const grantSubjectTypes = computed(() => runtimeGrant.value ? [{ label: "应用身份", value: "APPLICATION" }] : [
  { label: "用户组", value: "GROUP" },
  { label: "用户", value: "USER" },
  ...(!grantTarget.value ? [{ label: "应用身份", value: "APPLICATION" }] : []),
]);
const grantResourceTypes = computed(() => {
  if (runtimeGrant.value) return runtimeGrantResourceTypes.value;
  return grant.value.subject_type === "APPLICATION"
    ? applicationGrantResourceTypes
    : [{ label: "应用", value: "APPLICATION" }];
});
const grantMutation=reactive(new GrantMutation({
 create:body=>api(prefix+"/governance/grants",{method:"POST",body:JSON.stringify(body),signal:AbortSignal.timeout(15000)}),
 revoke:id=>api(prefix+"/governance/grants/"+encodeURIComponent(id),{method:"DELETE",signal:AbortSignal.timeout(15000)})
}));
const exceptionChange=reactive(new ExceptionTransition((id,body)=>api(prefix+"/governance/exceptions/"+encodeURIComponent(id)+"/status",{method:"POST",body:JSON.stringify(body),signal:AbortSignal.timeout(15000)})));
const reloadingException=ref(false);
const reloadingGrant=ref(false);
const pageController=new AbortController();
const staticRequests=new RequestGeneration();
const filterQueued=ref(false);
let pageActive=true,appsGeneration=0,directoryGeneration=0,auditNavigation=0;
const accessTabs = {
    users: "企业用户",
    groups: "用户组",
    clients: "应用与Agent身份",
    roles: "角色与权限",
    grants: "资源授权",
  },
  operationTabs = {
    services: "服务状态",
    exceptions: "异常管理",
    usage: "基础用量",
    settings: "公共配置",
  };
const isAccess = computed(() => route.path.endsWith("/access")),
  isOperations = computed(() => route.path.endsWith("/operations")),
  section = computed(() =>
    route.path.endsWith("/audit")
      ? "audit"
      : isAccess.value
        ? String(route.query.tab || "users")
        : governanceOperationSection(route.query.tab),
  ),
  dataSection = computed(() =>
    governanceDataSection(section.value),
  );
const pageTitle = computed(() =>
    isAccess.value
      ? "身份与权限"
      : isOperations.value
        ? "平台运行与运营"
        : "审计与追溯",
  ),
  pageDescription = computed(() =>
    isAccess.value
      ? "维护身份关系、允许操作与资源数据范围。"
      : isOperations.value
        ? "查看真实采样状态、异常记录和基础用量。"
        : "按真实用户、应用身份和执行关联核对关键事件。",
  );
const columnMap: Record<string, { key: string; label: string }[]> = {
  users: [
    { key: "name", label: "用户" },
    { key: "source", label: "身份来源" },
    { key: "group", label: "成员范围" },
    { key: "status", label: "状态" },
  ],
  groups: [
    { key: "name", label: "用户组" },
    { key: "members", label: "成员数" },
    { key: "source", label: "身份来源" },
    { key: "status", label: "状态" },
  ],
  clients: [
    { key: "name", label: "主体名称" },
    { key: "type", label: "类型" },
    { key: "owner", label: "责任归属" },
    { key: "status", label: "状态" },
  ],
  roles: [
    { key: "name", label: "角色" },
    { key: "operations", label: "允许操作" },
    { key: "scope", label: "适用范围" },
  ],
  grants: [
    { key: "subject_id", label: "授权主体" },
    { key: "resource_id", label: "目标资源" },
    { key: "action", label: "允许操作" },
    { key: "scope", label: "数据范围" },
    { key: "active", label: "状态" },
  ],
  audit: [
    { key: "occurred_at", label: "发生时间" },
    { key: "actor_user_id", label: "真实用户" },
    { key: "action", label: "操作" },
    { key: "outcome", label: "结果" },
  ],
  exceptions: [
    { key: "name", label: "异常" },
    { key: "module", label: "功能" },
    { key: "request_id", label: "关联请求" },
    { key: "status", label: "状态" },
  ],
  usage: [
    { key: "capability", label: "能力" },
    { key: "count", label: "数量" },
    { key: "unit", label: "单位" },
    { key: "occurred_at", label: "记录时间" },
  ],
  settings: [
    { key: "name", label: "公共设置" },
    { key: "value", label: "当前值" },
  ],
};
const paged = computed(() => pagedGovernance(section.value));
const collection = reactive(new PagedCollection<any>(async (encoded, cursor) => {
  const filters = JSON.parse(encoded);
  const response = await api(prefix + "/governance/" + dataSection.value + "?" + governanceParams(dataSection.value, filters, cursor), {
    signal: pageController.signal,
  });
  return response;
}, row => row.event_id || row.grant_id || row.id));
const filterDebounce=new DebouncedRunner(220,()=>{
  filterQueued.value=false;
  if(pageActive)void load();
});
onBeforeUnmount(()=>{
  pageActive=false;
  grantVisible.value=false;
  selected.value=null;
  filterDebounce.cancel();
  filterQueued.value=false;
  appsGeneration++;
  directoryGeneration++;
  auditNavigation++;
  staticRequests.dispose();
  pageController.abort();
  collection.invalidate();
  grantMutation.invalidate();
  exceptionChange.invalidate();
});
const loading = computed(() => paged.value ? collection.loading || filterQueued.value : staticLoading.value);
const filterKey = computed(() => JSON.stringify({query:query.value,status:statusFilter.value,outcome:outcomeFilter.value,unit:unitFilter.value,range:timeRange.value}));
const hasActiveFilters = computed(() =>
  Boolean(
    query.value.trim() ||
    statusFilter.value ||
    outcomeFilter.value ||
    unitFilter.value ||
    timeRange.value.length
  )
);
const outcomeOptions = [{label:"全部结果",value:""},...Object.entries({success:"成功",accepted:"已接受",denied:"拒绝",failed:"失败",partial:"部分完成",canceled:"已取消"}).map(([value,label])=>({value,label}))];
const unitOptions = [{label:"全部单位",value:""}, {label:"调用次数",value:"CALL"}, {label:"词元",value:"TOKEN"}, {label:"毫秒",value:"MILLISECOND"}];
const statusOptions = computed(() => [{label:"全部状态",value:""}, ...Object.entries(section.value === "grants" ? {ACTIVE:"有效",REVOKED:"已撤销"} : {OPEN:"待处理",ACKNOWLEDGED:"已确认",RESOLVED:"已解决"}).map(([value,label])=>({value,label}))]);
function clearFilters(){
  if(!hasActiveFilters.value)return;
  query.value="";statusFilter.value="";outcomeFilter.value="";unitFilter.value="";timeRange.value=[];
  announcePolite("治理筛选条件已清除");
}
watch(filterKey, () => {
  if (!paged.value) return;
  filterQueued.value=true;
  filterDebounce.schedule();
});
watch(section, async (next, previous) => {
  if (!pageActive || next === previous) return;
  grantVisible.value = false;
  grantMutation.dismissForNavigation();
  exceptionChange.close();
  filterDebounce.cancel();
  filterQueued.value = false;
  staticRequests.invalidate();
  staticLoading.value = false;
  data.value = { items: [] };
  collection.invalidate();
  collection.error = "";
  collection.items = [];
  collection.nextCursor = null;
  error.value = "";
  selected.value = null;
  query.value = route.path.endsWith("/audit") ? auditRequestId(route.query.request_id) : "";
  statusFilter.value = "";
  outcomeFilter.value = "";
  unitFilter.value = "";
  timeRange.value = [];
  await load();
  if (pageActive && isAccess.value && !apps.value.length && !appsLoading.value) {
    await loadApps();
  }
  if (pageActive && isAccess.value && !directoryUsers.value.length && !directoryGroups.value.length && !directoryLoading.value) {
    await loadDirectorySubjects();
  }
});
watch(() => collection.error, value => {if(value)selected.value=null;});
watch(
  () => [error.value, collection.error, appsError.value, directoryError.value, grantMutation.error, exceptionChange.error],
  values => {
    const message = values.find(value => typeof value === "string" && value.trim());
    if (message) announceAssertive(message);
  },
);
const columns = computed(() => columnMap[section.value] || []),
  filtered = computed(() =>
    paged.value ? collection.items : (data.value.items || []).filter((x: any) =>
      JSON.stringify(x).includes(query.value),
    ),
  );
const labels: Record<string, string> = {
  "channel-replenishment": "渠道补货助手",
  "replenishment-gap": "补货缺口分析",
  "chip-gap-metric": "物料原始缺口",
  "inventory-policy": "渠道库存管理制度",
  east: "华东渠道",
  "application.use": "使用应用",
  "service.invoke": "调用服务",
  "execution.invoke": "执行正式指标",
  "asset.context.read": "读取资产上下文",
  OPEN: "待处理",
  ACKNOWLEDGED: "已确认",
  RESOLVED: "已解决",
  success: "成功",
  accepted: "已接受",
  denied: "拒绝",
  failed: "失败",
  partial: "部分完成",
  canceled: "已取消",
  CALL: "次",
  TOKEN: "词元",
  MILLISECOND: "毫秒",
};
function display(v: any, key = "") {
  if (section.value === "settings" && key === "value") return v == null ? "—" : String(v);
  if (key === "occurred_at") return formatDateTime(v, preferences.timezone);
  if (v == null) return "—";
  const raw = String(v);
  return (
    apps.value.find(a=>a.app_id===raw)?.draft.basic.name ||
    resolveDirectorySubjectLabel(raw, directoryUsers.value, directoryGroups.value) ||
    labels[raw] ||
    raw
  );
}
function scrollGovernanceTable(event: KeyboardEvent) {
  const region = event.currentTarget as HTMLElement | null;
  if (!region || region.scrollWidth <= region.clientWidth) return;
  const page = Math.max(96, Math.round(region.clientWidth * 0.7));
  const next = event.key === "ArrowRight"
    ? Math.min(region.scrollWidth - region.clientWidth, region.scrollLeft + page)
    : event.key === "ArrowLeft"
      ? Math.max(0, region.scrollLeft - page)
      : event.key === "Home"
        ? 0
        : event.key === "End"
          ? region.scrollWidth - region.clientWidth
          : null;
  if (next === null) return;
  event.preventDefault();
  region.scrollLeft = next;
}
function actionLabel(v: string) {
  return labels[v] || v;
}
function statusName(v: string) {
  return (
    (
      {
        UP: "可用",
        DOWN: "不可用",
        UNKNOWN: "未知",
        DEGRADED: "降级",
      } as Record<string, string>
    )[v] || v
  );
}
function resultTone(v:string){
  if(["success","UP","ACTIVE","RESOLVED","accepted"].includes(v))return "success";
  if(["OPEN","UNKNOWN","DEGRADED","ACKNOWLEDGED","partial"].includes(v))return "warning";
  if(["denied","failed","DOWN","canceled"].includes(v))return "danger";
  return "";
}
function moduleName(v: string) {
  return (
    (
      {
        A: "认知资产",
        B: "业务语义",
        C: "数据资源",
        D: "认知执行",
        E: "认知服务",
      } as Record<string, string>
    )[v] || v
  );
}
function changeTab(v: any) {
  router.push({ path: route.path, query: { tab: String(v) } });
}
onMounted(async () => {
  await load();
  if (pageActive && isAccess.value) {
    await Promise.all([loadApps(), loadDirectorySubjects()]);
  }
});
function syncGrantDefaults() {
  if (hasGrantTarget.value) return;
  if (!subjectOptions.value.some((opt) => opt.value === grant.value.subject_id)) {
    grant.value.subject_id = subjectOptions.value[0]?.value || "";
  }
  if (!resourceOptions.value.some((opt) => opt.value === grant.value.resource_id)) {
    grant.value.resource_id = resourceOptions.value[0]?.value || "";
    resetAction();
  }
}
async function loadDirectorySubjects() {
  if (directoryLoading.value) return;
  const generation = ++directoryGeneration;
  directoryLoading.value = true;
  directoryError.value = "";
  try {
    const [usersRes, groupsRes] = await Promise.all([
      api(prefix + "/governance/users", { signal: pageController.signal }),
      api(prefix + "/governance/groups", { signal: pageController.signal }),
    ]);
    if (generation !== directoryGeneration) return;
    directoryUsers.value = normalizeDirectorySubjects(usersRes?.items);
    directoryGroups.value = normalizeDirectorySubjects(groupsRes?.items);
    syncGrantDefaults();
  } catch (e) {
    if (generation === directoryGeneration) {
      directoryUsers.value = [];
      directoryGroups.value = [];
      directoryError.value = formatAPIError(e);
    }
  } finally {
    if (generation === directoryGeneration) directoryLoading.value = false;
  }
}
async function loadApps() {
  if (appsLoading.value) return;
  const generation=++appsGeneration;
  appsLoading.value = true; appsError.value = ""; apps.value = [];
  try {
    const loaded = await loadApplicationOptions(cursor => {
      const params = new URLSearchParams({ purpose: "MANAGE", limit: "100" });
      if (cursor !== null) params.set("cursor", cursor);
      return api(prefix + "/apps?" + params, { signal: pageController.signal });
    });
    if(generation===appsGeneration){
      apps.value=loaded;
      syncGrantDefaults();
    }
  } catch (e) { if(generation===appsGeneration)appsError.value = formatAPIError(e); }
  finally { if(generation===appsGeneration)appsLoading.value = false; }
}
async function load() {
  filterDebounce.cancel();
  filterQueued.value=false;
  selected.value = null;
  error.value = "";
  if (paged.value) { await collection.reset(filterKey.value); return; }
  const request=staticRequests.begin();
  if(request===null)return;
  staticLoading.value = true;
  try {
    const loaded=await api(prefix + "/governance/" + dataSection.value,{signal:pageController.signal});
    if(staticRequests.isCurrent(request))data.value=loaded;
  }
  catch (e) {
    if(!pageController.signal.aborted&&staticRequests.isCurrent(request)){
      if(shouldClearGovernanceData(e))data.value = { items: [] };
      error.value = formatAPIError(e);
    }
  }
  finally { if(staticRequests.isCurrent(request))staticLoading.value = false; }
}
const subjectOptions = computed(() =>
  buildGrantSubjectOptions(
    grant.value.subject_type,
    apps.value,
    directoryUsers.value,
    directoryGroups.value,
  ),
);
const resourceOptions = computed(() =>
  grant.value.resource_type === "APPLICATION"
    ? apps.value.map((a) => ({ label: a.draft.basic.name, value: a.app_id }))
    : grant.value.resource_type === "SERVICE"
      ? runtimeGrant.value ? runtimeGrantOptions.value.SERVICE : supportedGrantServices
      : runtimeGrant.value ? runtimeGrantOptions.value.ASSET : supportedGrantAssets,
);
function exceptionActions(row:any){return section.value==="exceptions"?exceptionTransitions(row.status):[]}
function transitionException(row:any,action:{label:string;status:string}){exceptionChange.open(row,action.status)}
async function commitExceptionTransition(){
 const updated=await exceptionChange.confirm();if(!updated||!pageActive)return;
 await load();if(pageActive){
   const message="异常状态已更新，未重试业务执行";
   MessagePlugin.success(message);
   announcePolite(message);
 }
}
async function reloadExceptionState(){
 if(exceptionChange.saving||reloadingException.value)return;
 reloadingException.value=true;
 try{
  await load();if(!pageActive||section.value!=="exceptions"||error.value||collection.error||collection.loading)return;
  exceptionChange.blocked=false;exceptionChange.close();
 }finally{reloadingException.value=false}
}
async function showRequestAudit(value:unknown){
 const location=auditTraceLocation(value);if(!location||exceptionChange.saving)return;
 const generation=++auditNavigation;
 selected.value=null;
 await nextTick();
 await new Promise<void>(resolve=>requestAnimationFrame(()=>resolve()));
 if(pageActive&&generation===auditNavigation)await router.push(location);
}
function resetGrant() {
  grant.value.subject_id = hasGrantTarget.value ? "" : subjectOptions.value[0]?.value || "";
  grant.value.resource_type =
    grant.value.subject_type === "APPLICATION" ? "SERVICE" : "APPLICATION";
  resetResource();
}
function resetResource() {
  grant.value.resource_id = runtimeGrant.value ? "" : grant.value.resource_type === "APPLICATION" && grantTarget.value
    ? grantTarget.value.app_id
    : resourceOptions.value[0]?.value || "";
  resetAction();
}
const grantActions = computed(() =>
  !runtimeGrant.value && grant.value.resource_type === "ASSET" &&
  grant.value.resource_id === "chip-gap-metric"
    ? [
        { label: "读取资产上下文", value: "asset.context.read" },
        { label: "执行正式指标", value: "execution.invoke" },
      ]
    : [{ label: actionLabel(grant.value.action), value: grant.value.action }],
);
function resetAction() {
  grant.value.action =
    grant.value.resource_type === "APPLICATION"
      ? "application.use"
      : grant.value.resource_type === "SERVICE"
        ? "service.invoke"
        : runtimeGrant.value || grant.value.resource_id === "chip-gap-metric"
          ? "execution.invoke"
          : "asset.context.read";
}
function grantReview(input:GrantInput):GrantReviewRow[]{
 return [
  {label:"主体类型",value:({GROUP:"用户组",USER:"用户",APPLICATION:"应用身份"} as Record<string,string>)[input.subject_type] || input.subject_type},
  {label:"授权主体",value:display(input.subject_id)+" · "+input.subject_id},
  {label:"目标资源",value:display(input.resource_id)+" · "+input.resource_id},
  {label:"允许操作",value:display(input.action)},
  {label:"数据范围",value:display(input.scope)}
 ];
}
function openGrant(){
 if(grantMutation.saving||grantMutation.blocked||(hasGrantTarget.value&&!canOpenTargetGrant.value))return;
 grantMutation.close();
 if(grantTarget.value && runtimeGrant.value){
   grant.value.subject_type="APPLICATION";
   grant.value.subject_id=grantTarget.value.app_id;
   grant.value.resource_type=runtimeGrantResourceTypes.value[0].value;
   resetResource();
 }else if(grantTarget.value){
   grant.value.subject_type="GROUP";
   resetGrant();
 }else{
   syncGrantDefaults();
 }
 grantVisible.value=true;
 if(!directoryLoading.value && (directoryError.value || (!directoryUsers.value.length && !directoryGroups.value.length))) void loadDirectorySubjects();
}
function closeGrant(){if(grantMutation.saving)return;grantVisible.value=false;grantMutation.close()}
async function saveGrant(){
 if(appsLoading.value||directoryLoading.value||appsError.value||directoryError.value||!grant.value.subject_id||!grant.value.resource_id||grantMutation.saving||grantMutation.blocked)return;
 if(grantMutation.visible&&grantMutation.kind==="CREATE"){await commitGrantMutation();return}
 grantMutation.openCreate(grant.value,grantReview(grant.value));
}
async function commitGrantMutation(){
 const kind=grantMutation.kind,result=await grantMutation.confirm();if(!result||!pageActive)return;
 if(kind==="CREATE")grantVisible.value=false;
 if(section.value==="grants")await load();
 if(pageActive){
   const message=kind==="CREATE"?"授权已生效；相同有效授权不会重复创建":"本条授权已撤销";
   MessagePlugin.success(message);
   announcePolite(message);
 }
}
async function reloadGrantState(){
 if(section.value!=="grants"||grantMutation.saving||reloadingGrant.value)return;
 reloadingGrant.value=true;
 try{
  await load();if(!pageActive||section.value!=="grants"||error.value||collection.error||collection.loading||staticLoading.value&& !paged.value)return;
  grantMutation.blocked=false;grantMutation.close();grantVisible.value=false;
 }finally{reloadingGrant.value=false}
}
function confirmRevoke(row:any){grantMutation.openRevoke(row,grantReview(row))}
</script>

<style scoped>
.governance-header { align-items:flex-start; }
.governance-eyebrow {
  display:block;
  margin-bottom:5px;
  color:#68758b;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.governance-tabs { margin-top:20px; }
.governance-toolbar {
  padding:10px 12px;
  border:1px solid #e3e8f1;
  border-radius:11px;
  background:#fff;
  box-shadow:0 6px 18px rgba(31,50,92,.03);
}
.governance-toolbar :deep(.t-input__wrap) {
  max-width:520px;
  flex:1;
}
.sync-pill {
  padding:4px 9px;
  border-radius:999px;
  background:#f3f5f8;
  color:#6d7788;
  font-size:11px;
  white-space:nowrap;
}
.governance-filter-panel {
  margin-top:12px;
  padding:14px;
  border:1px solid #e5e9f1;
  border-radius:11px;
  background:#fafbfe;
}
.governance-table tbody tr {
  transition:background .15s ease;
}
.governance-table tbody tr:hover {
  background:#f9faff;
}
.governance-table-scroll {
  width:100%;
  overflow-x:auto;
  overscroll-behavior-inline:contain;
}
.governance-table-scroll .governance-table {
  display:table;
  min-width:720px;
  overflow:visible;
}
.badge.danger {
  background:#fff1f0;
  color:#b42318;
}
.status-title { display:flex; align-items:center; gap:8px; }
.status-title h2 { margin:0; }
.status-indicator {
  width:8px;
  height:8px;
  flex:0 0 8px;
  border-radius:50%;
  background:#98a2b3;
}
.status-indicator.up {
  background:#22a06b;
  box-shadow:0 0 0 4px rgba(34,160,107,.10);
}
.status-indicator.warning {
  background:#d89019;
  box-shadow:0 0 0 4px rgba(216,144,25,.10);
}
.status-grid .status-card {
  border-color:#e3e8f1;
  border-radius:12px;
  box-shadow:0 7px 22px rgba(31,50,92,.035);
}
.governance-pagination {
  display:flex;
  justify-content:center;
  margin-top:18px;
}
.drawer-intro {
  margin-bottom:16px;
  padding:17px 18px;
  border:1px solid #e1e7f6;
  border-radius:12px;
  background:linear-gradient(135deg,#f5f8ff,#fbfcff);
}
.drawer-intro span {
  color:#68758b;
  font-size:10px;
  font-weight:700;
  letter-spacing:.07em;
  text-transform:uppercase;
}
.drawer-intro h2 { margin:4px 0 5px; font-size:17px; }
.drawer-intro p { margin:0; color:#68758b; font-size:12px; line-height:1.6; }
.drawer-intro.compact { padding:14px 16px; }
.grant-review { margin-top: 20px; }
.exception-review code { overflow-wrap: anywhere; }
.grant-review strong { overflow-wrap: anywhere; }
.governance-filters { flex-wrap: wrap; }
.governance-filters :deep(.t-select__wrap) { width: 180px; }
@media (max-width:720px) {
  .governance-toolbar { align-items:flex-start; flex-direction:column; }
  .governance-toolbar :deep(.t-input__wrap) { max-width:none; width:100%; }
  .governance-filter-panel { align-items:stretch; }
  .governance-filters :deep(.t-select__wrap) { width:100%; }
  .governance-filters :deep(.t-date-range-picker) { width:100%; }
}
</style>
