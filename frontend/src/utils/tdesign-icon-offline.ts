/**
 * 阻断 tdesign-icons-vue-next 对外网 CDN 的 iconfont 请求。
 *
 * 来源：Tencent/WeKnora main@c3786353b79b0541ebd5c37b40b6fbd905053ef6
 *
 * tdesign-icons-vue-next 的 Icon / IconFont 组件在挂载时会通过
 * `checkScriptAndLoad` / `checkLinkAndLoad` 注入指向
 * `https://tdesign.gtimg.com/icon/<version>/fonts/index.(js|css)` 的节点。
 * 无外网部署下请求失败后图标无法渲染。
 *
 * 在 Vue app 挂载前插入符合 TDesign 匹配规则的占位节点，使去重检查命中，
 * 同时使用非标准 type/rel 保证浏览器不发起网络请求。SVG sprite 由
 * index.html 从 `/tdesign-icons/0.4.1/fonts/index.js` 本地预加载。
 */

const SVG_SCRIPT_CLASS = "t-svg-js-stylesheet--unique-class";
const ICONFONT_LINK_CLASS = "t-iconfont-stylesheet--unique-class";

const BLOCKED_ICON_VERSIONS = ["0.4.0", "0.4.1", "0.4.2", "0.4.3", "0.4.4"];

const BLOCKED_SCRIPT_URLS = BLOCKED_ICON_VERSIONS.map(
  (version) => `https://tdesign.gtimg.com/icon/${version}/fonts/index.js`,
);

const BLOCKED_LINK_URLS = BLOCKED_ICON_VERSIONS.map(
  (version) => `https://tdesign.gtimg.com/icon/${version}/fonts/index.css`,
);

let installed = false;

export function installTDesignIconOfflineGuard(): void {
  if (installed || typeof document === "undefined") return;
  installed = true;

  const body = document.body;
  if (!body) {
    document.addEventListener(
      "DOMContentLoaded",
      () => installTDesignIconOfflineGuard(),
      { once: true },
    );
    installed = false;
    return;
  }

  BLOCKED_SCRIPT_URLS.forEach((src) => {
    const exists = document.querySelector(
      `script.${SVG_SCRIPT_CLASS}[src="${src}"]`,
    );
    if (exists) return;
    const stub = document.createElement("script");
    stub.setAttribute("class", SVG_SCRIPT_CLASS);
    stub.setAttribute("src", src);
    stub.setAttribute("type", "text/no-load");
    stub.setAttribute("data-weknora-blocked-cdn", "tdesign-icons");
    body.appendChild(stub);
  });

  BLOCKED_LINK_URLS.forEach((href) => {
    const exists = document.querySelector(
      `link.${ICONFONT_LINK_CLASS}[href="${href}"]`,
    );
    if (exists) return;
    const stub = document.createElement("link");
    stub.setAttribute("class", ICONFONT_LINK_CLASS);
    stub.setAttribute("href", href);
    stub.setAttribute("rel", "preload-blocked");
    stub.setAttribute("data-weknora-blocked-cdn", "tdesign-icons");
    document.head.appendChild(stub);
  });
}
