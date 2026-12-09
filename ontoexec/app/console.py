"""D/E 控制台：把每一步摊开给人看。

不是产品前端（那是 HFJ 的域），是**验收工具**：
  校验逐项 → 执行步骤 → 证据全文 → 原始数据核对 → 重放比对

访问：http://127.0.0.1:8033/console
"""
from __future__ import annotations

PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>OntoExec · 验收台</title>
<style>
  :root{
    --bg:#0b1220; --panel:#111c2c; --panel2:#16243a; --line:#1e3049;
    --ink:#e8eef7; --ink2:#b9c8db; --muted:#7d90a8; --dim:#5b6d84;
    --ok:#4dd0b1; --bad:#e6857a; --warn:#e6b45a; --blue:#5aa9e6;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font:13.5px/1.7 "PingFang SC","Microsoft YaHei",system-ui,sans-serif}
  header{display:flex;align-items:baseline;gap:14px;padding:18px 26px;border-bottom:1px solid var(--line);
    background:#0d1624;position:sticky;top:0;z-index:10}
  header h1{font-size:17px;margin:0}
  header .sub{color:var(--muted);font-size:12px}
  header .mode{margin-left:auto;font-size:12px;color:var(--muted)}

  /* 统一证据卡片 */
  .evcard{background:#0f1c2b;border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-top:6px}
  .evhead{display:flex;align-items:center;gap:9px;margin-bottom:8px}
  .evhead b{font-size:13.5px}
  .evbadge{font-size:10.5px;padding:2px 8px;border-radius:20px;background:#16324a;color:#8fe6cf}
  .copybtn{margin-left:auto;background:transparent;border:1px solid var(--line);color:var(--muted);
    border-radius:7px;padding:3px 9px;font-size:11.5px;cursor:pointer}
  .copybtn:hover{color:#8fe6cf;border-color:#2a6b5c}
  .evsum{font-size:13px;color:var(--ink2);line-height:1.7;margin-bottom:10px}
  .evgrid{display:grid;grid-template-columns:1.15fr 1fr;gap:6px 20px;font-size:12.4px;
    background:#0b1622;border:1px solid #1a2c40;border-radius:9px;padding:10px 12px}
  .evgrid>div{display:flex;gap:8px;min-width:0}
  .evk{color:var(--muted);flex:none;min-width:64px}
  .evv{color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .evsect{font-size:11px;color:var(--muted);letter-spacing:.05em;margin:12px 0 6px}
  .evtags{display:flex;gap:6px;flex-wrap:wrap}
  .evtag{font-size:11.5px;padding:3px 9px;border-radius:20px;background:#12243a;color:#9fc3d9}
  .evdetail{margin-top:12px}
  .evdetail summary{cursor:pointer;color:var(--muted);font-size:12px}
  .evdetail summary:hover{color:#8fe6cf}
  .evdetail pre{margin-top:6px;max-height:320px;overflow:auto}
  .chainstep{margin-bottom:6px}
  .stepdetail{margin:2px 0 10px 14px}
  /* 左侧栏收起 */
  .shell.collapsed{grid-template-columns:58px minmax(0,1fr)}
  .shell.collapsed .tab{font-size:0;padding:9px 8px;text-align:center}
  .shell.collapsed .tab .t{display:none}
  .shell.collapsed .tab::after{content:"•";font-size:15px}
  .shell.collapsed .g{display:none}
  .navtoggle{background:transparent;border:1px solid var(--line);color:var(--muted);border-radius:7px;
    padding:4px 8px;font-size:12px;cursor:pointer;margin-bottom:8px;width:100%}
  .navtoggle:hover{color:#8fe6cf;border-color:#2a6b5c}
  .seg{display:flex;gap:8px;flex-wrap:wrap}
  .seg .it{padding:7px 14px;border-radius:9px;border:1px solid var(--line);cursor:pointer;
    font-size:12.8px;color:var(--ink2);background:#0e1a28}
  .seg .it.on{background:#16324a;border-color:#2a6b5c;color:#8fe6cf;font-weight:700}
  .seg .it b{font-family:monospace;margin-right:6px}
  .chatcard{display:flex;flex-direction:column;padding:0;overflow:hidden}
  .chathead{display:flex;gap:10px;align-items:center;padding:12px 14px;border-bottom:1px solid var(--line)}
  .avatar{width:30px;height:30px;border-radius:50%;display:flex;align-items:center;justify-content:center;
    font-weight:700;font-size:13px;flex:none}
  .avatar.bot{background:#16324a;color:#8fe6cf}
  .avatar.user{background:#2b4a63;color:#bcd9ff}
  .chatlog{min-height:420px;max-height:calc(100vh - 260px);overflow-y:auto;padding:4px 2px}
  .msg{display:flex;gap:9px;max-width:86%}
  .msg.user{align-self:flex-end;flex-direction:row-reverse}
  .bubble{background:#12243a;border:1px solid var(--line);border-radius:12px;padding:9px 13px;
    font-size:13px;line-height:1.65;white-space:pre-wrap}
  .msg.user .bubble{background:#173b33;border-color:#2a6b5c}
  .chips{display:flex;gap:7px;flex-wrap:wrap;padding:0 14px 10px}
  .chips .c{border:1px dashed var(--line);border-radius:20px;padding:5px 12px;font-size:12px;
    color:var(--ink2);cursor:pointer}
  .chips .c:hover{border-color:#2a6b5c;color:#8fe6cf}
  .chatinput{display:flex;gap:8px;padding:10px 14px 14px;border-top:1px solid var(--line)}
  .chatinput textarea{flex:1;resize:none;min-height:38px;max-height:110px}  .shell{display:grid;grid-template-columns:206px minmax(0,1fr);gap:0;align-items:start}
  .tabs{display:flex;flex-direction:column;gap:2px;padding:16px 10px 16px 16px;
    border-right:1px solid var(--line);min-height:calc(100vh - 60px)}
  .tabs .g{font-size:10.5px;color:var(--muted);letter-spacing:.06em;margin:12px 0 4px;padding-left:8px}
  .tab{padding:8px 10px;border-radius:8px;background:transparent;border:1px solid transparent;
    color:var(--ink2);cursor:pointer;font-size:12.8px;line-height:1.45}
  .tab:hover{background:#12243a}
  .tab.on{background:var(--panel);border-color:var(--line);color:var(--ink);font-weight:700}
  main{padding:16px 26px 60px;min-width:0}
  .view{display:none}
  .view.on{display:block}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
  .col{min-width:0}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:14px}
  .card h3{margin:0 0 10px;font-size:13.5px;color:var(--ink)}
  .card h3 .hint{font-weight:400;font-size:11.5px;color:var(--muted);margin-left:8px}
  label{display:block;font-size:11.5px;color:var(--muted);margin:10px 0 4px}
  select,input,textarea{width:100%;background:#0c1520;border:1px solid var(--line);color:var(--ink);
    border-radius:8px;padding:8px 10px;font-size:12.5px;font-family:Consolas,monospace;outline:0}
  textarea{min-height:96px;resize:vertical;line-height:1.6}
  .btns{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap}
  button{background:#16324a;border:1px solid #24506e;color:#cfe6f5;border-radius:8px;
    padding:8px 15px;font-size:12.5px;cursor:pointer}
  button:hover{background:#1c3f5c}
  button.primary{background:#1b6b5f;border-color:#2a8a78;color:#d8f7ee}
  button.primary:hover{background:#22806f}
  button:disabled{opacity:.45;cursor:default}
  .check{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px solid #16233a;font-size:12.5px}
  .check:last-child{border-bottom:0}
  .check .i{width:18px;font-weight:800}
  .check.ok .i{color:var(--ok)} .check.no .i{color:var(--bad)}
  .check .n{color:var(--ink2);width:120px;flex-shrink:0}
  .check .d{color:var(--muted);flex:1;word-break:break-word}
  .status{display:inline-block;padding:2px 10px;border-radius:20px;font-size:11.5px;font-weight:700}
  .s-SUCCESS{background:#123329;color:var(--ok)} .s-EMPTY{background:#1d2733;color:var(--muted)}
  .s-PARTIAL{background:#332a12;color:var(--warn)} .s-FAILED{background:#331b18;color:var(--bad)}
  table{width:100%;border-collapse:collapse;font-size:12px}
  th,td{text-align:left;padding:6px 9px;border-bottom:1px solid #16233a;white-space:nowrap}
  th{color:var(--dim);font-size:10.5px;font-weight:700}
  td{color:var(--ink2)}
  .scroll{overflow-x:auto;max-height:320px;overflow-y:auto}
  pre{background:#0c1520;border:1px solid var(--line);border-radius:8px;padding:12px;
    overflow:auto;max-height:340px;font-size:11.5px;color:#9fb8cc;margin:0}
  .kv{display:grid;grid-template-columns:110px 1fr;gap:4px 10px;font-size:12.5px}
  .kv .k{color:var(--muted)} .kv .v{color:var(--ink2);word-break:break-all}
  #upFiles .kv{grid-template-columns:minmax(180px,280px) 1fr;gap:2px 12px;
    padding:6px 0;border-bottom:1px solid #16233a}
  #upFiles .kv:last-child{border-bottom:0}
  .mini-btn{background:#0e1a28;border:1px solid var(--line);color:var(--ink2);border-radius:7px;
    padding:5px 10px;font-size:12px;cursor:pointer;margin:0 6px 6px 0}
  .mini-btn:hover{border-color:#2a6b5c;color:#8fe6cf}
  .modebtn{background:#0e1a28;border:1px solid var(--line);color:var(--muted);border-radius:8px;
    padding:8px 14px;font-size:12.5px;cursor:pointer}
  .modebtn.on{background:#16324a;border-color:#2a6b5c;color:#8fe6cf}
  .big{font-size:22px;font-weight:800;color:#8fe6cf;letter-spacing:-.4px;margin:2px 0}\r\n  details summary{cursor:pointer;color:#6b8ba3}\r\n  details summary:hover{color:#8fe6cf}\r\n  .step{display:flex;gap:10px;align-items:center;padding:8px 10px;border:1px solid var(--line);
    border-radius:9px;margin-bottom:7px;background:#0e1a28;cursor:pointer;font-size:12.5px}
  .step:hover{border-color:#2a6b5c}
  .step .idx{width:20px;color:var(--dim);font-family:monospace}
  .step .cap{flex:1;color:var(--ink2)}
  .step .ms{color:var(--muted);font-size:11.5px}
  .mini td{padding:5px 8px;border-bottom:1px solid #16233a;font-size:12px}
  .mini td:first-child{width:92px;color:var(--muted)}
  .step.sel{border-color:#2a6b5c;background:#12241f}
  .tag{display:inline-block;font-size:11px;padding:1px 8px;border-radius:20px;background:#16324a;color:#8fd4e8;margin-right:6px}
  .empty{color:var(--dim);font-size:12.5px}
  .note{color:var(--muted);font-size:11.5px;margin-top:8px;line-height:1.6}
  .warnbox{background:#2a2413;border:1px solid #4a3f1d;border-radius:9px;padding:10px 12px;    color:#e8dcbc;font-size:12px;margin-bottom:12px}

  /* ---- 业务证据链（P0） ---- */
  .chainflow{display:flex;gap:5px;flex-wrap:wrap;margin:2px 0 10px}
  .cfstep{font-size:11.5px;border:1px solid var(--line);border-radius:20px;padding:1px 8px;color:var(--muted);background:var(--panel2)}
  .cfstep.on{color:#bfe3ff;border-color:#2e6c8f;background:#17324a}
  .cfarrow{color:var(--dim);font-size:12px;align-self:center}
  .layer{display:grid;grid-template-columns:24px 1fr;gap:9px;margin-bottom:7px}
  .layer .ln{width:22px;height:22px;border-radius:50%;background:#17324a;border:1px solid #2e6c8f;color:#bfe3ff;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700}
  .layer .lc{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:7px 10px}
  .layer .lt{font-weight:700;font-size:12.8px}
  .layer .lf{font-size:12.3px;color:var(--ink2);margin-top:1px}
  .layer .lw{font-size:11.5px;color:var(--muted);margin-top:2px}
  .layer.concl .lc{border-color:#2f6b52;background:#12291f}
  .verbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:8px;padding-top:8px;border-top:1px solid var(--line);font-size:11.5px;color:var(--muted)}
  .badgeok{color:#8fe6cf;border:1px solid #2a6b5c;background:#123027;border-radius:20px;padding:1px 8px}
  .badgewarn{color:#e6c06a;border:1px solid #6b5a22;background:#2a2413;border-radius:20px;padding:1px 8px}

  /* ---- 关系图谱浮层 ---- */
  .graphoverlay{position:fixed;inset:0;background:#0b1220;z-index:80;display:flex;flex-direction:column}
  .ghead{display:flex;align-items:center;gap:10px;padding:12px 18px;border-bottom:1px solid var(--line);background:#101a24}
  .ghead b{font-size:15px}
  .gbody{flex:1;display:grid;grid-template-columns:1fr 280px;gap:0;overflow:hidden;background:#0b1220}
  .gcanvas{overflow:auto;padding:12px 18px}
  .gdetail{border-left:1px solid var(--line);padding:14px;background:#0f1720;font-size:12.5px;color:var(--ink2);overflow:auto}
  .gnode{cursor:pointer}
  .gnode:hover rect{stroke:#5aa9e6}
  .glegend{display:flex;gap:11px;font-size:11.5px;color:var(--muted);padding:6px 18px;border-top:1px solid var(--line);flex-wrap:wrap}

  .provlane{background:var(--panel2);border:1px solid var(--line);border-left:3px solid #58a6ff;border-radius:10px;padding:9px 12px;margin-bottom:9px}
  .provlane.agent{border-left-color:#f0c674}.provlane.activity{border-left-color:#58a6ff}.provlane.entity{border-left-color:#3fb950}
  .provlane h4{margin:0 0 6px;font-size:12px;color:var(--muted);font-weight:600}
  .provrow{display:flex;gap:8px;flex-wrap:wrap}
  .provblk{background:#16212b;border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:11.5px;min-width:130px}
  .provblk b{display:block;font-size:12px;color:#e8eef4}
  .provblk span{color:var(--muted);font-size:10.5px}

  .declist{max-width:920px;margin:0;padding:14px 32px}
  .decitem{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:8px;cursor:pointer}
  .decitem:hover{border-color:#2f6b8f}
  .decitem .dt{font-weight:700;font-size:13px}
  .decitem .dm{font-size:11.5px;color:var(--muted);margin-top:2px}

  /* ---- 左右独立滚动 ---- */
  #v-chat .grid{height:calc(100vh - 166px);align-items:stretch}
  #v-chat .col{height:100%;min-height:0;overflow-y:auto;padding-right:4px}
  #v-chat .col:first-child{overflow:hidden;padding-right:0}
  #v-chat .chatcard{height:100%;min-height:0}
  #v-chat .chatlog{max-height:none;min-height:0;flex:1}
  .provdetail{margin-top:7px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:#101a24;font-size:11.5px;color:var(--ink2)}
  .provdetail div{margin:2px 0}

  /* ---- 工具调用 / 引用 / 追问 ---- */
  .msg-extras{margin:-6px 0 10px 38px;max-width:520px}
  .toolcard{margin:0;border:1px solid var(--line);border-radius:8px;background:#0f1a24;font-size:11.5px;max-width:520px}
  .toolcard .thead{padding:6px 10px;color:#9fb0c0;cursor:pointer;user-select:none}
  .toolcard .tbody{display:none;padding:2px 10px 8px;border-top:1px solid var(--line)}
  .toolcard.open .tbody{display:block}
  .trow{padding:3px 0;color:#dbe7f2}
  .tstat{display:inline-block;width:14px}
  .tstat.SUCCESS{color:#4dd0b1}.tstat.EMPTY{color:#e6b45a}.tstat.FAILED{color:#e6857a}
  .tsub{color:#6b7d8f;font-size:10.5px}
  .citebar{margin:5px 0 0 0;font-size:11px;color:#6b7d8f}
  .citebar .cite{display:inline-block;margin:0 2px;border:1px solid #2e6c8f;background:#17324a;color:#bfe3ff;border-radius:5px;padding:0 6px;font-size:10.5px;cursor:pointer}
  .followups{margin:6px 0 0 0;display:flex;gap:6px;flex-wrap:wrap}
  .followups .fq{border:1px dashed #2e4f66;color:#9fd0ff;border-radius:14px;padding:2px 9px;font-size:11px;cursor:pointer}
  .layer.flash .lc{border-color:#5aa9e6;box-shadow:0 0 0 1px #5aa9e6 inset}

  .a4panel{max-width:980px;margin:0 auto;padding:14px 18px}
  .a4btns{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
  .a4out{background:#0f1a24;border:1px solid #22303d;border-radius:9px;padding:10px 12px;font-size:11.5px;white-space:pre-wrap;max-height:560px;overflow:auto;color:#dbe7f2}

  .a4sum{display:flex;gap:8px;flex-wrap:wrap;margin:4px 0 10px}
  .a4badge{border-radius:999px;padding:2px 9px;font-size:11px;border:1px solid #2e6c8f;background:#17324a;color:#bfe3ff}
  .a4grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
  .a4item{background:#121f2a;border:1px solid #22303d;border-radius:8px;padding:9px 11px}
  .a4item h5{margin:0 0 4px;font-size:12.5px;color:#e8eef4}
  .a4item p{margin:3px 0;font-size:11.6px;color:#c9d6e2}
  .a4kind{font-size:10.5px;color:#8fb6d8;margin-right:6px}
  .a4warn{color:#e8c26a;font-size:11.5px;margin:6px 0}

  .tracebox{font-size:12px}
  .tblock{border-top:1px solid #22334a;padding:7px 0}
  .tblock:first-child{border-top:0}
  .tblock b{color:#cfe3f2}
  .tstep{display:flex;gap:8px;align-items:center;padding:3px 0;color:#dbe7f2}
  .tstep span{width:18px;height:18px;border-radius:50%;background:#17324a;color:#bfe3ff;text-align:center;line-height:18px;font-size:10px}
  .tstep em{margin-left:auto;color:#7fc9a3;font-style:normal;font-size:11px}
  .decrow{display:block;width:100%;text-align:left;background:#121f2a;border:1px solid #22303d;border-radius:8px;padding:8px 10px;margin:6px 0;cursor:pointer;color:#dbe7f2}
  .decrow:hover{border-color:#2e6c8f}
  .decrow b{display:block;font-size:12px;margin-bottom:3px}
</style>
</head>
<body>
<header>
  <h1>OntoExec</h1>
  <span class="sub">供应链智能助手 · 回答有依据、可复核</span>
  <span class="mode" id="mode">加载中…</span>
  <a class="mode" href="/manual" target="_blank" style="text-decoration:none">手册</a>

</header>

<div class="shell">
<nav class="tabs"><button class="navtoggle" id="navToggle">« 收起</button>
  <div class="g">执行</div>
  <div class="tab on" data-view="task"><span class="t">试一次查询</span></div>
  <div class="tab" data-view="service"><span class="t">按流程计算</span></div>
  <div class="g">业务场景</div>
  <div class="tab" data-view="scenario"><span class="t">业务场景</span></div>
  <div class="tab" data-view="chat"><span class="t">直接提问</span></div>
    <div class="tab" data-view="a4"><span class="t">A4 联调</span></div>
  <div class="g">数据接入</div>
  <div class="tab" data-view="upstream"><span class="t">数据概览</span></div>
  <div class="tab" data-view="assets"><span class="t">资料目录</span></div>
  <div class="g">治理</div>
  <div class="tab" data-view="catalog"><span class="t">指标与规则</span></div>
</nav>

<main>
  <!-- ============ 单次任务 ============ -->
  <section class="view on" id="v-task">
    <div class="grid">
      <div class="col">
        <div class="card">
          <h3>① 想查什么<span class="hint">三项选好就能执行</span></h3>
          <table class="mini" style="margin:0 0 12px">
            <tr><td><b>要做什么</b></td><td>一次只能选一种；选什么决定下面条件怎么写</td></tr>
            <tr><td><b>资产</b></td><td>决定查哪张表 / 哪类语义，必须与能力匹配</td></tr>
            <tr><td><b>具体条件</b></td><td>按"要做什么"自动给模板，一般不用改</td></tr>
          </table>
          <label>要做什么（必填）</label>
          <select id="cap" title="要做什么">
            <option value="RELATIONAL_SEMANTIC_QUERY">查业务数据</option>
            <option value="BASIC_METRIC">算一个数</option>
            <option value="BASIC_RULE">按规则判断</option>
            <option value="GRAPH_QUERY">顺着关系查</option>
            <option value="DOCUMENT_RETRIEVAL">查资料</option>
          </select>
          <label>资产（必填）</label>
          <select id="asset"></select>
          <div class="note" id="assetHint" style="margin-top:4px"></div>
          <label>具体条件（一般不用改）</label>
          <textarea id="payload"></textarea>
          <label>一次最多看几条（可选）</label>
          <input id="limit" value="20">
          <div class="btns">
            <button id="btnValidate">先校验</button>
            <button class="primary" id="btnRun">执行</button>
          </div>
        </div>

        <div class="card">
          <h3>② 先检查一遍<span class="hint">六项都过才往下走</span></h3>
          <div id="checks"><div class="empty">点「先校验」</div></div>
        </div>
        <div class="card">
          <h3>能力目录<span class="hint">10 个指标 + 11 条规则，点一行自动填入</span></h3>
          <div class="note">指标（指标 = 按公式算一个数）</div>
          <div id="capMetrics" class="scroll" style="max-height:260px;margin-top:4px"></div>
          <div class="note" style="margin-top:8px">规则（规则 = 按阈值判真假）</div>
          <div id="capRules" class="scroll" style="max-height:260px;margin-top:4px"></div>
        </div>
      </div>

      <div class="col">
        <div class="card">
          <h3>③ 执行时间线<span class="hint">执行后逐步骤展开，点任一查看输入输出</span></h3>
          <div id="timeline"><div class="empty">点「执行」</div></div>
        </div>
        <div class="card">
          <h3>④ 步骤详情<span class="hint">点上面某一步</span></h3>
          <div id="stepDetail"><div class="empty">—</div></div>
        </div>
      </div>
    </div>

    <div class="card" style="margin-top:2px">
      <h3>⑤ 数据核对<span class="hint">库里原始行（物理列名），用来跟上面结果人工比对</span></h3>
      <div class="warnbox" id="rawWarn" style="display:none">
        原始数据核对接口未启用。启动时设置 <code>DE_DEV=1</code> 即可打开。
      </div>
      <div class="btns" style="margin-top:0">
        <button id="btnRaw">查看原始行</button>
      </div>
      <div id="raw" style="margin-top:10px"></div>
    </div>
  </section>

  <!-- ============ 服务 ============ -->
  <section class="view" id="v-service">
    <div class="grid">
      <div class="col">
        <div class="card">
          <h3>① 选择服务<span class="hint">已发布的服务，含 4 个 ATP 场景</span></h3>
          <select id="svcSel"></select>
          <div id="svcPurpose" class="note" style="margin-top:6px"></div>
          <div class="note" style="margin-top:8px">场景快捷输入（点一下填入）：</div>
          <div class="btns" id="svcPresets" style="margin-top:6px"></div>
          <label>输入（JSON）</label>
          <textarea id="svcInput">{"order_id":"SO1001","plant_id":"PLANT1"}</textarea>
          <div class="btns"><button class="primary" id="btnInvoke">调用</button></div>
        </div>
        <div class="card">
          <h3>② 服务定义<span class="hint">固定步骤，无循环无分支</span></h3>
          <div id="svcDef"><div class="empty">选择服务后显示</div></div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>③ 执行时间线<span class="hint">点某步看它的证据</span></h3>
          <div id="svcRun"><div class="empty">点「调用」</div></div>
        </div>
        <div class="card">
          <h3>④ 依赖图</h3>
          <div id="svcGraph"><div class="empty">—</div></div>
        </div>
        <div class="card">
          <h3>⑤ 这一步的证据<span class="hint">点上面任一步查看</span></h3>
          <div id="svcEvidence"><div class="empty">点时间线里的某一步</div></div>
        </div>
      </div>
    </div>
  </section>

  <!-- ============ 联调 ============ -->
  <section class="view" id="v-upstream">
    <div class="grid">
      <div class="col">
        <div class="card">
          <h3>① 下游交付物<span class="hint">A/B/C 给的文件，逐份带哈希</span></h3>
          <div id="upFiles"><div class="empty">加载中…</div></div>
        </div>
        <div class="card">
          <h3>② 下游规模<span class="hint">他们给了多少，我们用了多少</span></h3>
          <div id="upScale"><div class="empty">加载中…</div></div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>③ 数据表<span class="hint">来自 create-database.sql</span></h3>
          <div id="upTables" class="scroll" style="max-height:420px"><div class="empty">加载中…</div></div>
        </div>
        <div class="card">
          <h3>④ 我们的能力 → 下游资产<span class="hint">对账用，一个能力可能对应多条</span></h3>
          <div id="upRefs"><div class="empty">加载中…</div></div>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>⑤ 最近一次执行的上下游引用<span class="hint">来自证据的 upstream 段</span></h3>
      <div id="upLast"><div class="empty">先在「单次任务」里跑一次</div></div>
    </div>
  </section>

  <!-- ============ 下游资产 ============ -->
  <section class="view" id="v-assets">
    <div class="card" style="margin-top:16px">
      <h3>搜索<span class="hint">类名 / 属性名 / 表名</span></h3>
      <div style="display:flex;gap:8px;align-items:center">
        <input id="assetSearch" placeholder="输入关键字，如 CustomerOrder、order、inventory" style="flex:1">
        <button id="modeFuzzy" class="modebtn on">模糊</button>
        <button id="modeExact" class="modebtn">精确</button>
      </div>
      <div class="note" id="assetHint"></div>
    </div>
    <div class="grid">
      <div class="col">
        <div class="card">
          <h3>本体模型（B1 TTL）<span class="hint">类 → 属性 → 源字段</span></h3>
          <select id="ontClass"></select>
          <div id="ontBody" style="margin-top:10px"><div class="empty">加载中…</div></div>
        </div>
        <div class="card">
          <h3>关系（ObjectProperty）<span class="hint">54 条</span></h3>
          <div id="relBody" class="scroll" style="max-height:360px"></div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>数据表（C1）<span class="hint">点表名看列与行</span></h3>
          <select id="tblSel"></select>
          <div id="tblBody" style="margin-top:10px"><div class="empty">选一张表</div></div>
        </div>
      </div>
    </div>
  </section>

  <!-- ============ 目录 ============ -->
  <section class="view" id="v-catalog">
    <div class="grid">
      <div class="col">
        <div class="card"><h3>服务目录</h3><div id="catSvc"></div></div>
        <div class="card"><h3>发布矩阵</h3><div id="catRel"></div></div>
      </div>
      <div class="col">
        <div class="card"><h3>指标 / 规则</h3><div id="catMR"></div></div>
        <div class="card"><h3>影响分析</h3>
          <label>资产</label>
          <select id="impactAsset"></select>
          <div class="btns"><button id="btnImpact">查影响</button></div>
          <div id="impact" style="margin-top:10px"></div>
        </div>
      </div>
    </div>
  </section>
  <!-- ============ 供应链场景 ============ -->
  <section class="view" id="v-scenario">
    <div class="card" style="margin-top:16px">
      <h3>四个 ATP 场景<span class="hint">选场景 → 填输入 → 看每一步的证据</span></h3>
      <div class="seg" id="scenarioSeg"></div>
    </div>
    <div class="grid">
      <div class="col">
        <div class="card">
          <h3 id="scTitle">场景</h3>
          <div id="scDesc" class="note" style="margin-bottom:10px"></div>
          <div id="scFields"></div>
          <div class="btns"><button class="primary" id="btnScRun">运行这个场景</button></div>
          <div class="note" style="margin-top:8px">
            服务：<code id="scSvc">—</code>
          </div>
        </div>
        <div class="card">
          <h3>结论<span class="hint">只是入口，细节去右边逐步看证据</span></h3>
          <div id="scSummary"><div class="empty">还没跑</div></div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>执行链与证据<span class="hint">每一步都能展开，看到该步自己的证据</span></h3>
          <div id="scChain"><div class="empty">运行后显示 4–5 步</div></div>
        </div>
      </div>
    </div>
  </section>

  <!-- ============ 对话演示 ============ -->
  <section class="view" id="v-chat">
    <div class="grid" style="grid-template-columns:1.35fr 1fr">
      <div class="col">
        <div class="card chatcard">
          <div class="chathead">
            <span class="avatar bot">D</span>
            <div><b>供应链助手</b><div class="small">用大白话问，回答带依据，可以点开核对</div></div>
            <span style="flex:1"></span>
            <button class="copybtn" onclick="__openHistory()">历史对话</button>
            <button class="copybtn" onclick="__openDecisions()">历史决策</button>
          </div>
          <div id="chatLog" class="chatlog"></div>
          <div class="chips" id="chatChips"></div>
          <div class="chatinput">
            <textarea id="chatInput" rows="1" placeholder="问点什么…（Enter 发送，Shift+Enter 换行）"></textarea>
            <button class="primary" id="btnChat">发送</button>
          </div>
        </div>
      </div>
      <div class="col">
        <div class="card">
          <h3>这次是怎么得出这个结论的<span class="hint">查了什么、用了什么、怎么算的</span></h3>
          <div id="chatTrace"><div class="empty">发一句话试试</div></div>
        </div>
        <div class="card">
          <h3>我的理解<span class="hint">这句话被理解成了什么</span></h3>
          <div id="chatPath"><div class="empty">发一句话试试</div></div>
        </div>
        <div class="card">
          <h3>回答要点<span class="hint">回答为什么是这样：数据、依据、复核</span></h3>
          <div id="chatBrief"><div class="empty">问一句就有</div></div>
        </div>
        <div class="card">
          <h3>依据 / 凭据<span class="hint">回答后自动展开业务链条；也可粘贴凭据号查</span></h3>
          <div style="display:flex;gap:6px;margin-bottom:8px">
            <input id="evSearch" placeholder="粘贴凭据号，或输入关键词" style="flex:1">
            <button id="btnEvSearch" onclick="searchEvidence()">查</button>
          </div>
          <div id="evSearchOut" class="small" style="margin-bottom:8px"></div>
          <div id="chatEvidence"><div class="empty">还没有选中证据</div></div>
        </div>
      </div>
    </div>
  </section>


  <section class="view" id="v-a4">
    <div class="card">
      <h3>A4 联调（模拟 F/G）<span class="hint">用 console 直连 A/B/C，验证 Discover / Context / Bundle / 真实执行</span></h3>
      <div class="a4btns">
        <button class="copybtn" onclick="__a4Probe('discover')">发现资产</button>
        <button class="copybtn" onclick="__a4Probe('context','SUMMARY')">SUMMARY</button>
        <button class="copybtn" onclick="__a4Probe('context','STANDARD')">STANDARD</button>
        <button class="copybtn" onclick="__a4Probe('context','EXECUTION_CONTEXT')">EXECUTION_CONTEXT</button>
        <button class="copybtn" onclick="__a4Probe('bundle','STANDARD')">Bundle STANDARD</button>
        <button class="copybtn" onclick="__a4Probe('bundle','STANDARD',['ee2895d1e2b74bf4920d5dcb83389992','d1bb7de13fc60aba29312ccff4d8ea67','6e06968946e1884650d4a753851ec88d','9666d8c28f8755cc8bc9567a7026cd51'])">Bundle B1+B2+B3+C1</button>
        <button class="copybtn" onclick="__a4E2E()">跑真实 D/E 执行（A4+C2+证据）</button>
        <button class="copybtn" onclick="__b2Check('BASIC_METRIC')">B2 指标验证（缺口 276.6）</button>
        <button class="copybtn" onclick="__b2Check('BASIC_RULE')">B2 规则验证（需复核）</button>
      </div>
      <div id="a4out" class="a4out">先点一个按钮。注意：真实执行约 30 秒。</div>
      <div class="note" style="margin-top:8px">仅本地联调；使用受信委托身份，不等同于 F/G tenant42 真实身份。</div>
    </div>
  </section>
</main>
</div><!-- /shell -->

<script>
const $ = s => document.querySelector(s);
window.__evBack = null;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

const PRESETS = {
  RELATIONAL_SEMANTIC_QUERY: {"entity_type":"CustomerOrder","filters":[{"property":"orderId","operator":"eq","value":"SO1001"}]},
  BASIC_METRIC: {"metric_ref":"metric.inventory.available","item":"FG_A100","plant":"PLANT1"},
  BASIC_RULE: {"rule_ref":"rule.atp.can_commit","inputs":{"qty":180,"available":20,"earliest":"2026-04-10","requested_date":"2026-04-10"}},
  GRAPH_QUERY: {"start":{"entity":"CustomerOrder","id":"SO1001"},"relations":["triggers","contains","executed_at"],"depth":3},
  DOCUMENT_RETRIEVAL: {"query":"贴片","top_k":3}
};
const ASSET_OF = {
  RELATIONAL_SEMANTIC_QUERY: "asset:supplychain.customer_order",
  BASIC_METRIC: "asset:supplychain.inventory",
  BASIC_RULE: "asset:supplychain.customer_order",
  GRAPH_QUERY: "asset:supplychain.customer_order",
  DOCUMENT_RETRIEVAL: "asset:supplychain.document"
};
const ENTITY_OF = {
  RELATIONAL_SEMANTIC_QUERY: "CustomerOrder",
  BASIC_METRIC: "Inventory",
  BASIC_RULE: "CustomerOrder",
  GRAPH_QUERY: "CustomerOrder",
  DOCUMENT_RETRIEVAL: "Document"
};
const ASSET_HINT = {
  RELATIONAL_SEMANTIC_QUERY: "关系查询查的是「哪个对象」——这里选客户订单，payload 里的 entity_type 要与之一致",
  BASIC_METRIC: "指标算的是「哪张表的数」——这里选库存，payload 里的 metric_ref 决定算哪个指标",
  BASIC_RULE: "规则的输入来自订单与库存；资产用于校验与取证，payload 里的 inputs 决定判什么",
  GRAPH_QUERY: "图跳转从「哪个实体」出发——这里选客户订单，payload 里 start.entity 要与之一致",
  DOCUMENT_RETRIEVAL: "文档检索查的是文档语料，资产固定为 document"
};

let state = { assets: [], lastTask: null };

async function api(path, body) {
  const opt = body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)};
  const r = await fetch(path, opt);
  const ct = r.headers.get('content-type') || '';
  const data = ct.includes('json') ? await r.json() : await r.text();
  return {status:r.status, data};
}

document.querySelectorAll('.tab').forEach(t => t.onclick = () => {
  document.querySelectorAll('.tab').forEach(x => x.classList.remove('on'));
  document.querySelectorAll('.view').forEach(x => x.classList.remove('on'));
  t.classList.add('on');
  $('#v-' + t.dataset.view).classList.add('on');
});

/* ---------- 初始化 ---------- */
async function init() {
  const h = await api('/healthz');
  $('#mode').textContent = (h.data.adapters?.c2 === 'mock') ? '演示数据 · 不接生产系统' : '已接生产数据源';
  const a = await api('/d/v1/assets');
  state.assets = a.data.assets || [];
  const sel = $('#asset'), imp = $('#impactAsset');
  state.assets.filter(x => x.status === 'EFFECTIVE').forEach(x => {
    sel.insertAdjacentHTML('beforeend', `<option value="${x.id}">${x.label}</option>`);
    imp.insertAdjacentHTML('beforeend', `<option value="${x.id}">${x.label}</option>`);
  });
  syncCap();
  await loadServices();
  await loadCatalog();
  await loadUpstream();
  await loadAssets();
  await loadCapCatalog();
  renderScenarioSeg(); selectScenario(0); renderChatChips(); initNavToggle();
}

function syncCap() {
  const cap = $('#cap').value;
  $('#payload').value = JSON.stringify(PRESETS[cap], null, 2);
  $('#asset').value = ASSET_OF[cap] || (state.assets[0] && state.assets[0].id);
  const hint = $('#assetHint');
  if (hint) hint.textContent = ASSET_HINT[cap] || '';
}
$('#cap').onchange = syncCap;

function envelope() {
  return {
    task_id: 'tsk_ui_' + Date.now().toString(36),
    capability_type: $('#cap').value,
    target: { asset_id: $('#asset').value },
    payload: JSON.parse($('#payload').value || '{}'),
    execution_options: { limit: parseInt($('#limit').value || '20'), timeout_ms: 5000 },
    correlation_context: { request_id: 'req_ui_' + Date.now().toString(36), application_id: 'console' },
    principal_context: { user_id: 'u_manager', roles: ['manager'], application_id: 'console' }
  };
}

/* ---------- 能力目录 ---------- */
const CAP_ARGS = {
  'metric.operation.duration': { opId: 'OP1001', qty: 180 },
  'metric.wc.overtime_cost': { workCenter: 'WC_SMT_01', hours: 2 },
  'metric.order.priority_downgrade_cost': { order: 'SO1001', delayDays: 3 },
  'metric.supplier.lead_time': { supplier: 'SUP001' },
  'metric.order.completion_deviation': { order: 'SO1001' },
  'metric.supplier.delivery_score': { supplier: 'SUP001' },
  'metric.commitment.confidence': { shortages: 1, singleSource: true,
    onTimeRate: 0.79, bottleneckPressure: 0.96 },
  'rule.vip.protect': { priorityLevel: 'VIP', action: 'DOWNGRADE' },
  'rule.inventory.no_double_commit': { committed: 20, qty: 180, available: 40 },
  'rule.inventory.inbound_window': { itemId: 'COMP_CHIP_X1', requiredDate: '2026-04-05' },
  'rule.bom.alternative_allowed': { bomItemId: 'BOMI_A100_1' },
  'rule.operation.no_skip': { woId: 'WO1001' },
  'rule.material.shelf_life': { itemId: 'FG_A100', ageDays: 30 },
  'rule.overtime.cost_limit': { workCenter: 'WC_SMT_01', hours: 10, threshold: 500 },
  'rule.priority.downgrade_cost': { order: 'SO1001', delayDays: 3, threshold: 5 },
};
const CAP_ASSET = {
  'metric.operation.duration': 'asset:supplychain.operation',
  'rule.operation.no_skip': 'asset:supplychain.operation',
  'metric.wc.overtime_cost': 'asset:supplychain.work_center',
  'rule.overtime.cost_limit': 'asset:supplychain.work_center',
  'metric.supplier.lead_time': 'asset:supplychain.supplier',
  'metric.supplier.delivery_score': 'asset:supplychain.supplier',
  'rule.bom.alternative_allowed': 'asset:supplychain.bom_level',
  'rule.inventory.inbound_window': 'asset:supplychain.inventory',
  'rule.inventory.no_double_commit': 'asset:supplychain.inventory',
  'rule.vip.protect': 'asset:supplychain.customer',
  'rule.material.shelf_life': 'asset:supplychain.finished_item',
};

async function loadCapCatalog() {
  const [m, r] = await Promise.all([api('/d/v1/metrics'), api('/d/v1/rules')]);
  const row = (ref, label, meta, kind) => `
    <div class="step" onclick="useCap('${kind}','${esc(ref)}')" title="${esc(meta)}">
      <span class="cap"><b style="font-size:12.5px">${esc(label)}</b>
        <div class="small">${esc(plainRule({ id: ref }))}</div></span>
      <span class="ms">用这个 →</span></div>`;
  $('#capMetrics').innerHTML = (m.data.metrics || []).map(x =>
    row(x.ref, x.label || plainRule(x), x.formula ? ('算法：' + x.formula) : '', 'metric')).join('');
  $('#capRules').innerHTML = (r.data.rules || []).map(x =>
    row(x.ref, x.label || plainRule(x), x.semantics ? ('规则：' + x.semantics) : '', 'rule')).join('');
}

function useCap(kind, ref) {
  if (kind === 'metric') {
    $('#cap').value = 'BASIC_METRIC';
    $('#payload').value = JSON.stringify(
      Object.assign({ metric_ref: ref }, CAP_ARGS[ref] || {}), null, 2);
  } else {
    $('#cap').value = 'BASIC_RULE';
    $('#payload').value = JSON.stringify(
      { rule_ref: ref, inputs: CAP_ARGS[ref] || {} }, null, 2);
  }
  const asset = CAP_ASSET[ref];
  if (asset) $('#asset').value = asset;
  $('#payload').scrollIntoView({ block: 'center' });
}

/* ---------- 校验 ---------- */
const CHECK_HELP = {
  '① 请求是否完整': '六字段齐全、类型正确；缺字段或 task_id 少于 8 位会在这里失败',
  '② 这项查询是否支持': '必须是五类之一，否则返回 CAPABILITY_UNAVAILABLE',
  '③ 查的对象是否存在': '资产必须存在且状态 EFFECTIVE；已撤销的资产会被拦下',
  '④ 口径版本是否匹配': '请求版本必须等于当前有效版本',
  '⑤ 有没有权限查': '调 G1 判权；返回的 obligations 会合并进查询条件',
  '⑥ 数量与时限是否合理': 'limit ≤ 1000、timeout ≤ 30s',
};

$('#btnValidate').onclick = async () => {
  const btn = $('#btnValidate');
  btn.disabled = true;
  $('#checks').innerHTML = '<div class="empty">校验中…</div>';
  $('#checks').scrollIntoView({ block: 'center' });
  let env;
  try {
    env = envelope();
  } catch (e) {
    btn.disabled = false;
    $('#checks').innerHTML = `<div class="check no"><span class="i">✗</span><span class="n">payload</span>
      <span class="d">JSON 语法错误：${esc(e.message)}</span></div>`;
    return;
  }
  const r = await api('/d/v1/validate', env);
  btn.disabled = false;
  const d = r.data;
  $('#checks').innerHTML = (d.checks || []).map(c => `
    <div class="check ${c.ok ? 'ok' : 'no'}">
      <span class="i">${c.ok ? '✓' : '✗'}</span>
      <span class="n">${esc(plainify(c.name))}</span>
      <span class="d">${esc(plainify(c.detail || ''))}
        ${CHECK_HELP[c.name] ? `<div class="small" style="color:#5b6d84;margin-top:2px">${esc(plainify(CHECK_HELP[c.name]))}</div>` : ''}
      </span>
    </div>`).join('') +
    `<div class="note">${d.ok ? '全部通过，可以执行。' : '校验未通过：' + esc((d.checks.find(c=>!c.ok)||{}).detail || '')}</div>`;
};

/* ---------- 执行 ---------- */
const CAP_ZH = {
  RELATIONAL_SEMANTIC_QUERY: '查数据',
  BASIC_METRIC: '算指标',
  BASIC_RULE: '判规则',
  GRAPH_QUERY: '顺关系找',
  DOCUMENT_RETRIEVAL: '找文档',
};
const TABLE_ZH = {
  customer_orders: '客户订单表', inventory: '库存表', production_orders: '生产工单表',
  work_centers: '工作中心表', work_center_calendar: '工作日历表', operations: '工序表',
  customers: '客户表', finished_items: '成品物料表', suppliers: '供应商表',
  item_suppliers: '物料供应商表', bom_items: 'BOM 组件表', bom_headers: 'BOM 主表',
  bom_alternatives: '替代料表', inventory_inbound: '在途入库表', routings: '工艺路线表',
  routing_operations: '路线工序表', atp_commitments: '交期承诺表', document: '文档语料表',
  component_items: '组件物料表', operation_dependencies: '工序依赖表',
};
const ASSET_ZH = {
  customer_order: '客户订单', inventory: '库存', production_order: '生产工单',
  work_center: '工作中心', atp_commitment: '交期承诺', customer: '客户',
  finished_item: '成品物料', supplier: '供应商', bom_level: 'BOM 层级',
  routing: '工艺路线', operation: '工序', document: '文档语料',
};
const FIELD_ZH = {
  order_id: '订单号', customer_id: '客户号', item_id: '物料号', quantity: '数量',
  unit: '单位', requested_date: '要求交期', committed_date: '承诺交期',
  order_priority: '优先级', order_type: '订单类型', status: '状态', created_at: '创建时间',
  on_hand_qty: '现货', in_transit_qty: '在途', reserved_qty: '已占用', available_qty: '可用量',
  reorder_point: '补货点', last_updated: '更新时间', plant_id: '工厂',
  wo_id: '工单号', planned_quantity: '计划数量', forecast_end: '预计完工',
  planned_end: '计划完工', delay_risk_score: '延期风险分',
  wc_id: '工作中心', wc_name: '工作中心名称', standard_capacity_per_day: '日标准产能',
  efficiency_factor: '效率系数', overtime_capacity_per_day: '日加班产能',
  customer_name: '客户名称', priority_level: '客户等级', penalty_rate: '罚率',
  item_description: '物料描述', shelf_life_days: '保质期(天)', min_order_quantity: '最小起订量',
  supplier_name: '供应商名称', on_time_rate: '准时率', quality_pass_rate: '合格率',
  average_delay_days: '平均延迟(天)', standard_lt_days: '标准提前期(天)',
};

Object.assign(FIELD_ZH, {
  orderId: '订单号', customerId: '客户号', itemId: '物料号', requestedDate: '要求交期',
  committedDate: '承诺交期', orderPriority: '优先级', orderType: '订单类型',
  specialRequirements: '特殊要求', createdAt: '创建时间', onHand: '现货',
  inTransit: '在途', reserved: '已占用', available: '可用量', reorderPoint: '补货点',
  lastUpdated: '更新时间', dataSource: '数据来源', plantId: '工厂', unit: '单位',
  status: '状态', quantity: '数量', woId: '工单号', plannedQuantity: '计划数量',
  forecastEnd: '预计完工', plannedEnd: '计划完工', workCenterId: '工作中心',
  wcName: '工作中心名称', standardCapacityPerDay: '日标准产能',
  efficiencyFactor: '效率系数', customerName: '客户名称', priorityLevel: '客户等级',
});

function zhAsset(a) {
  const raw = String(a || '').replace(/^sc:/, '');
  const tail = raw.split('.').pop();
  const OBJ = { Inventory: '库存', CustomerOrder: '客户订单', ProductionOrder: '生产工单',
                WorkCenter: '工作中心', Document: '文档资料', FinishedItem: '成品',
                Customer: '客户', ATPCommitment: '交期承诺' };
  return ASSET_ZH[tail] || OBJ[tail] || tail || '—';
}
function zhTable(t) { return TABLE_ZH[t] || t || '—'; }
function zhField(f) { return FIELD_ZH[f] || f; }
function zhCap(c) { return CAP_ZH[c] || c; }

// 给人看的说法：不出现能力名、服务名、资产 ID
const CAP_PLAIN = {
  RELATIONAL_SEMANTIC_QUERY: '查业务数据',
  BASIC_METRIC: '算一个数',
  BASIC_RULE: '按规则判断',
  GRAPH_QUERY: '顺着关系查',
  DOCUMENT_RETRIEVAL: '查资料',
};
const STATUS_PLAIN = { SUCCESS: '成功', EMPTY: '没查到', PARTIAL: '不完整', FAILED: '失败' };
function plainCap(c) { return CAP_PLAIN[c] || '处理一下'; }
function plainStatus(s) { return STATUS_PLAIN[s] || '已处理'; }
const RULE_PLAIN = {
  'rule.atp.can_commit': '能不能按期交付',
  'rule.moq.min_batch': '最小起订量',
  'rule.inventory.no_double_commit': '不能重复占用库存',
  'rule.inventory.inbound_window': '到货时间窗口',
  'rule.capacity.overload': '产能是否超负荷',
  'rule.bom.alternative_allowed': '是否允许用替代料',
  'rule.vip.protect': '重点客户优先',
  'metric.inventory.available': '可用库存',
  'metric.wc.daily_capacity': '工作中心日产能',
  'metric.order.earliest_completion': '最早能完成的日子',
  'metric.wc.overtime_cost': '加班成本',
  'metric.supplier.lead_time': '供应商到货周期',
  'metric.supplier.delivery_score': '供应商准时率',
};
// 把后端诊断文字里的技术词换成人话
const CHECK_PLAIN = {
  '信封结构': '请求是否完整', '能力类型': '这项查询是否支持',
  '资产有效性': '查的对象是否存在', '版本兼容': '口径版本是否匹配',
  '授权与数据范围': '有没有权限查', '执行约束': '数量与时限是否合理',
};
function plainify(text) {
  if (!text) return '';
  let t = String(text);
  Object.entries(CHECK_PLAIN).forEach(([k, v]) => { t = t.split(k).join(v); });
  Object.keys(CAP_PLAIN).forEach(k => {
    t = t.split(k + ' 已启用').join(plainCap(k) + '可用');
    t = t.split(k).join(plainCap(k));
  });
  t = t.replace(/asset:[\w\.]+@([\w\.]+) 生效中/g, (m, ver) => `查的对象有效（版本 ${ver}）`);
  t = t.replace(/asset:[\w\.]+/g, '查的对象');
  t = t.replace(/ALLOW，携带 (\d+) 条 obligations/g, '允许查询（$1 项附加约束）');
  t = t.replace(/limit=(\d+)、timeout=(\d+)ms，均在约束内/g, '数量上限 $1、时限 $2 毫秒，都在允许范围内');
  t = t.replace(/六字段齐全、类型正确/g, '必填项齐全、格式正确');
  t = t.replace(/① 信封结构/g, '① 请求是否完整').replace(/② 能力类型/g, '② 这项查询是否支持')
       .replace(/③ 资产有效性/g, '③ 查的对象是否存在').replace(/④ 版本兼容/g, '④ 口径版本是否匹配')
       .replace(/⑤ 授权与数据范围/g, '⑤ 有没有权限查').replace(/⑥ 执行约束/g, '⑥ 数量与时限是否合理');
  return t;
}

function plainRule(r) {
  const id = (r && (r.id || r.ref || r.rule_ref || r.metric_ref)) || '';
  return RULE_PLAIN[id] || '业务规则';
}

/** 把步骤结果翻译成一句人话 */
function plainResult(d) {
  if (!d) return '';
  if (d.status === 'EMPTY') return '按条件没查到记录';
  if (d.status === 'PARTIAL') return '查到一部分，可能没查全';
  if (d.status === 'FAILED') return '这一步失败了';
  const data = d.data || {};
  if ('value' in data && data.value !== null && data.value !== undefined) {
    const v = data.value;
    if (typeof v === 'boolean') return v ? '判定结果：是' : '判定结果：否';
    if (typeof v === 'number') return '算出来是 ' + v;
    return '结果是 ' + v;
  }
  if (data.row_count !== undefined) return '查到 ' + data.row_count + ' 条记录';
  return '执行完成';
}


/** 把 detail 里的关键项翻成一句人话（指标拆分 / 规则原因链） */
function explainDetail(dt) {
  if (!dt || typeof dt !== 'object') return '';
  if (Array.isArray(dt.reason_chain) && dt.reason_chain.length) {
    return '原因：' + dt.reason_chain.join('；');
  }
  const parts = [];
  const map = { onHand: '现货', inTransit: '在途', reserved: '已占用', gap: '缺口',
                qty: '需求数量', available: '可用量', min_batch: '最小批量',
                load: '负荷', capacity: '产能', earliest: '最早完工',
                requested: '要求交期', cost: '成本', rate: '费率', hours: '小时数' };
  Object.keys(map).forEach(k => {
    if (dt[k] !== undefined && dt[k] !== null && typeof dt[k] !== 'object') {
      parts.push(map[k] + ' ' + dt[k]);
    }
  });
  return parts.join(' · ');
}

$('#btnRun').onclick = async () => {
  let env; try { env = envelope(); } catch (e) { alert('payload JSON 有误：' + e.message); return; }
  const btn = $('#btnRun'); btn.disabled = true;
  $('#timeline').innerHTML = '<div class="empty">执行中…</div>';
  $('#timeline').scrollIntoView({ block: 'start' });

  const v = await api('/d/v1/validate', env);
  const r = await api('/d/v1/tasks', env);
  btn.disabled = false;
  const d = r.data;
  state.lastTask = d.task_id || env.task_id;
  state.lastData = d;
  state.timeline = [];

  const checks = (v.data && v.data.checks) || [];
  const passed = checks.filter(c => c.ok).length;
  state.timeline.push({
    title: '检查这次能不能做',
    sub: `${passed}/${checks.length} 项通过` + (passed === checks.length ? '，全部合格' : '，有问题'),
    good: checks.every(c => c.ok),
    kind: 'checks', detail: checks,
  });

  if (d.status === 'FAILED') {
    state.timeline.push({
      title: '直接停下，没有执行',
      sub: '原因：' + ((d.error || {}).message || '校验未通过'),
      good: false, kind: 'error', detail: d.error,
    });
  } else {
    const capZh = zhCap(d.meta.capability_type);
    state.timeline.push({
      title: '决定怎么做',
      sub: `这次是「${capZh}」，对象是「${zhAsset(d.meta.asset_id)}」`,
      good: true, kind: 'dispatch',
      detail: { capability_type: d.meta.capability_type, asset: d.meta.asset_id,
                asset_version: d.meta.asset_version, limit: env.execution_options.limit,
                payload: env.payload },
    });
    const ev = await loadEvidenceObj(d.evidence_ref);
    state.evidence = ev;
    const asOf = ((ev || {}).data_snapshot || {}).as_of || '';

    // 状态给出业务话：EMPTY 不是 0，PARTIAL 不是"就这么多"
    if (d.status === 'EMPTY') {
      state.timeline.push({
        title: '结论：没有找到符合条件的记录',
        sub: '结果为空（不是 0）；可核对条件，或确认这条数据是否真的存在',
        good: false, kind: 'error',
        detail: { status: d.status, data: d.data, reason: (d.data || {}).reason, missing: (d.data || {}).missing },
      });
    } else if (d.status === 'PARTIAL') {
      state.timeline.push({
        title: '结论：结果不完整（被截断）',
        sub: '只取到一部分数据；调大 limit 或缩小条件再跑一次',
        good: false, kind: 'error',
        detail: { status: d.status, truncated: (d.data || {}).truncated, row_count: (d.data || {}).row_count },
      });
    }
    (ev && ev.steps ? ev.steps : []).forEach((s) => {
      const table = (s.table || '').split(':').pop();
      const what = s.ref || (table ? zhTable(table) : '') || s.adapter;
      state.timeline.push({
        title: '取数并计算',
        sub: `${what} · 耗时 ${s.duration_ms ?? 0} 毫秒`,
        good: s.ok !== false, kind: 'adapter',
        detail: { ...s, result: d, table, ref: s.ref, adapter: s.adapter },
      });
    });
    state.timeline.push({
      title: '记下这次的证据',
      sub: '证据编号 ' + (ev ? ev.evidence_id : '—') + (asOf ? ` · 数据时点 ${String(asOf).replace('T', ' ').slice(0, 16)}` : ''),
      good: true, kind: 'evidence', detail: ev,
    });
  }

  renderTimeline();
  showStep(0);
};

function renderTimeline() {
  const tl = state.timeline || [];
  if (!tl.length) { $('#timeline').innerHTML = '<div class="empty">无步骤</div>'; return; }
  $('#timeline').innerHTML = tl.map((s, i) => `
    <div class="step ${i === 0 ? 'sel' : ''}" data-i="${i}" onclick="showStep(${i})">
      <span class="idx">${i + 1}</span>
      <span class="cap">${esc(s.title)}<div class="small">${esc(plainify(s.sub || ''))}</div></span>
      <span class="ms">${s.good ? '✓' : '✗'}</span>
    </div>`).join('') +
    `<div class="btns" style="margin-top:10px">
       <button onclick="replayCheck()">再跑一次，比对结果是否一致</button></div>`;
}

function showStep(i) {
  const s = (state.timeline || [])[i];
  if (!s) return;
  document.querySelectorAll('#timeline .step').forEach(el =>
    el.classList.toggle('sel', Number(el.dataset.i) === i));
  const box = $('#stepDetail');

  // ① 检查
  if (s.kind === 'checks') {
    box.innerHTML = `<div class="note">先确认这次请求没问题，六项都过才会真正去查。</div>` +
      (s.detail || []).map(c => `
        <div class="check ${c.ok ? 'ok' : 'no'}">
          <span class="i">${c.ok ? '✓' : '✗'}</span>
          <span class="n">${esc(c.name)}</span>
          <span class="d">${esc(c.detail || '')}</span></div>`).join('');
    return;
  }

  // 失败
  if (s.kind === 'error') {
    const e = s.detail || {};
    box.innerHTML = `
      <div class="warnbox"><b>${esc(e.message || '执行失败')}</b><br>
        错误类型：${esc(e.code || '')}　出错环节：${esc(e.stage || '')}　
        ${e.retryable ? '可以重试' : '重试也没用，需要改请求'}</div>
      <details><summary class="small">看技术细节</summary>
        <pre>${esc(JSON.stringify(e, null, 2))}</pre></details>`;
    return;
  }

  // ② 决定怎么做
  if (s.kind === 'dispatch') {
    const dt = s.detail;
    const capZh = zhCap(dt.capability_type);
    const how = {
      'BASIC_METRIC': '按公式算一个数，不查明细',
      'BASIC_RULE': '按阈值判真假，不查明细',
      'RELATIONAL_SEMANTIC_QUERY': '按条件查明细数据',
      'GRAPH_QUERY': '顺着关系一层层找',
      'DOCUMENT_RETRIEVAL': '在文档里找相关段落',
    }[dt.capability_type] || '';
    box.innerHTML = `
      <div class="big">这次做的是：${esc(capZh)}</div>
      <div class="note">${esc(how)}</div>
      <div class="kv" style="margin-top:8px">
        <div class="k">用到的对象</div><div class="v">${esc(zhAsset(dt.asset))}（版本 ${esc(dt.asset_version)}）</div>
        <div class="k">最多返回</div><div class="v">${esc(dt.limit)} 条</div>
      </div>
      <div class="small" style="margin-top:8px;color:#6b8ba3">这一步只做“选路”，还没开始取数。</div>`;
    return;
  }

  // ③ 取数并计算
  if (s.kind === 'adapter') {
    const dt = s.detail || {};
    const d = dt.result || {};
    const data = d.data || {};
    const rows = data.rows || [];
    const one = plainResult(d);
    const valueLine = ('value' in data && data.value !== null && data.value !== undefined)
      ? `<div class="big">${typeof data.value === 'boolean'
          ? (data.value ? '是' : '否') : esc(String(data.value))}</div>`
      : `<div class="big">${esc(one)}</div>`;

    let tableHtml = '';
    if (rows.length) {
      const cols = Object.keys(rows[0]).slice(0, 6);
      tableHtml = `<div class="note" style="margin-top:10px">查到的数据（最多显示 5 条）</div>
        <div class="scroll" style="max-height:220px;margin-top:4px"><table>
          <thead><tr>${cols.map(c => `<th>${esc(zhField(c))}</th>`).join('')}</tr></thead>
          <tbody>${rows.slice(0, 5).map(r => `<tr>${cols.map(c =>
            `<td>${esc(String(r[c] ?? ''))}</td>`).join('')}</tr>`).join('')}</tbody>
        </table></div>`;
    }

    const facts = [];
    if (dt.table) facts.push(['查的表', zhTable(dt.table)]);
    if (dt.ref) facts.push(['用的口径', dt.ref]);
    facts.push(['耗时', (dt.duration_ms ?? 0) + ' 毫秒']);
    if (data.row_count !== undefined) facts.push(['返回条数', data.row_count + ' 条']);

    const sub = (valueLine && rows.length) ? '下面是这次取到的明细'
      : (data.detail && typeof data.detail === 'object' ? explainDetail(data.detail) : '');
    box.innerHTML = `${valueLine}
      ${sub ? `<div class="note">${esc(sub)}</div>` : ''}
      <div class="kv" style="margin-top:8px">
        ${facts.map(([k, v]) => `<div class="k">${esc(k)}</div><div class="v">${esc(String(v))}</div>`).join('')}
      </div>
      ${tableHtml}
      <details style="margin-top:10px"><summary class="small">看技术细节（给开发看）</summary>
        <pre>${esc(JSON.stringify(dt, null, 2))}</pre></details>`;
    return;
  }

  // ④ 证据
  const ev = s.detail || {};
  box.innerHTML = `
    <div class="big">已经把这次完整过程记下来了</div>
    <div class="note">以后凭「证据编号」就能回查：当时用的哪个版本、查了哪张表、算出什么。出问题可以直接定位。</div>
    <div class="kv" style="margin-top:8px">
      <div class="k">证据编号</div><div class="v">${esc(ev.evidence_id || '—')}</div>
      <div class="k">执行编号</div><div class="v">${esc(ev.execution_id || '—')}</div>
      <div class="k">资产版本</div><div class="v">${esc((ev.asset || {}).version || '—')}</div>
      <div class="k">映射版本</div><div class="v">${esc(ev.mapping_version || '—')}</div>
      <div class="k">操作人</div><div class="v">${esc((ev.principal || {}).user_id || '—')}（已脱敏）</div>
      <div class="k">结果指纹</div><div class="v">${esc((ev.result_digest || '').slice(0, 24))}…</div>
    </div>
    <div class="small" style="margin-top:6px;color:#6b8ba3">
      指纹是结果的一串签名，重跑一次如果指纹一样，就说明结果可复现。</div>
    <details style="margin-top:10px"><summary class="small">看完整证据（给审计看）</summary>
      <pre>${esc(JSON.stringify(ev, null, 2))}</pre></details>`;
}

async function loadEvidenceObj(ref) {
  if (!ref) return null;
  const r = await api('/d/v1/evidence/' + encodeURIComponent(ref));
  return r.status === 200 ? r.data : null;
}

async function replayCheck() {
  if (!state.lastTask) return;
  const r = await api('/d/v1/tasks/' + encodeURIComponent(state.lastTask) + '/replay', {});
  const d = r.data;
  alert(d.match
    ? '重放一致 ✓\n两次摘要相同：' + d.original_digest
    : '重放不一致 ✗\n原：' + d.original_digest + '\n新：' + d.replay_digest);
}

function table(rows) {
  const cols = Object.keys(rows[0] || {});
  return `<table><thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead>
    <tbody>${rows.slice(0,30).map(r=>`<tr>${cols.map(c=>`<td>${esc(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

/* ---------- 证据 ---------- */
async function loadEvidence(ref, target) {
  const box = $(target || '#stepDetail');
  if (!box) return;
  if (!ref) { box.innerHTML = '<div class="empty">没有证据编号</div>'; return; }
  const prev = box.innerHTML;                 // 记住打开前内容，返回时还原
  box.scrollIntoView({ block: 'center' });
  window.__evBack = () => { box.innerHTML = prev; window.__evBack = null; };
  await humanEvidence(ref, box, { onBack: true });
}

async function loadEvidenceObj(ref) {
  if (!ref) return null;
  const r = await api('/d/v1/evidence/' + encodeURIComponent(ref));
  return r.status === 200 ? r.data : null;
}

async function replayCheck() {
  if (!state.lastTask) return;
  const r = await api('/d/v1/tasks/' + encodeURIComponent(state.lastTask) + '/replay', {});
  const d = r.data;
  alert(d.match
    ? '重放一致 ✓\n两次摘要相同：' + d.original_digest
    : '重放不一致 ✗\n原：' + d.original_digest + '\n新：' + d.replay_digest);
}

function table(rows) {
  const cols = Object.keys(rows[0] || {});
  return `<table><thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead>
    <tbody>${rows.slice(0,30).map(r=>`<tr>${cols.map(c=>`<td>${esc(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}




/* ---------- 原始数据 ---------- */
$('#btnRaw').onclick = async () => {
  const entity = ENTITY_OF[$('#cap').value];
  const r = await api('/dev/raw?entity=' + encodeURIComponent(entity) + '&limit=20');
  if (r.status === 403) { $('#rawWarn').style.display = 'block'; $('#raw').innerHTML = ''; return; }
  $('#rawWarn').style.display = 'none';
  $('#raw').innerHTML = `<div class="note">表 <code>${esc(r.data.table)}</code> · ${r.data.row_count} 行（物理列名）</div>
    <div class="scroll" style="margin-top:8px">${table(r.data.rows)}</div>`;
};

/* ---------- 服务与场景 ---------- */
const SVC_PRESETS = [
  { id: 'svc.scenario.rush-insert', label: 'A 加急插单',
    input: { order_id: 'SO1001' } },
  { id: 'svc.scenario.qty-increase', label: 'B 数量上调',
    input: { order_id: 'SO1001', new_qty: 300 } },
  { id: 'svc.scenario.material-delay', label: 'C 物料延迟',
    input: { item_id: 'COMP_CHIP_X1', required_date: '2026-04-05' } },
  { id: 'svc.scenario.capacity-bottleneck', label: 'D 产能瓶颈',
    input: { work_center: 'WC_SMT_01', load_hours: 20 } },
  { id: 'svc.delivery.commit-check', label: '交期承诺检查',
    input: { order_id: 'SO1001' } },
];

function renderSvcPresets() {
  const box = $('#svcPresets');
  if (!box || !state.services) return;
  const ids = new Set(state.services.map(s => s.service_id));
  box.innerHTML = SVC_PRESETS.filter(p => ids.has(p.id)).map(p =>
    `<button class="mini-btn" onclick="usePreset('${p.id}')">${esc(p.label)}</button>`).join('');
}

function usePreset(sid) {
  const preset = SVC_PRESETS.find(p => p.id === sid);
  if (!preset) return;
  const svc = state.services.find(s => s.service_id === sid);
  if (svc) $('#svcSel').value = svc.service_id + '|' + svc.version;
  $('#svcInput').value = JSON.stringify(preset.input, null, 2);
  showSvcPurpose();
}
async function loadServices() {
  const r = await api('/e/v1/services');
  const list = r.data.services || [];
  state.services = list;
  const sel = $('#svcSel');
  sel.innerHTML = list.map(s =>
    `<option value="${s.service_id}|${s.version}">${s.service_id} @${s.version} · ${s.status}</option>`).join('')
    || '<option>（无服务）</option>';
  renderSvcPresets();
  if (list.length) { loadServiceDef(); showSvcPurpose(); }
}
$('#svcSel').onchange = () => { loadServiceDef(); showSvcPurpose(); };

function showSvcPurpose() {
  const [sid] = ($('#svcSel').value || '').split('|');
  const svc = (state.services || []).find(s => s.service_id === sid);
  const el = $('#svcPurpose');
  if (el) el.textContent = svc ? svc.purpose : '';
}

async function loadServiceDef() {
  const [sid, ver] = ($('#svcSel').value || '').split('|');
  if (!sid) return;
  const r = await api(`/e/v1/services/${encodeURIComponent(sid)}/versions/${encodeURIComponent(ver)}/graph`);
  const g = r.data;
  $('#svcGraph').innerHTML = (g.nodes || []).map(n =>
    `<span class="tag" style="margin-bottom:6px">${esc(n.type)} · ${esc(n.label)}</span>`).join('');

  const d = await api(`/e/v1/services/${encodeURIComponent(sid)}`);
  const def = d.data;
  const steps = (def.steps || []).map((s, i) => `
    <div class="step"><span class="idx">${i+1}</span>
      <span class="cap">${esc(s.id)} · ${esc(s.type)} · ${esc(s.capability_type || s.metric_ref || s.rule_ref || '')}</span></div>`).join('');
  $('#svcDef').innerHTML = `<div class="kv">
      <div class="k">服务</div><div class="v">${esc(def.service_id)} @ ${esc(def.version)}</div>
      <div class="k">用途</div><div class="v">${esc(def.purpose)}</div>
      <div class="k">失败策略</div><div class="v">${esc(def.constraints?.fail_policy || 'FAIL_FAST')}</div>
    </div><div style="margin-top:12px">${steps}</div>`;
}

$('#btnInvoke').onclick = async () => {
  const [sid, ver] = ($('#svcSel').value || '').split('|');
  let input; try { input = JSON.parse($('#svcInput').value || '{}'); } catch (e) { alert('输入 JSON 有误'); return; }
  $('#svcRun').innerHTML = '<div class="empty">调用中…</div>';
  $('#svcRun').scrollIntoView({ block: 'center' });
  const r = await api(`/e/v1/services/${encodeURIComponent(sid)}/versions/${encodeURIComponent(ver)}/invoke`,
    { input, principal_context: { user_id: 'u_manager', roles: ['manager'] } });
  const d = r.data;
  const refs = d.evidence_refs || [];
  const steps = (d.steps || []).map((s, i) => {
    const ref = refs[i] || '';
    return `<div class="step" ${ref ? `onclick="loadEvidence('${esc(ref)}','#svcEvidence')"` : 'style="opacity:.5"'}>
      <span class="idx">${i+1}</span>
      <span class="cap">${esc(s.id)} · <span class="status s-${esc(s.status)}">${esc(s.status)}</span></span>
      <span class="ms">${ref ? '看证据 →' : '无证据'}</span></div>`;
  }).join('');
  $('#svcRun').innerHTML = `
    <div><span class="status s-${esc(d.status)}">${esc(d.status)}</span>
      <span class="tag" style="margin-left:8px">${(d.execution_ids||[]).length} 次 D 执行</span></div>
    <div class="kv" style="margin-top:10px">
      <div class="k">输出</div><div class="v">${esc(JSON.stringify(d.data))}</div>
      ${d.error ? `<div class="k">错误</div><div class="v">${esc(d.error.code + ' · ' + (d.error.message||''))}</div>` : ''}
    </div>
    <div style="margin-top:12px">${steps}</div>
    <div style="margin-top:10px"><pre>${esc(JSON.stringify(d.data, null, 2))}</pre></div>`;
};

/* ---------- 下游资产 ---------- */
let ONT = null, REL = null, SEARCH = { q: '', mode: 'fuzzy' };

function hit(text) {
  if (!SEARCH.q) return true;
  const q = SEARCH.q.toLowerCase(), t = String(text || '').toLowerCase();
  return SEARCH.mode === 'exact' ? t === q : t.includes(q);
}

async function loadAssets() {
  const o = await api('/upstream/v1/ontology');
  ONT = o.data;
  if (!ONT.available) { $('#ontBody').innerHTML = '<div class="warnbox">未找到下游本体</div>'; return; }
  renderOntOptions();

  const r = await api('/upstream/v1/relations');
  REL = r.data;
  renderRel();

  const s = await api('/upstream/v1/status');
  state.tableCounts = (s.data.c1 || {}).table_counts || {};
  renderTblOptions();
}

function renderOntOptions() {
  const classes = (ONT.classes || []).filter(c =>
    hit(c.uri) || hit(c.label) || hit(c.domain) ||
    c.datatype_properties.some(p => hit(p.name) || hit(p.label)) ||
    c.object_properties.some(p => hit(p.name) || hit(p.label)));
  const sel = $('#ontClass');
  const prev = sel.value;
  sel.innerHTML = classes.length
    ? classes.map(c => `<option value="${esc(c.uri)}">${esc(c.label)} · ${esc(c.uri)}（${c.datatype_properties.length + c.object_properties.length}）</option>`).join('')
    : '<option value="">（无匹配）</option>';
  if (classes.some(c => c.uri === prev)) sel.value = prev;
  $('#assetHint').textContent = SEARCH.q
    ? `命中 ${classes.length} 个类 / ${Object.keys(state.tableCounts || {}).filter(hit).length} 张表`
    : `共 ${ONT.classes.length} 个类 / ${Object.keys(state.tableCounts || {}).length} 张表`;
  renderOnt();
}

function renderTblOptions() {
  const names = Object.keys(state.tableCounts || {}).sort().filter(hit);
  const sel = $('#tblSel');
  const prev = sel.value;
  sel.innerHTML = names.length
    ? names.map(t => `<option value="${esc(t)}">${esc(t)}（${state.tableCounts[t]} 行）</option>`).join('')
    : '<option value="">（无匹配）</option>';
  if (names.includes(prev)) sel.value = prev;
  renderTable();
}

function renderOnt() {
  const uri = $('#ontClass').value;
  const c = (ONT.classes || []).find(x => x.uri === uri);
  if (!c) { $('#ontBody').innerHTML = '<div class="empty">没有匹配的类</div>'; return; }
  const rows = (list) => list.map(p => `
    <tr><td><code>${esc(p.name)}</code></td><td>${esc(p.label)}</td>
      <td class="small">${esc(p.range || '')}</td>
      <td class="small" style="color:#6b8ba3">${esc(p.source_field || '—')}</td></tr>`).join('');
  $('#ontBody').innerHTML = `
    <div class="kv"><div class="k">类</div><div class="v">${esc(c.uri)} · ${esc(c.label)}</div>
      <div class="k">业务域</div><div class="v">${esc(c.domain || '—')}</div>
      <div class="k">说明</div><div class="v">${esc(c.comment || '—')}</div></div>
    <div class="note" style="margin-top:10px">数据属性 ${c.datatype_properties.length} · 对象属性 ${c.object_properties.length}</div>
    <div class="scroll" style="max-height:300px;margin-top:6px">
      <table><thead><tr><th>属性</th><th>中文</th><th>类型</th><th>源字段</th></tr></thead>
      <tbody>${rows(c.datatype_properties)}${rows(c.object_properties)}</tbody></table></div>`;
}

function renderRel() {
  const edges = (REL.edges || []).filter(e =>
    hit(e.from) || hit(e.to) || hit(e.relation) || hit(e.label));
  $('#relBody').innerHTML = edges.length ? `<table><thead><tr><th>起点</th><th>关系</th><th>终点</th></tr></thead><tbody>` +
    edges.map(e => `<tr><td>${esc(e.from)}</td>
      <td><code>${esc(e.relation)}</code><div class="small">${esc(e.label)}</div></td>
      <td>${esc(e.to || '—')}${e.comment ? `<div class="small">${esc(e.comment)}</div>` : ''}</td></tr>`).join('') +
    `</tbody></table>` : '<div class="empty">没有匹配的关系</div>';
}

async function renderTable() {
  const t = $('#tblSel').value;
  if (!t) { $('#tblBody').innerHTML = '<div class="empty">没有匹配的表</div>'; return; }
  const r = await api('/upstream/v1/tables/' + encodeURIComponent(t) + '?limit=20');
  const d = r.data;
  if (!d.available) { $('#tblBody').innerHTML = `<div class="warnbox">${esc(d.reason || '')}</div>`; return; }
  $('#tblBody').innerHTML = `
    <div class="note">${d.row_count} 行 · ${d.columns.length} 列 ${d.note ? '· ' + esc(d.note) : ''}</div>
    <div class="scroll" style="max-height:260px;margin-top:6px">${table(d.rows || [])}</div>
    <div class="note" style="margin-top:8px">建表语句（来自 create-database.sql）</div>
    <pre style="margin-top:4px">${esc(d.ddl || '—')}</pre>`;
}

$('#assetSearch').oninput = () => {
  SEARCH.q = $('#assetSearch').value.trim();
  renderOntOptions(); renderTblOptions(); renderRel();
};
$('#modeFuzzy').onclick = () => setMode('fuzzy');
$('#modeExact').onclick = () => setMode('exact');
function setMode(m) {
  SEARCH.mode = m;
  $('#modeFuzzy').classList.toggle('on', m === 'fuzzy');
  $('#modeExact').classList.toggle('on', m === 'exact');
  renderOntOptions(); renderTblOptions(); renderRel();
}
$('#ontClass').onchange = renderOnt;
$('#tblSel').onchange = renderTable;

/* ---------- 左侧栏收起 ---------- */
function initNavToggle() {
  const btn = document.querySelector('#navToggle');
  if (!btn) return;
  btn.onclick = () => {
    const shell = document.querySelector('.shell');
    const on = shell.classList.toggle('collapsed');
    btn.textContent = on ? '»' : '« 收起';
    btn.title = on ? '展开侧栏' : '收起侧栏';
  };
}


/* ---------- 统一证据卡片（人话优先，技术细节折叠） ---------- */
function evConclusion(ev) {
  const st = (ev.steps || [])[0] || {};
  const cap = (ev.capability || {}).type || '';
  const rows = st.rows;
  if (cap === 'BASIC_RULE') return '这一步做了判定，结论见上一层的结论区';
  if (cap === 'BASIC_METRIC') return '这一步算出了一个数值';
  if (rows !== undefined && rows !== null) return `这一步查到了 ${rows} 条记录`;
  return '这一步执行完成';
}

function evWhat(ev) {
  const cap = (ev.capability || {}).type || '';
  const st = (ev.steps || [])[0] || {};
  const tbl = (st.table || '').split(':').pop();
  if (cap === 'RELATIONAL_SEMANTIC_QUERY') return `去「${zhTable(tbl)}」按条件取数`;
  if (cap === 'BASIC_RULE') return '按业务规则判真假';
  if (cap === 'BASIC_METRIC') return '按公式算一个数';
  if (cap === 'GRAPH_QUERY') return '顺着关系一层层找';
  if (cap === 'DOCUMENT_RETRIEVAL') return '在文档里找相关段落';
  return '执行了一次处理';
}

async function humanEvidence(ref, box, opts) {
  opts = opts || {};
  if (!box) return;
  box.innerHTML = '<div class="empty">读取证据…</div>';
  const r = await api('/d/v1/evidence/' + encodeURIComponent(ref));
  if (r.status !== 200) {
    box.innerHTML = `<div class="warnbox">没取到这份证据（${r.status}）</div>`;
    return;
  }
  const ev = r.data || {};
  const st = (ev.steps || [])[0] || {};
  const cap = ev.capability || {};
  const asset = ev.asset || {};
  const up = ev.upstream || {};
  const principal = (ev.principal || {}).user_id || '—';

  const when = (ev.executed_at || ev.created_at || '').replace('T', ' ').slice(0, 19);

  box.innerHTML = `
    <div class="evcard">
      <div class="evhead">
        <span class="evbadge">凭据</span>
        <b>${esc(opts.title || '这一步的完整记录')}</b>
        ${opts.onBack ? '<button class="copybtn" onclick="__evBack()">← 返回</button>' : ''}
        <button class="copybtn" onclick="copyText('${esc(ev.evidence_id || '')}')">复制编号</button>
      </div>
      <div class="evsum">${esc(evWhat(ev))}${st.duration_ms !== undefined ? `，用了 ${st.duration_ms} 毫秒` : ''}。</div>

      <div class="evgrid">
        <div><span class="evk">谁发起的</span><span class="evv">业务人员</span></div>
        <div><span class="evk">什么时候</span><span class="evv">${esc(when || '—')}</span></div>
        <div><span class="evk">做了什么</span><span class="evv">${esc(plainCap(cap.type))}</span></div>
        <div><span class="evk">查的对象</span><span class="evv">${esc(zhAsset(asset.id))}</span></div>
        <div><span class="evk">数据时点</span><span class="evv">${esc(String((ev.data_snapshot || {}).as_of || '未提供').replace('T', ' ').slice(0, 16))}</span></div>
        <div><span class="evk">用了哪些规则</span><span class="evv">${(ev.rules_applied || []).length ? (ev.rules_applied || []).map(r => esc(plainRule(r))).join('、') : '没有额外规则'}</span></div>
        <div><span class="evk">一共几步</span><span class="evv">${(ev.steps || []).length} 步</span></div>
        <div><span class="evk">能不能复核</span><span class="evv">能（凭下面的编号再查一次）</span></div>
      </div>

      ${up.b1_class || (up.c1_tables || []).length ? `
        <div class="evsect">用到了哪些资料</div>
        <div class="evtags">
          ${up.b1_class ? `<span class="evtag">业务对象 ${esc(zhAsset(up.b1_class))}</span>` : ''}
          ${(up.c1_tables || []).map(t => `<span class="evtag">表 ${esc(zhTable(t))}</span>`).join('')}
          ${(up.b2_assets || []).length ? '<span class="evtag">用了标准的算法口径</span>' : ''}
        </div>` : ''}

      <div class="evsect">以后怎么复核</div>
      <div class="evsum" style="margin:0">
        任何时候说出凭据号 <code>${esc(ev.evidence_id || '')}</code>，都能调出这一页；
        把同样的问题再问一次，如果算出来的结果一样，说明这次结论是可复核的。
      </div>

      <details class="evdetail">
        <summary>给技术同事看的明细（业务同学可以跳过）</summary>
        <pre>${esc(JSON.stringify(ev, null, 2))}</pre>
      </details>
    </div>`;
}


const ITEM_CN = {'COMP_CHIP_X1':'芯片','COMP_BOARD_A':'主板','COMP_CASE_A':'外壳','COMP_TESTKIT':'测试工装',
                 'COMP_PANEL_C':'面板','COMP_CHIP_X1_ALT':'替代芯片'};
const WC_CN = {'WC_SMT_01':'SMT-01 贴片','WC_ASM_01':'组装线-01','WC_TEST_01':'测试线-01',
               'WC_PACK_01':'包装线-01','WC_MANUAL_01':'手工替代线'};
const ASSET_CN = {'supplychain.customer_order':'客户订单','supplychain.finished_item':'成品 A100',
                  'supplychain.work_order':'生产工单','supplychain.material':'物料主数据',
                  'supplychain.supplier':'供应商','supplychain.work_center':'工作中心'};
const CALC_CN = {
  '物料':'需求 = 目标数量 × BOM 用量 ×（1 + 损耗）；可用 = 库存 + 在途 − 预留',
  '工作中心':'负荷 = 准备工时 + 单位工时 × 数量',
  '成品':'可用 = 现存 − 已预留'
};
const RULE_CN = {
  'rule.available':'可用量规则：可用 = 现存 − 已预留',
  'rule.no_double_commit':'重复承诺校验：同一批货不能承诺两次',
  'rule.priority_downgrade_cost':'降级成本优先：先比延期代价，再选方案',
  'rule.moq.min_batch':'最小批量：投产数量不低于最小批量',
  'rule.atp':'ATP 承诺规则：可用量 + 最早完工 ≤ 客户需求日'
};
function itemCn(x){ return ITEM_CN[x] || zhAsset(x) || x; }

function chainLayers(res){
  const data = (res && res.data) || {};
  const gb = data.gaps_basis || {};
  const L = [];
  if (gb.base_qty != null) L.push({t:'订单与需求', f:[`目标 ${gb.base_qty} 台`], w:'按你这次给的数量重算'});
  if (gb.fg_available != null) L.push({t:'成品可用', f:[`现货可用 ${gb.fg_available} 台`], w:`还需要投产 ${gb.produce_qty != null ? gb.produce_qty : '—'} 台`});
  const gaps = (data.gaps || []).filter(g => Number(g.gap) > 0);
  if (gaps.length) L.push({t:'物料缺口（按 BOM 展开）', f:gaps.slice(0,5).map(g => `${itemCn(g.item)} ${g.gap}`),
                           w:`合计缺口 ${gb.total_gap != null ? gb.total_gap : '—'}，按单位用量与损耗折算`});
  if (gb.earliest_arrival) L.push({t:'到料时间', f:[`最早 ${gb.earliest_arrival} 到`], w:'按在途预计到货日，早于需求日才可承诺'});
  if (data.can_commit != null || data.gap != null) {
    L.push({t:'订单与需求', f:['按原交期判断'], w:'看现货与在途能否覆盖需求'});
    if (data.gap != null) L.push({t:'缺口', f:[`还差 ${data.gap} 件`], w:'可用不足，需要补料或调整排产'});
    if (data.earliest) L.push({t:'最早可承诺', f:[`${data.earliest}`], w:'按补料后的排产计算'});
    L.push({t:'结论', concl:true,
            f:[data.can_commit === false ? '不能按原交期交付' : '可以按原交期交付'],
            w:'交付承诺校验结论'});
    return L;
  }
  const inp = (data.confidence_basis || {}).inputs || {};
  if (inp.singleSource != null || inp.onTimeRate != null) {
    const f = [];
    if (inp.singleSource != null) f.push(`单一来源：${inp.singleSource ? '是' : '否'}`);
    if (inp.onTimeRate != null) f.push(`供应商准时率 ${(Number(inp.onTimeRate)*100).toFixed(0)}%`);
    L.push({t:'供应风险', f, w:'单一来源、准时率偏低会降低把握'});
  }
  const load = data.load || [];
  if (load.length) {
    const top = load.slice().sort((a,b) => (b.hours/b.daily_capacity) - (a.hours/a.daily_capacity))[0];
    L.push({t:'产能', f:[`${WC_CN[top.work_center] || zhAsset(top.work_center) || top.work_center} 负荷 ${top.hours} 小时 / 日产能 ${top.daily_capacity} 小时`],
            w: top.hours > top.daily_capacity ? '超过日产能，需要加班' : '未超日产能，按标准排产'});
  }
  if (data.commitment) {
    L.push({t:'业务规则', f:['ATP 承诺规则：可用量 + 最早完工 ≤ 客户需求日'], w:'先扣现货，再按 BOM 展开；满足才给承诺日'});
    const cm = data.commitment;
    L.push({t:'结论', concl:true,
            f:[`${cm.date || '待定'} · ${cm.type || '—'} · 把握 ${cm.confidence != null ? cm.confidence + '%' : '—'} · 风险 ${cm.risk || '—'}`],
            w:'这就是回答里给你的交付结论'});
  }
  return L;
}

let __chainCtx = null;
function __chainBack(){ const box = $('#chatEvidence'); if (box) box.innerHTML = '<div class="empty">还没有选中证据</div>'; }
async function __showRaw(){
  const raw = $('#chainRaw'); if (!raw) return;
  if (raw.style.display !== 'none') { raw.style.display = 'none'; return; }
  if (__chainCtx && __chainCtx.refs && __chainCtx.refs.length) {
    const parts = [];
    for (const ref of __chainCtx.refs) {
      const r = await api('/d/v1/evidence/' + encodeURIComponent(ref));
      parts.push(`<div class="small" style="margin:6px 0 2px">${esc(ref)}</div><pre>${esc(JSON.stringify(r.data || {}, null, 2))}</pre>`);
    }
    raw.innerHTML = parts.join('');
  }
  raw.style.display = 'block';
}
async function __verifyChain(refs){
  let ok = 0;
  for (const ref of refs) {
    const r = await api('/d/v1/evidence/' + encodeURIComponent(ref) + '/verify');
    if (r.status === 200 && r.data && r.data.matches) ok++;
  }
  const el = $('#chainVerify');
  if (el) el.innerHTML = `<span class="${ok === refs.length ? 'badgeok' : 'badgewarn'}">复核 ${ok}/${refs.length} 一致</span>`;
}

async function showChain(res, refs){
  const box = $('#chatEvidence'); if (!box) return;
  const layers = chainLayers(res);
  __chainCtx = { res, refs };
  const flow = ['需求','成品','物料','到料','供应','产能','规则','结论'];
  let asOf = '未提供';
  if (refs.length) {
    const first = await api('/d/v1/evidence/' + encodeURIComponent(refs[0]));
    asOf = String(((first.data || {}).data_snapshot || {}).as_of || '未提供').replace('T',' ').slice(0,16);
  }
  if (!layers.length) {
    box.innerHTML = `<div class="evcard">
      <div class="evhead"><span class="evbadge">依据</span><b>这次用了 ${refs.length} 份凭据</b>
      <button class="copybtn" onclick="__chainBack()">← 返回</button></div>
      <div class="evsum">点任一份可以看这一步查了什么、用了哪份资料。</div>
      ${refs.map((ref, i) => `<div class="step" onclick="loadEvidence('${esc(ref)}','#chatEvidence')">
        <span class="idx">${i+1}</span><span class="cap"><code style="font-size:11px">${esc(ref)}</code>
        <div class="small">点开看这一步</div></span><span class="ms">看依据 →</span></div>`).join('')}
      <div class="verbar"><span>数据时点 ${esc(asOf)}</span><span>凭据编号 ${esc(refs[0]||'—')}</span></div>
    </div>`;
    return;
  }
  box.innerHTML = `<div class="evcard">
    <div class="evhead"><span class="evbadge">依据</span><b>这条回答是怎么来的</b>
      <button class="copybtn" onclick="__chainBack()">← 返回</button>
      <button class="copybtn" onclick="copyText('${esc(refs[0]||'')}')">复制编号</button></div>
    <div class="chainflow">${flow.map((x,i) => `<span class="cfstep ${i < layers.length ? 'on' : ''}">${x}</span>` + (i < flow.length-1 ? '<span class="cfarrow">›</span>' : '')).join('')}</div>
    ${layers.map((l,i) => `<div class="layer ${l.concl ? 'concl' : ''}">
      <div class="ln">${i+1}</div><div class="lc"><div class="lt">${esc(l.t)}</div>
      ${(l.f||[]).map(x => `<div class="lf">${esc(x)}</div>`).join('')}
      ${l.w ? `<div class="lw">为什么：${esc(l.w)}</div>` : ''}</div></div>`).join('')}
    <div class="verbar"><span>数据时点 ${esc(asOf)}</span><span>规则：ATP 承诺 / BOM 展开</span>
      <span id="chainVerify">复核中…</span><span>步骤 ${layers.length}</span>
      <span>凭据编号 ${esc(refs[0]||'—')}</span></div>
    <div style="margin-top:7px"><button class="copybtn" onclick="__openGraph()">看关系图</button>
      <button class="copybtn" onclick="__openProv()">看谱系</button>
      <button class="copybtn" onclick="__showRaw()">查看技术明细</button></div>
    <div id="chainRaw" style="display:none"></div>
  </div>`;
  __verifyChain(refs);
}


async function __openGraph(){
  const ctx = __chainCtx || {};
  const res = await api('/d/v1/graph', {evidence_ids: ctx.refs || [],
                                        data: ((ctx.res || {}).data) || null,
                                        title: ctx.title || '这条结论'});
  if (res.status !== 200) { alert('生成关系图失败：' + res.status); return; }
  __drawGraph(res.data);
}
window.__graphData = null;
function __downloadGraph(){
  const g = window.__graphData; if (!g) return;
  const blob = new Blob([JSON.stringify(g, null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = (g.graph_id || 'business_graph') + '.json';
  a.click(); URL.revokeObjectURL(a.href);
}
function __layerOf(n){
  const order = ['订单与需求','成品','业务对象','物料','工作中心','业务规则','decision'];
  return order.includes(n.type) ? order.indexOf(n.type) : 2;
}
function __drawGraph(g){
  window.__graphData = g;
  const order = ['订单与需求','成品','业务对象','物料','工作中心','业务规则','decision'];
  const label = {'订单与需求':'需求','成品':'成品','业务对象':'对象','物料':'物料',
                 '工作中心':'产能','业务规则':'规则','decision':'结论'};
  const rows = {}; order.forEach(k => rows[k] = []);
  (g.nodes || []).forEach(n => { const k = order.includes(n.type) ? n.type : '业务对象'; (rows[k] = rows[k] || []).push(n); });
  const W = 188, H = 56, GAPX = 20, GAPY = 24, PAD = 28, LBL = 84;
  const maxRow = Math.max(1, ...Object.values(rows).map(r => r.length));
  const svgW = LBL + PAD * 2 + maxRow * (W + GAPX);
  const usedRows = order.filter(k => (rows[k] || []).length);
  const svgH = PAD * 2 + usedRows.length * (H + GAPY);
  const pos = {};
  let y = PAD, svg = `<svg id="gsvg" width="${svgW}" height="${svgH}" xmlns="http://www.w3.org/2000/svg">
    <defs><marker id="ga" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 z" fill="#3d5568"/></marker>
    <marker id="gb" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 z" fill="#5aa9e6"/></marker></defs>`;
  usedRows.forEach((k, li) => {
    svg += `<circle cx="18" cy="${y + H/2}" r="11" fill="#17324a" stroke="#2e6c8f"/>
      <text x="18" y="${y + H/2 + 4}" text-anchor="middle" fill="#bfe3ff" font-size="11" font-weight="700">${li+1}</text>
      <text x="34" y="${y + H/2 + 4}" fill="#6b7d8f" font-size="11">${esc(label[k] || k)}</text>`;
    (rows[k] || []).forEach((n, i) => {
      const x = LBL + PAD + i * (W + GAPX);
      pos[n.id] = {x, y, w:W, h:H, n};
      const fill = n.type === 'decision' ? '#173026' : '#16212b';
      const stroke = n.type === 'decision' ? '#2f6b52' : '#22303d';
      const parts = String(n.content || '').split(' · ');
      const line1 = (parts[0] || '').slice(0, 20);
      const line2 = parts.slice(1).join(' · ').slice(0, 24);
      svg += `<g class="gnode" data-id="${esc(n.id)}" onclick="__graphPick('${esc(n.id)}')">
        <rect x="${x}" y="${y}" width="${W}" height="${H}" rx="9" fill="${fill}" stroke="${stroke}"/>
        <text x="${x+10}" y="${y+19}" fill="#e8eef4" font-size="11.5" font-weight="700">${esc(line1)}</text>
        <text x="${x+10}" y="${y+34}" fill="#9fb0c0" font-size="10">${esc(line2)}</text>
        <text x="${x+10}" y="${y+47}" fill="#6b7d8f" font-size="9.5">${esc(n.type)}</text></g>`;
    });
    y += H + GAPY;
  });
  const byId = {}; (g.nodes||[]).forEach(n => byId[n.id] = n);
  svg += '<g id="gedges" style="display:none">';
  (g.edges || []).forEach(e => {
    const a = pos[e.source_id], b = pos[e.target_id];
    if (!a || !b) return;
    const toDecision = b.n.type === 'decision';
    const la = __layerOf(a.n), lb = __layerOf(b.n);
    // 只画相邻层与指向结论的边，跨层长线不画，避免糊成一团
    if (!toDecision && Math.abs(la - lb) > 1) return;
    const x1 = a.x + a.w/2, y1 = a.y + a.h, x2 = b.x + b.w/2, y2 = b.y;
    svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${toDecision ? '#5aa9e6' : '#3d5568'}"
      stroke-width="${toDecision ? 1.8 : 1.2}" opacity="${toDecision ? 0.95 : 0.3}" marker-end="url(#${toDecision ? 'gb' : 'ga'})"/>`;
  });
  svg += '</g></svg>';
  const ov = document.createElement('div');
  ov.className = 'graphoverlay';
  ov.innerHTML = `<div class="ghead"><b>关系图 · 分层</b>
      <span class="small">${(g.stats||{}).nodes||0} 个对象 · ${(g.stats||{}).edges||0} 条关系 · 步序 1→7</span>
      <span style="flex:1"></span>
      <button class="copybtn" onclick="const e=document.getElementById('gedges'); if(e){e.style.display = e.style.display==='none' ? 'block':'none'; this.textContent = e.style.display==='none' ? '显示连线':'隐藏连线';}">显示连线</button>
      <button class="copybtn" onclick="__downloadGraph()">下载图谱 JSON（Semantica 可用）</button>
      <button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div class="gbody"><div class="gcanvas">${svg}</div><div class="gdetail" id="gdetail">点任意节点，右侧看它的业务含义、原始数据、规则与来源。</div></div>
    <div class="glegend"><span>默认不画线：看层级与步序 1→7</span><span>需要时点「显示连线」</span><span>点节点看原始数据/规则/来源</span></div>`;
  document.body.appendChild(ov);
}
function __graphPick(id){
  const g = window.__graphData || {};
  const n = (g.nodes || []).find(x => x.id === id);
  const el = document.getElementById('gdetail');
  if (!n || !el) return;
  const refs = g.refs || [];
  const assetOf = r => (r.asset || '').replace('asset:', '');
  const assets = Array.from(new Set(refs.map(r => `${ASSET_CN[assetOf(r)] || assetOf(r)}@${r.version || ''}`)));
  const when = String(refs[0] && refs[0].as_of || '—').replace('T', ' ').slice(0, 16);
  const srcLine = refs.length
    ? `本次执行证据 · ${esc(assets.join('、'))} · 数据时点 ${esc(when)}`
    : '来源：—';
  const ruleId = (n.id || '').split(':').slice(1).join(':');
  const ruleText = RULE_CN[ruleId] || (n.type === '业务规则' ? n.content : '');
  const parts = String(n.content || '').split(' · ');
  el.innerHTML = `<div style="font-weight:700;color:#e8eef4;font-size:13px;margin-bottom:6px">${esc(parts[0] || n.content)}</div>
    <div class="small">${esc(n.type)}</div>
    ${n.type !== '业务规则' && parts.length > 1 ? `<div style="margin-top:8px"><b style="color:#cfe3f2">业务数据</b>
      <div>${parts.slice(1).map(esc).join(' · ')}</div></div>` : ''}
    ${CALC_CN[n.type] ? `<div style="margin-top:8px"><b style="color:#cfe3f2">口径</b><div>${esc(CALC_CN[n.type])}</div></div>` : ''}
    ${ruleText ? `<div style="margin-top:8px"><b style="color:#cfe3f2">业务规则</b><div>${esc(ruleText)}</div></div>` : ''}
    ${n.type === 'decision' ? `<div style="margin-top:8px"><b style="color:#cfe3f2">怎么判的</b>
      <div>${esc(n.properties.reasoning || '')}</div>
      <div class="small">结论：${esc(n.properties.outcome || '')}</div></div>` : ''}
    <div style="margin-top:10px"><b style="color:#cfe3f2">来源（可复查）</b><div class="small" style="margin-top:3px">${srcLine}</div>
      <details style="margin-top:6px"><summary class="small" style="cursor:pointer">技术明细</summary>
        <div class="small" style="margin-top:4px">${refs.map(r => esc(r.evidence_id) + ' · ' + esc(r.capability || '')).join('<br>')}</div>
      </details></div>`;
}
function __provLanes(res){
  const data=(res&&res.data)||{}; const gb=data.gaps_basis||{};
  const entity=[];
  if(gb.base_qty!=null) entity.push({t:'订单与成品',m:`目标 ${gb.base_qty} 台 · 现货 ${gb.fg_available ?? '—'} 台`});
  if((data.gaps||[]).length) entity.push({t:'物料与库存',m:`${(data.gaps||[]).length} 类缺口 · 合计 ${gb.total_gap ?? '—'}`});
  if((data.load||[]).length) entity.push({t:'供应与产能',m:`${(data.load||[]).length} 个工作中心负荷`});
  if(data.commitment) entity.push({t:'规则与结论',m:`${data.commitment.date} · ${data.commitment.type} · ${data.commitment.confidence}%`});
  const acts=[{t:'执行任务',m:'校验 → 取数 → 计算'},{t:'缺口计算',m:'BOM 展开'},{t:'到料核算',m:'在途预计'},{t:'承诺判定',m:'ATP 规则'}];
  return {agent:[{t:'业务人员',m:'发起提问'},{t:'D/E 执行服务',m:'校验/计算/出证据'},{t:'G1 授权',m:'租户/范围/角色'}], acts, entity};
}
async function __openProv(){
  const ctx=__chainCtx||{}; const lanes=__provLanes(ctx.res||{});
  const refs=(ctx.refs||[]); const evs=[];
  for(const ref of refs){ const r=await api('/d/v1/evidence/'+encodeURIComponent(ref)); if(r.status===200) evs.push(r.data); }
  const blk=x=>`<div class="provblk"><b>${esc(x.t)}</b><span>${esc(x.m)}</span></div>`;
  const stepRows=(ctx.res.steps||[]).map((x,i)=>`<div>${i+1}. ${esc(x.id)} · ${esc(x.status)} · ${esc(x.execution_id||'')}</div>`).join('');
  const evRows=evs.map(e=>`<div>${esc(e.evidence_id)} · ${esc((e.asset||{}).id||'')}@${esc((e.asset||{}).version||'')} · 时点 ${esc(((e.data_snapshot||{}).as_of)||'—')}
    <div style="color:#6b7d8f">规则：${esc(((e.rules_applied||[]).map(r=>r.id).join('、'))||'—')}</div></div>`).join('');
  const ov=document.createElement('div');
  ov.className='graphoverlay';
  ov.innerHTML=`<div class="ghead"><b>PROV-O 谱系 · 分层</b>
      <span class="small">谁参与 / 做了什么 / 用了什么数据</span><span style="flex:1"></span>
      <button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div style="padding:14px 18px;overflow:auto">
      <div class="provlane agent"><h4>Agent · 谁参与</h4><div class="provrow">${lanes.agent.map(blk).join('')}</div></div>
      <div class="provlane activity"><h4>Activity · 做了什么（按顺序）
        <button class="copybtn" onclick="const d=this.closest('.provlane').querySelector('.provdetail'); if(d){d.hidden=!d.hidden}">展开/收起</button></h4>
        <div class="provrow">${lanes.acts.map(blk).join('')}</div>
        <div class="provdetail" hidden>${stepRows || '本次没有拆步记录'}</div></div>
      <div class="provlane entity"><h4>Entity · 用了什么数据
        <button class="copybtn" onclick="const d=this.closest('.provlane').querySelector('.provdetail'); if(d){d.hidden=!d.hidden}">展开/收起</button></h4>
        <div class="provrow">${lanes.entity.map(blk).join('')}</div>
        <div class="provdetail" hidden>${evRows || '没有证据号'}</div></div>
      <div class="note" style="margin-top:8px">点每层「展开/收起」看具体步骤与数据来源；来源含资产版本、数据时点、规则。</div>
    </div>`;
  document.body.appendChild(ov);
}

function __money(v){ return v==null ? '—' : String(v); }
function __itemLabel(id){
  const m = {COMP_CHIP_X1:'芯片', COMP_BOARD_A:'主板', COMP_CASE_A:'结构件', COMP_TESTKIT:'测试套件',
             COMP_CHIP_X1_ALT:'替代芯片', FG_A100:'A100 网关', FG_B200:'B200 控制器'};
  return m[id] || id;
}
function __renderTrace(d){
  const res=d.result||{}, data=res.data||{}, intent=((d.llm||{}).intent||{});
  const plan=intent.plan || (d.understood||{}).intent || '按业务问题选择了一条受控处理路径';
  const steps=res.steps||[];
  const stepHtml=steps.length?steps.map((x,i)=>`<div class="tstep"><span>${i+1}</span> ${esc(__toolLabel(x.capability||x.id))} <em>${x.status==='SUCCESS'?'完成':esc(x.status||'')}</em></div>`).join(''):'<div class="tstep"><span>1</span> 直接查数/算数 <em>完成</em></div>';
  const cm=data.commitment||{};
  const gaps=(data.gaps||[]).filter(g=>Number(g.gap)>0);
  const basis=data.gaps_basis||{};
  const calc=[];
  if(basis.base_qty!=null && basis.fg_available!=null && basis.produce_qty!=null){
    calc.push(`需生产 = 新数量 ${__money(basis.base_qty)} − 成品可用 ${__money(basis.fg_available)} = <b>${__money(basis.produce_qty)}</b> 件`);
  }
  if(gaps.length){
    const sum=gaps.reduce((a,g)=>a+Number(g.gap||0),0);
    calc.push(`物料总缺口 = ${gaps.map(g=>__money(g.gap)).join(' + ')} = <b>${sum.toFixed(1)}</b> 件`);
  }
  if(basis.earliest_arrival) calc.push(`补料最早到货 ${esc(basis.earliest_arrival)} → 承诺日按此推定为 <b>${esc(cm.date||'—')}</b>`);
  if(data.over_by) calc.push(`重复承诺校验：超量 ${__money(data.over_by)} 件，先处理重复承诺再谈交期`);
  if(cm.confidence!=null) calc.push(`方案把握 ${__money(cm.confidence)}%、风险 ${esc(cm.risk||'—')}（按缺口、到料与产能负荷综合判断）`);
  return `<div class="tracebox">
    <div class="tblock"><b>① 理解</b><p>${esc(plan)}</p></div>
    <div class="tblock"><b>② 查了什么</b>${stepHtml}</div>
    <div class="tblock"><b>③ 关键数据</b><p>成品可用 ${__money(data.available)} 件；新数量 ${__money(basis.base_qty)} 件；需生产 ${__money(basis.produce_qty)} 件；最早到货 ${esc(basis.earliest_arrival||'—')}</p>
      ${gaps.length?`<p>缺料：${gaps.map(g=>`${esc(__itemLabel(g.item))} 缺 ${__money(g.gap)}`).join('；')}</p>`:''}</div>
    <div class="tblock"><b>④ 怎么算的</b>${calc.length?calc.map(x=>`<p>${x}</p>`).join(''):'<p>按固定流程汇总查询结果，没有额外推断。</p>'}</div>
    <div class="tblock"><b>⑤ 结论</b><p>${esc((d.brief||{}).conclusion || d.text || '—')}</p></div>
    <details><summary>技术明细</summary><pre>${esc(JSON.stringify({intent: intent, steps: steps, data: data}, null, 2))}</pre></details>
  </div>`;
}
async function __showTurn(id, ov){
  const r=await api('/demo/v1/history/'+encodeURIComponent(id));
  const t=r.data||{}, p=t.payload||{};
  ov.innerHTML=`<div class="ghead"><b>对话详情</b><span style="flex:1"></span>
    <button class="copybtn" onclick="__openHistory()">返回列表</button>
    <button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div class="decbody">
      <div class="tblock"><b>问题</b><p>${esc(t.question||'')}</p></div>
      <div class="tblock"><b>助手回答</b><p>${esc(p.text||t.answer||'')}</p></div>
      ${__renderTrace(p)}
    </div>`;
}
async function __openHistory(){
  document.querySelectorAll('.graphoverlay').forEach(x=>x.remove());
  const ov=document.createElement('div'); ov.className='graphoverlay';
  ov.innerHTML=`<div class="ghead"><b>历史对话</b><span class="small">点一条看完整问题、回答和演算过程</span><span style="flex:1"></span>
    <button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div class="declist"><div class="empty">加载中…</div></div>`;
  document.body.appendChild(ov);
  const r=await api('/demo/v1/history?limit=30');
  const items=(r.data||{}).items||[];
  const list=ov.querySelector('.declist');
  if(!items.length){ list.innerHTML='<div class="empty">还没有历史对话；先问一句。</div>'; return; }
  list.innerHTML=items.map(x=>`<button class="decrow" onclick="__showTurn('${esc(x.turn_id)}', this.closest('.graphoverlay'))">
    <b>${esc(x.question)}</b><span class="small">${esc((x.answer||'').slice(0,60))}</span><span class="small">${esc(x.created_at||'')}</span></button>`).join('');
}
async function __openDecisions(){
  const r = await api('/d/v1/decisions?limit=20');
  const items = (r.data && r.data.items) || [];
  const ov = document.createElement('div');
  ov.className = 'graphoverlay';
  if (!items.length) {
    ov.innerHTML = `<div class="ghead"><b>历史决策</b><span style="flex:1"></span>
      <button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
      <div class="declist"><div class="empty">还没有历史决策；先问一次场景问题。</div></div>`;
    document.body.appendChild(ov); return;
  }
  ov.innerHTML = `<div class="ghead"><b>历史决策</b><span class="small">最近 ${items.length} 条 · 点一条回放</span>
      <span style="flex:1"></span><button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div class="declist">${items.map(x => `<div class="decitem" onclick="__replayDecision('${esc(x.decision_id)}')">
      <div class="dt">${esc(x.outcome || '')}</div>
      <div class="dm">置信度 ${esc(String(x.confidence ?? '—'))}% · 风险 ${esc(x.risk || '—')} · 凭据 ${esc(String(x.evidence_count))} 份 · ${esc((x.created_at || '').replace('T',' ').slice(0,16))}</div>
    </div>`).join('')}</div>`;
  document.body.appendChild(ov);
}
async function __replayDecision(id){
  const r = await api('/d/v1/decisions/' + encodeURIComponent(id));
  if (r.status !== 200 || !r.data || !r.data.graph) { alert('回放失败：' + r.status); return; }
  document.querySelectorAll('.graphoverlay').forEach(x => x.remove());
  __drawGraph(r.data.graph);
}


function __shortId(x){ return String(x||'').replace(/^exe_/,'').slice(0,10); }
function __toolLabel(id){
  const m = {RELATIONAL_SEMANTIC_QUERY:'查订单/库存', BASIC_METRIC:'算指标', BASIC_RULE:'校验规则',
             GRAPH_QUERY:'查关系', DOCUMENT_RETRIEVAL:'查文件',
             query_orders:'查订单', metric:'算指标', order_chain:'查订单链路', risk_rule:'校验交期规则'};
  return m[id] || id || '步骤';
}
function __toolCard(res, refs){
  const steps=(res.steps||[]);
  const bad=steps.filter(x=>x.status && x.status!=='SUCCESS').length;
  const stLabel = st => ({SUCCESS:'成功', EMPTY:'空结果', FAILED:'失败', PARTIAL:'部分成功'}[st] || st || '');
  const rows=steps.map((x,i)=>`<div class="trow"><span class="tstat ${esc(x.status||'')}">${x.status==='SUCCESS'?'✓':x.status==='EMPTY'?'○':'!'}</span>
    ${i+1}. ${esc(__toolLabel(x.capability || x.id))} <span class="tsub">${esc(stLabel(x.status))}</span></div>`).join('')
    || `<div class="trow">直接查数/算数</div>`;
  return `<div class="toolcard"><div class="thead" onclick="this.parentElement.classList.toggle('open')">▸ 这次查了 ${steps.length||1} 步${bad?' · 有 '+bad+' 步未成功':''}</div>
    <div class="tbody">${rows}<div class="tsub" style="margin-top:4px">证据 ${refs.length} 份；点右侧「依据」看链条</div></div></div>`;
}
function __citations(refs){
  if(!refs.length) return '';
  return `<div class="citebar">依据：${refs.map((r,i)=>`<span class="cite" onclick="__gotoLayer(${i})">${i+1}</span>`).join(' ')}</div>`;
}
function __followups(data){
  let qs=[];
  const opts=(data.options||[]).map(o=>o.name).filter(Boolean);
  if(opts.length) qs.push(`如果走「${opts[0]}」呢？`);
  const gaps=(data.gaps||[]).filter(g=>Number(g.gap)>0);
  if(gaps.some(g=>String(g.item||'').includes('CHIP'))) qs.push('换替代芯片呢？');
  if(data.commitment) qs.push('如果只做 300 台呢？');
  if(!qs.length) qs=['这张订单的缺口呢？','有没有相关规则？'];
  qs=qs.slice(0,3);
  return `<div class="followups">${qs.map(q=>`<span class="fq" onclick="askSample('${esc(q)}')">${esc(q)}</span>`).join('')}</div>`;
}
function __gotoLayer(i){
  const box=document.querySelector('#chatEvidence');
  if(!box) return;
  const layers=box.querySelectorAll('.layer');
  const el=layers[i];
  if(!el) return;
  el.scrollIntoView({block:'center', behavior:'smooth'});
  el.classList.add('flash');
  setTimeout(()=>el.classList.remove('flash'), 1600);
}
async function __typeInto(el, text){
  if(!el) return;
  el.textContent='';
  const step=Math.max(6, Math.ceil(text.length/12));
  for(let i=0;i<text.length;i+=step){
    el.textContent=text.slice(0,i+step);
    await new Promise(r=>setTimeout(r,16));
  }
}


async function __streamAsk(q, cb){
  const resp = await fetch('/demo/v1/ask/stream', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({question:q, user:'u_manager'})
  });
  if (!resp.ok || !resp.body) throw new Error('stream unavailable');
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  let donePayload = null;
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    buf += decoder.decode(value, {stream:true});
    let idx;
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, idx); buf = buf.slice(idx + 2);
      let evt = 'message'; let data = '';
      block.split('\n').forEach(line => {
        if (line.startsWith('event:')) evt = line.slice(6).trim();
        else if (line.startsWith('data:')) data += line.slice(5).trim();
      });
      if (!data) continue;
      let obj; try { obj = JSON.parse(data); } catch (e) { continue; }
      if (evt === 'step' && cb.onStep) cb.onStep(obj);
      else if (evt === 'token' && cb.onToken) cb.onToken(obj.text || '');
      else if (evt === 'done') donePayload = obj;
    }
  }
  if (!donePayload) throw new Error('stream ended without done');
  return donePayload;
}


function __a4Esc(value){
  return String(value == null ? '' : value).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}
function __a4Kind(kind){
  const map = {
    B1_MODEL:'业务语义模型', B2_TERM:'业务术语', B2_METRIC:'业务指标', B2_RULE:'业务规则',
    B31_EXPERIENCE:'业务经验', B32_METHOD:'分析方法', B33_JUDGMENT:'判断规则',
    B34_DECISION:'决策逻辑', B35_ACTION:'行动知识', C1_RESOURCE:'数据资源', A5_MAPPING:'数据映射'
  };
  return map[kind] || kind || '业务资产';
}
function __a4Completeness(value){
  return {COMPLETE:'内容完整', LIMITED:'部分内容（受预算/权限/依赖限制）', PARTIAL:'部分内容'}[value] || value || '未知';
}
function __a4Warnings(list){
  const map = {LOCAL_STRUCTURE:'部分结构使用本地补充信息', TRUNCATED:'内容已按预算截断'};
  return (list || []).map(x => map[x] || x).join('；');
}
function __a4Detail(item){
  const c = item.content || {};
  const parts = [];
  if (c.definition) parts.push(`<p><b>定义：</b>${__a4Esc(c.definition)}</p>`);
  if (c.summary) parts.push(`<p><b>用途：</b>${__a4Esc(c.summary)}</p>`);
  if (c.aliases && c.aliases.length) parts.push(`<p><b>别名：</b>${__a4Esc(c.aliases.join('、'))}</p>`);
  if (c.formula) parts.push(`<p><b>计算口径：</b>${__a4Esc(c.formula)}</p>`);
  if (c.unit) parts.push(`<p><b>单位：</b>${__a4Esc(c.unit)}</p>`);
  if (c.population) parts.push(`<p><b>统计范围：</b>${__a4Esc(c.population)}</p>`);
  if (c.steps && c.steps.length) {
    const steps = c.steps.slice(0, 6).map(x => `${__a4Esc(x.id)} ${__a4Esc(x.objective || x.method || '')}`).join('；');
    parts.push(`<p><b>分析步骤（${c.steps.length} 步）：</b>${steps}</p>`);
  }
  if (c.sections && c.sections.length) {
    const text = c.sections.map(x => x.text).filter(Boolean).slice(0, 3).join('；');
    if (text) parts.push(`<p><b>内容摘要：</b>${__a4Esc(text)}</p>`);
  }
  if (!c.definition && !c.summary && !c.sections && item.resource_kind) {
    parts.push(`<p><b>资源类型：</b>${__a4Esc(item.resource_kind)}　<b>供给方式：</b>${__a4Esc(item.supply_mode || '已引用')}</p>`);
  }
  return parts.join('') || `<p>${__a4Esc(item.description || '已纳入本次上下文。')}</p>`;
}
function __a4RenderProbe(r){
  const out=document.getElementById('a4out'); if(!out) return;
  if(r.status!==200){ out.innerHTML=`<div class="a4warn">请求未成功（HTTP ${r.status}）：${__a4Esc((r.data && r.data.detail) || '请稍后再试')}</div>`; return; }
  const d=r.data||{}, body=d.body||{};
  if(d.action==='discover'){
    const items=body.items||[];
    out.innerHTML=`<div class="a4sum"><span class="a4badge">发现 ${items.length} 个授权资产</span><span class="a4badge">按用户与应用权限裁剪</span></div>`
      + `<div class="a4grid">` + items.map(x => `<div class="a4item"><h5><span class="a4kind">${__a4Esc(__a4Kind(x.kind))}</span>${__a4Esc(x.name||x.asset_id)}</h5>`
      + `<p>${__a4Esc(x.description || '已授权可见')}</p><p><b>状态：</b>${__a4Esc(x.status||'—')}　<b>领域：</b>${__a4Esc((x.domains||[]).join('、')||'—')}</p></div>`).join('') + `</div>`
      + `<details><summary>技术明细</summary><pre>${__a4Esc(JSON.stringify(body,null,2))}</pre></details>`;
    return;
  }
  if(d.action==='bundle'){
    const contents=body.contents||[];
    out.innerHTML=`<div class="a4sum"><span class="a4badge">${__a4Esc(__a4Completeness(body.completeness))}</span><span class="a4badge">共 ${contents.length} 项内容</span><span class="a4badge">${body.truncated?'已截断':'未截断'}</span></div>`
      + (body.warnings&&body.warnings.length?`<div class="a4warn">说明：${__a4Esc(__a4Warnings(body.warnings))}</div>`:'')
      + `<div class="a4grid">` + contents.map(c => `<div class="a4item"><h5><span class="a4kind">${__a4Esc(__a4Kind(c.asset_kind))}</span>${__a4Esc(c.label||'未命名')}</h5>${__a4Detail(c)}</div>`).join('') + `</div>`
      + `<p class="small" style="margin-top:8px">关联 ${ (body.relations||[]).length } 条；A4 按资产依赖与权限裁剪，不返回物理表列与 SQL。</p>`
      + `<details><summary>技术明细</summary><pre>${__a4Esc(JSON.stringify(body,null,2))}</pre></details>`;
    return;
  }
  const a=body.asset||{}, prof=body.professional||{};
  out.innerHTML=`<div class="a4sum"><span class="a4badge">${__a4Esc(__a4Kind(a.kind))}</span><span class="a4badge">${__a4Esc(a.status||'—')}</span><span class="a4badge">层级 ${__a4Esc(body.level||'—')}</span></div>`
    + `<div class="a4item"><h5>${__a4Esc(a.name||a.asset_id)}</h5><p>${__a4Esc(a.description||'')}</p>`
    + `<p><b>版本：</b>${__a4Esc(a.professional_version||a.package_version||'—')}　<b>生效版本：</b>${__a4Esc(a.lifecycle_revision||'—')}</p>`
    + (prof.title?`<p><b>专业内容：</b>${__a4Esc(prof.title)}</p>`:'')
    + `</div><details><summary>技术明细</summary><pre>${__a4Esc(JSON.stringify(body,null,2))}</pre></details>`;
}
async function __a4Probe(action, level, assets){
  const out=document.getElementById('a4out'); if(out) out.textContent='查询中，请稍候…';
  const r=await api('/demo/v1/a4-probe',{action:action, level:level, asset_ids:assets,
    asset_id:'ee2895d1e2b74bf4920d5dcb83389992'});
  __a4RenderProbe(r);
}
function __a4RenderE2E(r){
     const out=document.getElementById('a4out'); if(!out) return;
     if(r.status!==200){ out.innerHTML=`<div class="a4warn">执行请求未成功（HTTP ${r.status}）。</div>`; return; }
     const d=r.data||{}, res=d.result||{}, ev=d.evidence||{};
     const data=res.data||{}, rows=data.rows||[], c2=ev.c2||{};
     const ok = res.status==='SUCCESS';
     const resultText = rows.length ? rows.map(x=>Object.entries(x).map(([k,v])=>`${k} = ${v}`).join('，')).join('；') : '没有返回数据行';
     out.innerHTML=`<div class="a4sum"><span class="a4badge">${ok?'执行成功':'执行未成功'}</span><span class="a4badge">真实 A4 + C2</span></div>`
       + `<div class="a4grid"><div class="a4item"><h5>这次查了什么</h5><p><b>对象：</b>客户订单（customer-order）</p><p><b>操作：</b>计数（COUNT）</p><p><b>结果：</b>${__a4Esc(resultText)}</p></div>`
       + `<div class="a4item"><h5>执行情况</h5><p><b>状态：</b>${ok?'成功':'失败'}　<b>耗时：</b>${__a4Esc((res.meta||{}).duration_ms||'—')} ms</p>`
       + `<p><b>任务：</b>${__a4Esc(res.task_id||'—')}</p><p><b>执行编号：</b>${__a4Esc(res.execution_id||'—')}</p></div>`
       + `<div class="a4item"><h5>证据与范围</h5><p><b>证据编号：</b>${__a4Esc(ev.evidence_id||res.evidence_ref||'—')}</p>`
       + `<p><b>资产：</b>${__a4Esc((ev.asset||{}).id||'—')}</p><p><b>映射：</b>${__a4Esc(ev.mapping_id||'—')}</p>`
       + `<p><b>配置版本：</b>${__a4Esc(ev.config_ref||'—')}　<b>数据范围：</b>${__a4Esc(ev.scope_ref||'—')}</p>`
       + `<p><b>数据时点：</b>${__a4Esc((ev.data_snapshot||{}).as_of||'—')}</p></div>`
       + `<div class="a4item"><h5>C2 查询回执</h5><p><b>回执编号：</b>${__a4Esc(c2.call_id||'—')}</p>`
       + `<p><b>C2 配置：</b>${__a4Esc(c2.config_ref||'—')}</p><p><b>C2 范围：</b>${__a4Esc(c2.scope_ref||'—')}</p>`
       + `<p><b>是否还有更多：</b>${c2.has_more?'是':'否'}</p></div></div>`
       + `<details><summary>技术明细</summary><pre>${__a4Esc(JSON.stringify(d,null,2))}</pre></details>`;
   }
function __b2Render(r){
  const out=document.getElementById('a4out'); if(!out) return;
  if(r.status!==200){ out.innerHTML=`<div class="a4warn">执行请求未成功（HTTP ${r.status}）。</div>`; return; }
  const d=r.data||{}, res=d.result||{}, ev=d.evidence||{}, data=res.data||{}, detail=data.detail||{};
  const ok=res.status==='SUCCESS';
  const value=data.value;
  out.innerHTML=`<div class="a4sum"><span class="a4badge">${ok?'执行成功':'执行未成功'}</span><span class="a4badge">B2 演示夹具</span></div>`
    + `<div class="a4grid"><div class="a4item"><h5>执行结果</h5>`
    + `<p><b>状态：</b>${ok?'成功':'失败'}　<b>能力：</b>${__a4Esc(res.capability_type||'B2')}</p>`
    + `<p><b>结果：</b>${value==null?'不可判定':__a4Esc(value)}</p>`
    + `<p><b>说明：</b>${__a4Esc(detail.semantics||detail.reason||detail.formula||'—')}</p></div>`
    + `<div class="a4item"><h5>计算依据</h5>`
    + `<p><b>订单：</b>${__a4Esc(detail.order_id||'—')}　<b>目标：</b>${__a4Esc(detail.target_quantity??'—')}</p>`
    + `<p><b>成品可用：</b>${__a4Esc(detail.fg_available??'—')}　<b>需生产：</b>${__a4Esc(detail.produce_qty??'—')}</p>`
    + `<p><b>物料：</b>${__a4Esc(detail.item||'—')}　<b>需求：</b>${__a4Esc(detail.required??'—')}　<b>可用：</b>${__a4Esc(detail.available??'—')}</p></div>`
    + `<div class="a4item"><h5>证据</h5><p><b>证据编号：</b>${__a4Esc(ev.evidence_id||res.evidence_ref||'—')}</p>`
    + `<p><b>资产类型：</b>${__a4Esc((ev.asset||{}).kind||'—')}　<b>处理器：</b>${__a4Esc((ev.asset||{}).handler_ref||'—')}</p>`
    + `<p><b>B2 对象：</b>${__a4Esc((ev.asset||{}).b2_object_id||'—')}</p></div></div>`
    + `<details><summary>技术明细</summary><pre>${__a4Esc(JSON.stringify(d,null,2))}</pre></details>`;
}
async function __b2Check(cap){
  const out=document.getElementById('a4out'); if(out) out.textContent='执行 B2 演示夹具…';
  const r=await api('/demo/v1/b2-check',{capability:cap});
  __b2Render(r);
}
async function __a4E2E(){
  const out=document.getElementById('a4out'); if(out) out.textContent='执行中（A4 + C2 + 证据，约 30 秒）…';
  const r=await api('/demo/v1/e2e',{});
  __a4RenderE2E(r);
}
async function __openA4(){
  const ov=document.createElement('div');
  ov.className='graphoverlay';
  ov.innerHTML=`<div class="ghead"><b>A4 联调（模拟 F/G）</b>
      <span class="small">用 console 直连 A/B/C A4，验证 Discover / Context / Bundle / 真实执行</span>
      <span style="flex:1"></span><button class="copybtn" onclick="this.closest('.graphoverlay').remove()">关闭</button></div>
    <div class="a4panel">
      <div class="a4btns">
        <button class="copybtn" onclick="__a4Probe('discover')">发现资产</button>
        <button class="copybtn" onclick="__a4Probe('context','SUMMARY')">SUMMARY</button>
        <button class="copybtn" onclick="__a4Probe('context','STANDARD')">STANDARD</button>
        <button class="copybtn" onclick="__a4Probe('context','EXECUTION_CONTEXT')">EXECUTION_CONTEXT</button>
        <button class="copybtn" onclick="__a4Probe('bundle','STANDARD')">Bundle STANDARD</button>
        <button class="copybtn" onclick="__a4Probe('bundle','STANDARD',['ee2895d1e2b74bf4920d5dcb83389992','d1bb7de13fc60aba29312ccff4d8ea67','6e06968946e1884650d4a753851ec88d','9666d8c28f8755cc8bc9567a7026cd51'])">Bundle B1+B2+B3+C1</button>
        <button class="copybtn" onclick="__a4E2E()">跑真实 D/E 执行（A4+C2+证据）</button>
      </div>
      <div id="a4out" class="a4out">先点一个按钮。</div>
    </div>`;
  document.body.appendChild(ov);
}

function copyText(t) {
  if (!t) return;
  navigator.clipboard?.writeText(t);
  const tip = document.createElement('div');
  tip.textContent = '已复制 ' + t;
  tip.style.cssText = 'position:fixed;left:50%;bottom:40px;transform:translateX(-50%);' +
    'background:#16324a;border:1px solid #2a6b5c;color:#8fe6cf;padding:8px 14px;' +
    'border-radius:9px;font-size:12.5px;z-index:99';
  document.body.appendChild(tip);
  setTimeout(() => tip.remove(), 1600);
}

/* ---------- 供应链场景 ---------- */
const SCENARIOS = [
  { code: 'A', name: '客户加急插单', svc: 'svc.scenario.rush-insert',
    desc: 'VIP 客户临时插单：库存够不够、最早什么时候能交、能不能承诺',
    fields: [{ k: 'order_id', label: '订单号', v: 'SO1001' }],
    show: d => [['能否承诺', d.can_commit === true ? '可以' : '不可以'],
                ['缺口', (d.gap ?? 0) + ' 件'],
                ['最早完工', d.earliest || '—'],
                ['置信度 / 风险', `${d.confidence ?? '—'} · ${d.risk_level || '—'}`]] },
  { code: 'B', name: '客户需求数量上调', svc: 'svc.scenario.qty-increase',
    desc: '数量从 180 上调到 300：会不会重复承诺、延期要赔多少',
    fields: [{ k: 'order_id', label: '订单号', v: 'SO1001' },
             { k: 'new_qty', label: '新数量', v: '300' }],
    show: d => [['是否重复承诺', d.no_double_commit === true ? '否' : '是'],
                ['超量', (d.over_by ?? 0) + ' 件'],
                ['可用量', d.available ?? '—'],
                ['延期代价', (d.downgrade_cost ?? 0) + ' 元']] },
  { code: 'C', name: '关键物料延迟', svc: 'svc.scenario.material-delay',
    desc: '核心芯片来料延迟：在途能不能赶上需求日、有没有替代料',
    fields: [{ k: 'item_id', label: '物料号', v: 'COMP_CHIP_X1' },
             { k: 'required_date', label: '需求日', v: '2026-04-05' }],
    show: d => [['在途能赶上', d.inbound_ok === true ? '能' : '不能'],
                ['预计到货', d.eta || '—'],
                ['可用替代料', d.alternative_allowed === true ? '有（已批准）' : '没有'],
                ['供应商提前期 / 评级', `${d.lead_time_days ?? '—'} 天 · ${d.grade || '—'}`]] },
  { code: 'D', name: '瓶颈工作中心产能不足', svc: 'svc.scenario.capacity-bottleneck',
    desc: 'SMT-01 本周排满：负荷是否超产能、加班要多少钱',
    fields: [{ k: 'work_center', label: '工作中心', v: 'WC_SMT_01' },
             { k: 'load_hours', label: '负荷（小时）', v: '20' }],
    show: d => [['日产能', (d.capacity ?? '—') + ' 小时'],
                ['是否超负荷', d.overloaded === true ? '是' : '否'],
                ['加班成本', d.overtime_cost === null ? '判不了（缺费率）' : (d.overtime_cost + ' 元')],
                ['缺口说明', d.overtime_missing || '—']] },
];
let SC_IDX = 0;
let SC_LAST = null;
const SC_DEF = {};

function renderScenarioSeg() {
  $('#scenarioSeg').innerHTML = SCENARIOS.map((s, i) =>
    `<div class="it ${i === SC_IDX ? 'on' : ''}" onclick="selectScenario(${i})">
       <b>${s.code}</b>${esc(s.name)}</div>`).join('');
}

function selectScenario(i) {
  SC_IDX = i;
  const s = SCENARIOS[i];
  renderScenarioSeg();
  $('#scTitle').textContent = `${s.code} · ${s.name}`;
  $('#scDesc').textContent = s.desc;
  $('#scSvc').textContent = s.svc;
  $('#scFields').innerHTML = s.fields.map(f => `
    <label>${esc(f.label)}</label>
    <input id="scf_${f.k}" value="${esc(f.v)}">`).join('');
  $('#scSummary').innerHTML = '<div class="empty">还没跑</div>';
  $('#scChain').innerHTML = '<div class="empty">点「运行这个场景」</div>';
}

async function runSelected() {
  const s = SCENARIOS[SC_IDX];
  const input = {};
  s.fields.forEach(f => {
    const raw = $(`#scf_${f.k}`).value;
    input[f.k] = /^-?\d+(\.\d+)?$/.test(raw) ? Number(raw) : raw;
  });
  $('#scSummary').innerHTML = '<div class="empty">运行中…（会调 4–5 次 D）</div>';
  $('#scChain').innerHTML = '<div class="empty">运行中…</div>';

  if (!SC_DEF[s.svc]) {
    const def = await api('/e/v1/services/' + encodeURIComponent(s.svc));
    SC_DEF[s.svc] = def.data || {};
  }
  const def = SC_DEF[s.svc];
  const r = await api(`/e/v1/services/${encodeURIComponent(s.svc)}/versions/1.0.0/invoke`,
    { input, principal_context: { user_id: 'u_manager', roles: ['manager'] } });
  const res = r.data || {};
  SC_LAST = res;

  if (res.status === 'EMPTY' || res.status === 'FAILED') {
    const msg = res.status === 'EMPTY' ? '没有查到数据（EMPTY），检查输入'
      : `${(res.error || {}).code || 'FAILED'}：${(res.error || {}).message || ''}`;
    $('#scSummary').innerHTML = `<div class="warnbox">${esc(msg)}</div>`;
    $('#scChain').innerHTML = '<div class="empty">没有产生证据</div>';
    return;
  }

  const data = res.data || {};
  $('#scSummary').innerHTML = `
    <div style="margin:4px 0 8px"><span class="status s-${esc(res.status)}">${esc(res.status)}</span>
      <span class="tag" style="margin-left:8px">${(res.steps || []).length} 次 D 执行</span></div>
    ${s.show(data).map(([k, v]) => `
      <div class="kv"><div class="k">${esc(k)}</div><div class="v">${esc(String(v))}</div></div>`).join('')}
    ${(data.reason_chain || []).length ? `<div class="note" style="margin-top:8px">原因链：${esc((data.reason_chain || []).join('；'))}</div>` : ''}`;

  const defSteps = def.steps || [];
  $('#scChain').innerHTML = (res.steps || []).map((st, i) => {
    const ds = defSteps[i] || {};
    const cap = ds.capability_type || '';
    const ref = ds.metric_ref || ds.rule_ref || '';
    const evRef = (res.evidence_refs || [])[i] || '';
    return `<div class="chainstep" onclick="toggleStep(${i})">
      <div class="step">
        <span class="idx">${i + 1}</span>
        <span class="cap">${esc(st.id)} · <code style="font-size:11px">${esc(cap)}</code>
          ${ref ? `<div class="small">${esc(ref)}</div>` : ''}</span>
        <span class="status s-${esc(st.status)}">${esc(st.status)}</span>
        <span class="ms">${evRef ? '展开 ↓' : '—'}</span>
      </div>
      <div class="stepdetail" id="scd_${i}" style="display:none"></div>
    </div>`;
  }).join('');
}

async function toggleStep(i) {
  const box = $(`#scd_${i}`);
  if (!box) return;
  if (box.style.display === 'block') { box.style.display = 'none'; return; }
  box.style.display = 'block';
  const evRef = ((SC_LAST || {}).evidence_refs || [])[i];
  if (!evRef) { box.innerHTML = '<div class="empty">这一步没有单独的证据</div>'; return; }
  const def = SC_DEF[SCENARIOS[SC_IDX].svc] || {};
  const ds = (def.steps || [])[i] || {};
  await humanEvidence(evRef, box, {
    title: `第 ${i + 1} 步 · ${ds.capability_type ? plainCap(ds.capability_type) : '执行'}`,
  });
}

/* ---------- 对话演示 ---------- */
const btnScRun = document.querySelector('#btnScRun');
if (btnScRun) btnScRun.onclick = runSelected;

const SAMPLES = [
    'SO1002 加到 350 交期还能维持吗？',
    'SO1001 还能不能按期交？',
  'FG_A100 还有多少库存？',
  '有没有贴片工艺的文件',
  'SO1003 的工单进度怎么样',
];

function renderChatChips() {
  const box = $('#chatChips');
  if (!box) return;
  box.innerHTML = SAMPLES.map(q =>
    `<div class="c" onclick="askSample('${esc(q)}')">${esc(q)}</div>`).join('');
}

function chatAdd(role, text, metaHtml) {
  const log = $('#chatLog');
  if (!log) return null;
  const avatar = role === 'user' ? '<span class="avatar user">我</span>' : '<span class="avatar bot">D</span>';
  const meta = metaHtml || '';
  log.innerHTML += `<div class="msg ${role}">${avatar}<div class="bubble">${esc(text)}${meta}</div></div>`;
  log.scrollTop = log.scrollHeight;
  return log.lastElementChild;
}

async function showChatEvidence(ref) {
  const box = $('#chatEvidence');
  if (!box) return;
  const prev = box.innerHTML;                 // 记住打开前的内容，「返回」时还原
  box.scrollIntoView({ block: 'center', behavior: 'smooth' });
  window.__evBack = () => {
    box.innerHTML = prev;
    const out = $('#evSearchOut');
    if (out) out.innerHTML = '';
    window.__evBack = null;
  };
  await humanEvidence(ref, box, { title: '这条回答的依据', onBack: true });
  const out = $('#evSearchOut');
  if (out) out.innerHTML = `已载入 <code>${esc(ref)}</code>`;
}

/* 搜索：证据号直接打开；关键词在对话里过滤 */
async function searchEvidence() {
  const q = ($('#evSearch').value || '').trim();
  const out = $('#evSearchOut');
  if (!q) { if (out) out.textContent = '输入证据号或关键词'; return; }
  if (/^evd_/.test(q)) { await showChatEvidence(q); return; }
  const msgs = Array.from(document.querySelectorAll('#chatLog .msg'));
  let hit = 0, first = null;
  msgs.forEach(m => {
    const text = m.textContent || '';
    const ok = text.includes(q);
    m.style.opacity = ok ? '1' : '0.25';
    if (ok) { hit++; if (!first) first = m; }
  });
  if (out) out.innerHTML = `关键词「${esc(q)}」命中 ${hit} 条对话${hit ? '' : '（把对话里的淡色消息也看看）'}`;
  if (first) first.scrollIntoView({ block: 'center', behavior: 'smooth' });
  const ev = (q.match(/evd_[0-9a-f]+/) || [])[0];
  if (ev) await showChatEvidence(ev);
}

const btnChat = document.querySelector('#btnChat');
if (btnChat) btnChat.onclick = () => sendChat();
const chatInputEl = document.querySelector('#chatInput');
if (chatInputEl) chatInputEl.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

function askSample(q) {
  $('#chatInput').value = q;
  sendChat();
}

async function sendChat() {
  const q = ($('#chatInput').value || '').trim();
  if (!q) return;
  chatAdd('user', q);
  $('#chatInput').value = '';
  const pending = chatAdd('bot', '正在理解问题并调用后端…');
  const bubbleEl = pending && pending.querySelector('.bubble');
  const liveExtra = document.createElement('div');
  liveExtra.className = 'msg-extras';
  if (pending) pending.insertAdjacentElement('afterend', liveExtra);
  let liveSteps = [];
  let streamed = '';
  let d = {};
  try {
    d = await __streamAsk(q, {
      onStep: st => { liveSteps.push(st); liveExtra.innerHTML = __toolCard({steps: liveSteps}, []); },
      onToken: t => { streamed += t; if (bubbleEl) bubbleEl.textContent = streamed; }
    });
  } catch (e) {
    const r = await api('/demo/v1/ask', { question: q, user: 'u_manager' });
    d = r.data || {};
  }
  const log = $('#chatLog');
  const last = pending || log.lastElementChild;
  const refs = d.evidence_refs || ((d.evidences || []).map(e => e.evidence_id)) || [];
  if (last) {
    let shown = (d.text || '(无回答)').replace(/\*\*/g, '');
    // 气泡只留业务回答：模型偶尔会把时点/凭据写进正文，这里清掉
    shown = shown.replace(/[（(]?数据时点[^。\n]{0,48}[。）)]?/g, '')
                 .replace(/[（(]?凭据号[：:][^。\n]{0,48}[。）)]?/g, '')
                 .replace(/[，,；;]\s*。/g, '。').replace(/。{2,}/g, '。').trim();
    if (streamed) { if (bubbleEl) bubbleEl.textContent = shown; }
    else { __typeInto(last.querySelector('.bubble'), shown); }
    liveExtra.innerHTML = __toolCard(d.result||{}, refs) + __citations(refs)
                        + __followups(((d.result||{}).data)||{});
    const traceBox = $('#chatTrace');
    if (traceBox) traceBox.innerHTML = __renderTrace(d);
  }
  // 气泡只留回答本身：状态/时点/凭据号/按钮全部移到右侧面板
  if (refs.length) {
    await showChain(d.result || {}, refs);
  }
  const res = d.result || {};
  const steps = res.steps || [];
  const brief = d.brief || {};
  const briefBox = $('#chatBrief');
  if (briefBox) {
    const rows = [['做了什么', brief.did], ['用了哪些数据', brief.data], ['依据', brief.basis],
                  ['结论', brief.conclusion], ['怎么复核', brief.check]].filter(x => x[1]);
    let html = rows.length
      ? `<div class="note">${rows.map(([k, v]) => `<div style="margin-bottom:6px"><b style="color:#cfe3f2">${esc(k)}</b><div>${esc(v)}</div></div>`).join('')}</div>`
      : '<div class="empty">这次没有额外说明</div>';

    // 场景服务带承诺/缺口/方案时，单独给业务看
    const data = (d.result || {}).data || {};
    if (data && data.commitment) {
      const cm = data.commitment;
      const gaps = (data.gaps || []).filter(g => Number(g.gap) > 0).slice(0, 4);
      const opts = (data.options || []).map(o => o.name).filter(Boolean);
      html += `
        <div class="note" style="margin-top:10px;border-top:1px solid #22334a;padding-top:8px">
          <div style="margin-bottom:6px"><b style="color:#cfe3f2">交付承诺</b>
            <div>${esc(cm.date || '—')} · ${esc(cm.type || '—')} · 把握 ${esc(String(cm.confidence ?? '—'))}% · 风险 ${esc(cm.risk || '—')}</div>
          </div>
          ${gaps.length ? `<div style="margin-bottom:6px"><b style="color:#cfe3f2">缺料</b><div>${gaps.map(g => `${esc(g.item)} 缺 ${esc(String(g.gap))}`).join('；')}</div></div>` : ''}
          ${opts.length ? `<div><b style="color:#cfe3f2">可选方案</b><div>${esc(opts.join(' / '))}</div></div>` : ''}
        </div>`;
    }
    briefBox.innerHTML = html;
    if (briefBox.closest('.card')) {
      briefBox.closest('.card').style.display = ((d.result || {}).data || {}).commitment ? 'none' : '';
    }
  }
  $('#chatPath').innerHTML = `
    <div class="kv">
      <div class="k">我的理解</div><div class="v">${esc((d.understood || {}).intent || '—')}</div>
      <div class="k">涉及的订单</div><div class="v">${esc((d.understood || {}).order_id || '没有指定')}</div>
      <div class="k">处理方式</div><div class="v">${d.path === 'E' ? '按固定流程一步一步算' : d.path === 'PLAN' ? '拆成多步查询后对比汇总' : '直接查数/算数'}</div>
      <div class="k">一共几步</div><div class="v">${steps.length || 1} 步</div>
    </div>`;
}
/* ---------- 目录 ---------- */
async function loadCatalog() {
  const s = await api('/e/v1/services');
  $('#catSvc').innerHTML = (s.data.services||[]).map(x =>
    `<div class="kv" style="margin-bottom:8px"><div class="k">${esc(x.service_id)}</div>
      <div class="v">@${esc(x.version)} · ${esc(x.status)} ${esc(x.purpose||'')}</div></div>`).join('') || '<div class="empty">无</div>';
  const r = await api('/e/v1/releases');
  $('#catRel').innerHTML = (r.data.releases||[]).map(x =>
    `<span class="tag">${esc(x.service_id)} @${esc(x.version)} · ${esc(x.channel)}</span>`).join('') || '<div class="empty">尚未发布任何渠道</div>';

  const m = await api('/d/v1/metrics'), ru = await api('/d/v1/rules');
  $('#catMR').innerHTML = `
    <div class="note">指标</div>
    ${(m.data.metrics||[]).map(x=>`<div class="kv"><div class="k">${esc(plainRule(x))}</div><div class="v">算法：${esc(x.formula)}</div></div>`).join('')}
    <div class="note" style="margin-top:10px">规则</div>
    ${(ru.data.rules||[]).map(x=>`<div class="kv"><div class="k">${esc(plainRule(x))}</div><div class="v">需要的信息：${esc((x.inputs||[]).join('、') || '无')}</div></div>`).join('')}`;
}

/* ---------- 联调（下游 A/B/C） ---------- */
async function loadUpstream() {
  const r = await api('/upstream/v1/status');
  const s = r.data;
  if (!s.available) {
    $('#upFiles').innerHTML = `<div class="warnbox">未找到下游材料：${esc(s.reason || '')}</div>`;
    return;
  }
  $('#upFiles').innerHTML = (s.files || []).map(f => `
    <div class="kv"><div class="k">${esc(f.name)}</div>
      <div class="v">${(f.size/1024).toFixed(1)} KB · <span class="tag">${esc(f.sha256)}</span></div></div>`).join('')
    + `<div class="note">来源目录：${esc(s.root)}</div>`;

  $('#upScale').innerHTML = `
    <div class="kv">
      <div class="k">B1 语义</div><div class="v">${s.b1.classes} 个类 · ${s.b1.object_properties} 对象属性 · ${s.b1.datatype_properties} 数据属性</div>
      <div class="k">B2 资产</div><div class="v">${s.b2.assets} 条（术语/计算/规则/流程/制度）</div>
      <div class="k">B3 资产</div><div class="v">${s.b3.assets} 条（经验/分析/判断/决策/行动）</div>
      <div class="k">C1 数据</div><div class="v">${s.c1.tables} 张表 · ${s.c1.rows} 行<span class="tag" style="margin-left:6px">含本地补充 document</span></div>
      <div class="k">我们用的</div><div class="v">${esc(s.mapping?.source || '')} · ${(s.mapping?.entities||[]).length} 个实体</div>
    </div>`;

  const tc = s.c1?.table_counts || {};
  $('#upTables').innerHTML = `<table><thead><tr><th>表</th><th>行数</th></tr></thead><tbody>` +
    Object.entries(tc).sort((a,b)=>b[1]-a[1]).map(([k,v]) =>
      `<tr><td>${esc(k)}</td><td>${v}${v===0?' <span class="tag" style="background:#331b18;color:#e6857a">空</span>':''}</td></tr>`).join('')
    + `</tbody></table>`;

  const refs = [
    ['metric.wc.daily_capacity', ['B2.2-CALC-001']],
    ['metric.order.earliest_completion', ['B2.2-CALC-003']],
    ['metric.inventory.available', ['B2.2-CALC-004']],
    ['rule.capacity.overload', ['B2.3-RULE-001']],
    ['rule.moq.min_batch', ['B2.3-RULE-009']],
    ['rule.atp.can_commit', ['B2.2-CALC-003','B2.2-CALC-004','B2.3-RULE-003']],
  ];
  $('#upRefs').innerHTML = refs.map(([ours, theirs]) => `
    <div class="kv"><div class="k">${esc(ours)}</div>
      <div class="v">${theirs.map(x=>`<span class="tag">${esc(x)}</span>`).join('')}</div></div>`).join('')
    + `<div class="note">注：交期判断是组合能力，对应三条下游资产，不是 1:1。</div>`;
}

async function showUpstreamRefs(ev) {
  const u = ev && ev.upstream;
  if (!u) { $('#upLast').innerHTML = '<div class="empty">本次证据没有 upstream 段</div>'; return; }
  $('#upLast').innerHTML = `
    <div class="kv">
      <div class="k">数据来源</div><div class="v">${esc(u.source)}</div>
      <div class="k">B1 类</div><div class="v">${esc(u.b1_class || '—')}</div>
      <div class="k">C1 表</div><div class="v">${(u.c1_tables||[]).map(t=>`<span class="tag">${esc(t)}</span>`).join('') || '—'}</div>
      <div class="k">B2 资产</div><div class="v">${(u.b2_assets||[]).map(t=>`<span class="tag">${esc(t)}</span>`).join('') || '—'}</div>
    </div>`;
}

$('#btnImpact').onclick = async () => {
  const r = await api('/e/v1/impact?asset_id=' + encodeURIComponent($('#impactAsset').value));
  const d = r.data;
  $('#impact').innerHTML = `<div class="note">受影响 ${d.count} 个服务 · 风险 ${d.risk}</div>` +
    (d.affected||[]).map(x=>`<div class="kv"><div class="k">${esc(x.service_id)}</div>
      <div class="v">@${esc(x.version)} · ${esc(x.status)} · 渠道 ${esc((x.channels||[]).join(',')||'—')}</div></div>`).join('');
};

init();
</script>
</body>
</html>
"""


def page() -> str:
    return PAGE




















