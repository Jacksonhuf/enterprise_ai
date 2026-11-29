# R03 TDesign生命周期离线门禁（2026-11-29）

## 范围与依据

前端`scripts-tdesign-lifecycle.test.mjs`此前无条件读取
`node_modules/tdesign-vue-next/es/radio/group.mjs`。当前干净工作树未安装前端依赖，
因此测试在读取阶段直接失败，无法验证已有RadioGroup卸载保护补丁。

本批只恢复无需安装依赖的补丁专项门禁，不改变补丁转换逻辑、页面组件或视觉行为。

## 实现

- 安装真实`tdesign-vue-next`时，继续优先读取实际1.19.2源码。
- 无`node_modules`时，使用与补丁三个源码锚点一致的最小本地夹具。
- 保留卸载/断连、几何动画、隐藏fallback清理和版本/源码漂移边界验证。
- 补丁仍对未知TDesign版本和源码锚点变化fail-fast。

## 验证

```powershell
node --test frontend/scripts-tdesign-lifecycle.test.mjs
```

结果：

```text
4 tests
4 passed
0 failed
```

连续3轮退出码均为0；`node --check`对补丁模块和测试文件通过；
`git diff --check`通过；269个改动/未跟踪文件秘密模式扫描0命中。

## 边界

- 当前环境未安装`node_modules`，因此本轮使用夹具路径，未验证已安装真实包源码。
- 未运行Vue类型检查、Vite构建、TDesign实际浏览器渲染或R18截图回归。
- 其他抽屉/Tab/后退/快速导航生命周期路径仍按R02/R18继续验收。
