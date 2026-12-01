const defaultTitle = "Cognara · 企业认知平台";

const settingsTitles: Record<string, string> = {
  profile: "个人资料",
  general: "通用偏好",
  public: "公共配置",
  models: "模型配置",
  "model-catalog": "模型目录",
  tenant: "企业设置",
  system: "系统设置",
  "api-keys": "API密钥",
  credentials: "凭据管理",
  mcp: "MCP工具",
  skills: "技能管理",
  websearch: "网页搜索",
  storage: "对象存储",
  vectorstore: "向量存储",
  queues: "任务队列",
};

export function pageDocumentTitle(path: string): string {
  const clean = path.length > 1 ? path.replace(/\/+$/, "") : path;
  if (clean === "/login") return "登录 · Cognara";
  if (/^\/apps\/[^/]+\/chat\/[^/]+$/.test(clean)) return "应用会话 · Cognara";
  if (/^\/build\/apps\/[^/]+\/edit$/.test(clean)) return "应用配置 · Cognara";
  if (/^\/build\/apps\/[^/]+$/.test(clean)) return "应用详情 · Cognara";
  if (clean.startsWith("/assets/ontology-models/") && clean.includes("/versions/"))
    return "本体模型版本 · Cognara";
  const settings = clean.match(/^\/settings\/([^/]+)$/);
  if (settings) return `${settingsTitles[settings[1]] || "设置"} · Cognara`;
  const titles: Record<string, string> = {
    "/apps": "应用 · Cognara",
    "/build/apps": "认知应用管理 · Cognara",
    "/assets/ontology-models": "本体模型 · Cognara",
    "/assets/ontology-models/import": "导入本体模型 · Cognara",
    "/assets": "认知资产目录 · Cognara",
    "/services": "认知服务 · Cognara",
    "/governance/access": "身份与权限 · Cognara",
    "/governance/audit": "审计与追溯 · Cognara",
    "/governance/operations": "平台运行与运营 · Cognara",
    "/forbidden": "无访问权限 · Cognara",
  };
  return titles[clean] || defaultTitle;
}
