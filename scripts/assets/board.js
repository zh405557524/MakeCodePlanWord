/* 任务看版 v1.2.0 指挥中心。原生 JavaScript，不引第三方库，不联网。
   数据全部来自 window.BOARD（进行中.data.js）；页面里不写死任何任务号。
   主屏是 1672×941 固定画布，按窗口等比缩放居中（计划 2.1）；装饰用切图图片（scripts/assets/img/）。
   背景地面在 #bg（只建一次）；数据部分在 #deck，只在数据变了时重画，所以 10 秒轮询不闪不跳。
   照 projects/任务看版/v1.2.0/02-设计/设计稿.html 做；能抄的 CSS/结构直接抄，示例数据换成真实数据。 */
(function () {
  "use strict";

  var DATAFILE = (document.body.getAttribute("data-datafile")) || "进行中.data.js";
  var IMG = "../scripts/assets/img/";       // 图片相对于 看板/进行中.html
  var CW = 1672, CH = 941;                   // 设计画布尺寸

  // 已过检测阶段（流程节点 ④ 判定，计划 3.1）
  var AFTER_TEST = { "待结论": 1, "结论中": 1, "等你确认": 1, "通过": 1, "不通过": 1 };

  /* ---------- 小工具 ---------- */
  function esc(s) {
    s = (s == null) ? "" : String(s);
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function ls(k, d) { try { var v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function ss(k, d) { try { var v = sessionStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } }
  function ssSet(k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} }
  function board() { return window.BOARD || {}; }
  function baseName(p) { p = p || ""; var i = p.lastIndexOf("/"); return i >= 0 ? p.slice(i + 1) : p; }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }

  // 深浅两张图都放进去，CSS 按主题 class 显示对的那张（设计稿 .dk/.lt 做法）
  function pic(name, w, h, cls, style) {
    cls = cls ? (" " + cls) : "";
    style = style ? (' style="' + style + '"') : "";
    return '<img class="dk' + cls + '" src="' + IMG + 'dark/' + name + '.png" alt="" width="' + w + '" height="' + h + '"' + style + '>' +
           '<img class="lt' + cls + '" src="' + IMG + 'light/' + name + '.png" alt="" width="' + w + '" height="' + h + '"' + style + '>';
  }

  function fmtDur(sec) {
    if (sec < 60) return "不到 1 分钟";
    var m = Math.floor(sec / 60), d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mi = m % 60;
    if (d) return d + " 天 " + h + " 小时";
    if (h) return h + " 小时 " + pad2(mi) + " 分";
    return mi + " 分钟";
  }
  // 节点里的秒表：到秒（设计稿“14 分 08 秒”）
  function fmtSec(sec) {
    sec = Math.max(0, Math.floor(sec));
    var m = Math.floor(sec / 60), s = sec % 60;
    if (m < 60) return m + " 分 " + pad2(s) + " 秒";
    var h = Math.floor(m / 60); return h + " 小时 " + pad2(m % 60) + " 分";
  }

  /* ---------- 状态 ---------- */
  // 显示大小（T037 第7处）：auto=自动铺满（默认），其余按 1672×941 乘比例固定显示、出页面滚动条、浏览器 Cmd+ 能再放大
  var ZOOM_LEVELS = ["auto", "100", "115", "130"];
  var ZOOM_RATIO = { "100": 1, "115": 1.15, "130": 1.30 };
  function zoomLabel(z) { return z === "auto" ? "自动铺满" : z + "%"; }

  var state = {
    theme: ls("board-theme", ""),
    zoom: ls("board-zoom", "auto"),
    muted: ls("board-mute", "0") === "1",
    soundReady: false,
    view: ss("board-view", "home"),
    proj: ss("board-proj", ""),
    sel: ss("board-sel", ""),
    tab: ss("board-tab", "queue"),          // queue / handoff / decide / done
    recView: ss("board-recview", "flow"),
    detailFull: false,                      // 右栏结果报告是否展开全文
    expanded: JSON.parse(ss("board-exp", "[]")),
    accHl: "",
    bell: false,
    setmenu: false,
    orig: location.search.indexOf("decor=orig") >= 0,
    lastStamp: null,
    prevSnap: null
  };

  function themeClass() {
    if (state.theme === "light" || state.theme === "dark") return "th-" + state.theme;
    var dark = true;
    try { dark = !window.matchMedia || !window.matchMedia("(prefers-color-scheme: light)").matches; } catch (e) {}
    return dark ? "th-dark" : "th-light";
  }
  function isDark() { return themeClass() === "th-dark"; }

  /* ---------- 图标 / 标签 ---------- */
  function icoHouse() { return '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" style="vertical-align:-1px"><path d="M3 11l9-7 9 7v9H3z"></path></svg>'; }
  function icoBranch() { return '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" style="vertical-align:-1px"><circle cx="6" cy="5" r="2.5"></circle><circle cx="6" cy="19" r="2.5"></circle><circle cx="18" cy="8" r="2.5"></circle><path d="M6 7.5v9M18 10.5c0 4-6 3-12 6"></path></svg>'; }
  // 工作空间标签：主工程蓝色房子；工作树紫色分支加名字
  function wsTags(ws) {
    if (!ws || !ws.length) return '<span class="wm">' + icoHouse() + ' 主工程</span>';
    return ws.map(function (w) {
      if (w["类型"] === "主工程") return '<span class="wm">' + icoHouse() + ' 主工程</span>';
      return '<span class="wt">' + icoBranch() + ' 工作树 ' + esc(w["名字"] || "") + '</span>';
    }).join(" ");
  }
  // 队列卡用短名（端：后端/后台，或名字），全名放 title；横排可换行，不超出卡片（计划预检⑤）
  function wsTagsQueue(ws) {
    if (!ws || !ws.length) return '<span class="wm">' + icoHouse() + ' 主工程</span>';
    return ws.map(function (w) {
      if (w["类型"] === "主工程") return '<span class="wm">' + icoHouse() + ' 主工程</span>';
      var full = "工作树 " + (w["名字"] || "");
      var sh = w["端"] || w["名字"] || "";
      return '<span class="wt" title="' + esc(full) + '">' + icoBranch() + ' ' + esc(sh) + '</span>';
    }).join("");
  }
  var VALID_ICON = { all: 1, code: 1, video: 1, service: 1 };
  function projIcon(name) {
    var p = (board()["项目"] || []).filter(function (x) { return x["项目"] === name; })[0];
    var ic = p && p["图标"];
    return VALID_ICON[ic] ? ic : "code";
  }

  /* ---------- 取数据 ---------- */
  function filteredList(key) {
    var arr = board()[key] || [];
    if (!state.proj) return arr;
    return arr.filter(function (x) { return x["项目"] === state.proj; });
  }
  function byUid() {
    var map = {};
    ["正在进行", "等你做的事", "排队中", "已完成"].forEach(function (k) {
      (board()[k] || []).forEach(function (x) { if (x.uid) map[x.uid] = x; });
    });
    return map;
  }
  function projPct(name) {
    var p = (board()["项目"] || []).filter(function (x) { return x["项目"] === name; })[0];
    return p ? (p["完成率"] || 0) : 0;
  }
  // 中间推荐 + 右栏详情共用同一个“当前任务”（计划 2.2）：
  //  ① 用户点选了某个真任务、且属于当前项目、还在数据里 → 显示它（标签“当前任务”，有“回到推荐”）
  //  ② 否则当前项目的推荐（没选项目 = 全局推荐）
  //  ③ 这个项目没有等你的事但有 AI 在做 → 显示开始最早的那个（标签“正在进行”）
  // 返回 {rec, how:"sel"/"rec"/"run"} 或 null。
  function resolveRecInfo() {
    var b = board(), map = byUid();
    var sel = state.sel ? map[state.sel] : null;
    if (sel && sel["任务"] && sel["任务"] !== "—" && (!state.proj || sel["项目"] === state.proj)) {
      return { rec: sel, how: "sel" };
    }
    var recUid = state.proj ? ((b["推荐uid按项目"] || {})[state.proj]) : b["推荐uid"];
    var rec = recUid ? map[recUid] : null;
    if (rec) return { rec: rec, how: "rec" };
    var running = (b["正在进行"] || []).filter(function (x) {
      return x["任务"] && x["任务"] !== "—" && (!state.proj || x["项目"] === state.proj);
    });
    if (running.length) {
      running = running.slice().sort(function (a, c) { return (a["开始"] || "") < (c["开始"] || "") ? -1 : 1; });
      return { rec: running[0], how: "run" };
    }
    return null;
  }
  function resolveRec() { var r = resolveRecInfo(); return r ? r.rec : null; }

  /* ========== 顶栏（所有视图共用） ========== */
  function header() {
    var b = board(), alerts = b["提醒"] || [];
    var views = [
      ["home", "指挥中心", '<circle cx="12" cy="12" r="3"></circle><circle cx="4" cy="5" r="2"></circle><circle cx="20" cy="5" r="2"></circle><circle cx="4" cy="19" r="2"></circle><circle cx="20" cy="19" r="2"></circle><path d="M6 6l4 4M18 6l-4 4M6 18l4-4M18 18l-4-4"></path>'],
      ["ai", "AI 运行", '<path d="M2 12h4l3-8 4 16 3-8h6"></path>'],
      ["manual", "人工处理", '<circle cx="12" cy="8" r="4"></circle><path d="M4 21c1-4 4-6 8-6s7 2 8 6"></path>'],
      ["module", "模块管理", '<path d="M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5"></path>'],
      ["accept", "验收专区", '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"></path><path d="M9 12l2 2 4-4"></path>']
    ];
    var nav = views.map(function (v) {
      return '<button class="tab ' + (state.view === v[0] ? "on" : "") + '" data-view="' + v[0] + '">' +
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">' + v[2] + '</svg>' + v[1] + '</button>';
    }).join("");
    var bellDot = alerts.length ? '<span class="badge"></span>' : "";
    var bellDd = "";
    if (state.bell) {
      bellDd = '<div class="dropdown" style="right:0;top:62px">' + (alerts.length
        ? alerts.map(function (a) { return '<div class="item"><b class="' + alertCls(a["类型"]) + '">' + esc(a["类型"]) + '</b> ' + esc(a["文字"]) + (a["文件"] ? '<div class="mu">' + esc(a["文件"]) + '</div>' : "") + '</div>'; }).join("")
        : '<div class="item mu">没有提醒</div>') + '</div>';
    }
    var setMenu = "";
    if (state.setmenu) {
      var dk = isDark();
      var zoomBtns = ZOOM_LEVELS.map(function (z) {
        return '<button data-zoom="' + z + '">' + zoomLabel(z) + '<span>' + (state.zoom === z ? "✓" : "") + '</span></button>';
      }).join("");
      setMenu = '<div class="menu" style="right:120px;top:64px"><div class="lbl">主题</div>' +
        '<button data-th="dark">深色<span>' + (dk ? "✓" : "") + '</span></button>' +
        '<button data-th="light">浅色<span>' + (!dk ? "✓" : "") + '</span></button>' +
        '<div class="lbl" style="margin-top:4px;border-top:1px solid var(--bd);padding-top:8px">显示大小</div>' + zoomBtns + '</div>';
    }
    var muteIcon = state.muted ? '<path d="M18 9l4 6M22 9l-4 6"></path>' : '<path d="M17 9c1.5 1.5 1.5 4.5 0 6"></path>';
    return '' +
      '<div style="position:absolute;left:0;top:0;width:1672px;height:76px;display:flex;align-items:center;padding:0 16px;box-sizing:border-box;border-bottom:1px solid var(--bd);background:linear-gradient(180deg,color-mix(in srgb,var(--pn) 95%,transparent),color-mix(in srgb,var(--pn) 60%,transparent))">' +
        '<div style="width:80px;flex:none"></div>' +   /* 品牌标志画在 #fg 前景层（只画一次、不随数据更新重建，T037 预检⑤） */
        '<div style="width:380px">' +
          '<div style="font-size:24px;font-weight:700;letter-spacing:1px">任务看板 · AI 任务指挥中心</div>' +
          '<div class="mu" style="font-size:13px;letter-spacing:2px">MAKECODEPLANWORD · MISSION CONTROL</div></div>' +
        '<nav style="display:flex;gap:6px;margin-left:30px">' + nav + '</nav>' +
        '<div style="margin-left:auto;display:flex;align-items:center;gap:14px;position:relative">' +
          '<div class="num" id="clock" style="font-size:32px;text-shadow:0 0 14px var(--glow)">--:--:--</div>' +
          '<div id="cdate" style="font-size:13px;line-height:1.35"><div>—</div><div class="mu">洛杉矶时间</div></div>' +
          '<button class="btn" id="bell" aria-label="提醒 ' + alerts.length + ' 条" style="position:relative;width:48px;justify-content:center;padding:0"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4l2-2zM10 21h4"></path></svg>' + bellDot + '</button>' +
          '<button class="btn" id="setbtn" aria-label="设置" style="width:48px;justify-content:center;padding:0"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="3"></circle><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"></path></svg></button>' +
          '<button class="btn" id="sound" aria-label="静音" style="width:48px;justify-content:center;padding:0"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z"></path>' + muteIcon + '</svg></button>' +
          bellDd + setMenu +
        '</div></div>';
  }
  function alertCls(kind) { return { "漏登": "c-bad", "冲突": "c-dec", "超上限": "c-dec", "超时": "c-bad" }[kind] || "c-mu"; }

  /* ========== 主屏各块 ========== */
  // 2. 总览：进度环（图片在 #bg，这里画真实完成弧 + 中间数字）+ 右边项目统计
  function overview() {
    var b = board();
    var pct = state.proj ? projPct(state.proj) : (b["完成率"] || 0);
    var scope = state.proj || "全部项目";
    // 统计行不换行：缩短“bug 修复”为“修复”腾出宽度（计划预检⑥）
    var line = (state.proj ? projStatLine(state.proj) : (b["环统计"] || "")).replace(/bug 修复/g, "修复");
    var cells = (b["模块格子"] || []).filter(function (c) { return !state.proj || c["项目"] === state.proj; });
    var blkColor = { "完成": "var(--gr)", "开发": "var(--cy)", "bug 修复": "var(--or)", "规划": "var(--pu)" };
    var blocks = cells.map(function (c) {
      return '<i class="blk" title="' + esc(c["编号"] + " " + (c["简称"] || "") + "（" + c["阶段"] + "）") + '" style="background:' + (blkColor[c["阶段"]] || "var(--gy)") + '"></i>';
    }).join("");
    var circ = 2 * Math.PI * 62, dash = Math.max(0, Math.min(100, pct)) / 100 * circ;
    var ring =
      '<div style="position:absolute;left:20px;top:82px;width:170px;height:160px">' +
        '<svg width="180" height="160" viewBox="0 0 180 160" aria-hidden="true" style="position:absolute;left:0;top:0">' +
          '<circle class="spin-rev" cx="90" cy="80" r="78" fill="none" stroke="var(--cy)" stroke-opacity=".55" stroke-width="1.2" stroke-dasharray="2 9" style="transform-origin:90px 80px"></circle>' +
          '<circle cx="90" cy="80" r="62" fill="none" stroke="var(--gr)" stroke-width="5" stroke-linecap="round" stroke-dasharray="' + dash.toFixed(1) + ' ' + circ.toFixed(1) + '" transform="rotate(-90 90 80)" stroke-opacity=".9"></circle></svg>' +
        '<div style="position:absolute;left:0;width:180px;top:46px;text-align:center"><div style="font-size:14px">模块完成</div><div class="num" style="font-size:34px">' + pct + '%</div></div></div>';
    var right =
      '<div style="position:absolute;left:214px;top:98px;width:368px">' +
        '<div style="font-size:22px;font-weight:700">' + esc(scope) + '</div>' +
        '<div class="mu" title="' + esc(line) + '" style="font-size:13.5px;margin:6px 0 12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + esc(line) + '</div>' +
        '<div style="display:flex;gap:5px;flex-wrap:wrap">' + blocks + '</div>' +
        '<div style="display:flex;gap:16px;font-size:13px;margin-top:12px">' +
          legend("var(--gr)", "完成") + legend("var(--cy)", "开发") + legend("var(--or)", "修复") + legend("var(--pu)", "规划") +
        '</div></div>';
    return ring + right;
  }
  function legend(c, t) { return '<span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:' + c + '"></i> ' + t + '</span>'; }
  function projStatLine(name) {
    var p = (board()["项目"] || []).filter(function (x) { return x["项目"] === name; })[0];
    if (!p) return "";
    var parts = [p["不按版本"] ? "不按版本" : (p["版本标签"] || "")];
    if (p["AI"]) parts.push("AI 在做 " + p["AI"]);
    if (p["等你"]) parts.push("等你 " + p["等你"]);
    return parts.filter(Boolean).join(" · ");
  }

  // 4. 四张数字卡
  function meterCards() {
    // 选了项目用该项目的数字，没选用全局（T037 预检④）
    var n = (state.proj && board()["统计按项目"]) ? (board()["统计按项目"][state.proj] || {}) : (board()["统计"] || {});
    var cards = [
      ["running", "AI 在做", n.ai || 0, "个任务", "var(--cy)", 'M12 3l8 4.5v9L12 21l-8-4.5v-9z', "ai", n.over],
      ["decision", "等待决定", n.decide || 0, "个任务", "var(--or)", 'M12 8a4 4 0 100 .01', "manual", 0],
      ["handoff", "等待转交", n.handoff || 0, "个任务", "var(--pu)", 'M4 8h13l-3-3M20 16H7l3 3', "manual", 0],
      ["complete", "已完成模块", n.done || 0, "个模块", "var(--gr)", 'M8 12l3 3 5-6', "module", 0]
    ];
    var left = [1104, 1246, 1388, 1530];
    var arcW = { running: 125, decision: 125, handoff: 127, complete: 136 };
    return cards.map(function (c, i) {
      var over = c[7] ? '<div class="unit c-bad">含 ' + c[7] + ' 超时</div>' : "";
      var icon = c[0] === "decision"
        ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="' + c[4] + '" stroke-width="2"><circle cx="12" cy="8" r="4"></circle><path d="M4 21c1-4 4-6 8-6s7 2 8 6"></path></svg>'
        : c[0] === "complete"
          ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="' + c[4] + '" stroke-width="2"><circle cx="12" cy="12" r="9"></circle><path d="M8 12l3 3 5-6"></path></svg>'
          : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="' + c[4] + '" stroke-width="2"><path d="' + c[5] + '"></path></svg>';
      return '<div class="mcard" data-view="' + c[6] + '" style="left:' + left[i] + 'px;cursor:pointer;border-color:color-mix(in srgb,' + c[4] + ' 60%,transparent);background:linear-gradient(180deg,color-mix(in srgb,' + c[4] + ' 14%,var(--pn)),var(--pn))">' +
        /* 单位（“个任务/个模块”）弧线图片里本来就带一遍，这里不再写（计划预检②） */
        '<div class="h">' + icon + c[1] + '</div><div class="num v">' + c[2] + '</div>' + over +
        pic("meter-" + c[0] + "-arc", arcW[c[0]], 57) + '</div>';
    }).join("");
  }

  // 5. 左栏项目
  function sideProjects(absolute) {
    var b = board(), projs = b["项目"] || [];
    var pos = absolute ? 'left:20px;top:252px;width:266px;height:384px;padding:12px' : "";
    var rows = '<div class="side ' + (state.proj === "" ? "on" : "") + '" data-proj="">' + pic("icon-project-all", 44, 44) +
      '<div style="flex:1"><div style="display:flex;justify-content:space-between;font-weight:600"><span>全部项目</span><span class="num" style="font-size:13px">' + (b["完成率"] || 0) + '%</span></div><div class="pb"><i style="width:' + (b["完成率"] || 0) + '%"></i></div></div></div>';
    rows += projs.map(function (p) {
      var pct = p["完成率"] || 0, nover = p["不按版本"];
      var sub = (nover ? "不按版本" : (p["版本标签"] || "")) + (p["AI"] ? " · AI " + p["AI"] : (p["等你"] ? " · 等你 " + p["等你"] : ""));
      return '<div class="side ' + (state.proj === p["项目"] ? "on" : "") + '" data-proj="' + esc(p["项目"]) + '">' + pic("icon-project-" + projIcon(p["项目"]), 44, 44) +
        '<div style="flex:1;min-width:0"><div style="display:flex;justify-content:space-between;font-weight:600;gap:6px"><span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(p["项目"]) + '</span><span class="num" style="font-size:13px">' + (nover ? "—" : pct + "%") + '</span></div>' +
        (nover ? "" : '<div class="pb"><i style="width:' + pct + '%"></i></div>') +
        '<div class="mu" style="font-size:13px;margin-top:3px">' + esc(sub) + '</div></div></div>';
    }).join("");
    var cls = absolute ? "pn" : "pn vside";
    return '<div class="' + cls + '" data-scroll="side" style="' + pos + '">' +
      '<div class="ttl" style="justify-content:space-between;padding:0 4px 8px"><span>项目 (' + projs.length + ')</span><span class="mu" style="font-size:20px;font-weight:400" aria-hidden="true">+</span></div>' +
      rows +
      '<div class="mu" style="font-size:13px;padding:10px 6px 0;border-top:1px solid var(--bd);margin-top:6px">点击项目，查看下属模块 ›</div></div>';
  }

  // 6. 中间推荐（流程视图 / 列表视图）
  function recommend() {
    var info = resolveRecInfo();
    var rec = info ? info.rec : null;
    // 标签：选中的真任务 → “★ 当前任务”（带“回到推荐”）；推荐 → “★ 推荐解决”；AI 在做的兜底 → “正在进行”
    var pill = !info ? "★ 推荐解决" : info.how === "sel" ? "★ 当前任务" : info.how === "run" ? "正在进行" : "★ 推荐解决";
    var pillCls = (info && info.how === "run") ? "c-ai" : "c-ai";
    var back = (info && info.how === "sel") ? '<button class="btn" data-backrec="1" style="height:34px">回到推荐</button>' : "";
    var toggle = '<span style="margin-left:auto;display:flex;gap:6px">' + back + '<button class="btn" data-rv="flow" style="height:34px;' + (state.recView === "flow" ? "background:color-mix(in srgb,var(--cy) 22%,transparent)" : "") + '">流程视图</button><button class="btn" data-rv="list" style="height:34px;' + (state.recView === "list" ? "background:color-mix(in srgb,var(--cy) 22%,transparent)" : "") + '">列表视图</button></span>';
    var head, body;
    if (!rec) {
      head = '<div style="display:flex;align-items:center;gap:10px;padding:12px 14px"><span class="chip c-ai" style="font-weight:600;font-size:14px">★ 推荐解决</span><span class="mu">现在没有等你拍板或转交的任务</span>' + toggle + '</div>';
      body = "";
    } else {
      var tags = '<span class="chip mu">' + esc(rec["类型"] || "") + '</span><span class="chip mu">' + esc(rec["等级"] || "") + '</span>' + statusChip(rec);
      head = '<div style="display:flex;align-items:center;gap:10px;padding:12px 14px">' +
        '<span class="chip ' + pillCls + '" style="font-weight:600;font-size:14px">' + pill + '</span>' +
        '<span style="font-size:18px;font-weight:700"><span class="num" style="font-size:16px">' + esc(rec["任务"] || "") + '</span> ' + esc(rec["简称"] || "") + '</span>' + tags + toggle + '</div>';
      body = (state.recView === "flow") ? flowView(rec) : listView();
    }
    return '<div class="pn" data-scroll="center" style="left:304px;top:252px;width:964px;height:436px;overflow:hidden">' + head + body + '</div>';
  }
  function statusChip(rec) {
    var st = rec["状态"] || "";
    if (st === "卡住") return '<span class="chip c-bad">卡住</span>';
    if (rec["要你做什么"]) return '<span class="chip c-dec">' + esc(rec["要你做什么"]) + '</span>';
    var cls = (st === "执行中" || st === "检测中" || st === "规划中" || st === "结论中") ? "c-ai" : (st === "通过" ? "c-ok" : "c-mu");
    return '<span class="chip ' + cls + '">' + esc(st) + '</span>';
  }

  // 四个流程节点的进度模型：done[i] 完成；active 正在做/等你的那一格；akind run/you/bad（计划 3.1）
  // 卡住前的状态 → 卡在第几格（计划预检⑦）：规划中①、执行中②、待检测③、检测中④
  var STUCK_CELL = { "规划中": 0, "执行中": 1, "待检测": 2, "检测中": 3 };
  function flowModel(st, t, self, blockedBefore) {
    var done = [false, false, false, false], active = -1, akind = "";
    if (st === "规划中") { active = 0; akind = "run"; }
    else if (st === "等待审核" || st === "待执行") { done[0] = true; }
    else if (st === "执行中") { done[0] = true; active = 1; akind = "run"; }
    else if (st === "待检测") { done[0] = done[1] = true; if (!self) { active = 2; akind = "you"; } }
    else if (st === "检测中") { done[0] = done[1] = true; if (!self) done[2] = true; active = 3; akind = "run"; }
    else if (AFTER_TEST[st]) { done[0] = done[1] = done[3] = true; if (!self) done[2] = true; }
    else if (st === "卡住") {
      // 按卡住前的状态定位红格；旧数据没记卡住前时按用时兜底
      var idx = STUCK_CELL[blockedBefore];
      if (idx === undefined) idx = (t["检测"] > 0) ? 3 : (t["执行"] > 0) ? 1 : 0;
      for (var i = 0; i < idx; i++) { if (i === 2 && self) continue; done[i] = true; }   // 前面的格子都已完成（自测没有③转交）
      active = idx; akind = "bad";
    }
    else { active = 0; akind = "run"; }   // 其它（规划早期）
    return { done: done, active: active, akind: akind };
  }

  function flowView(rec) {
    var st = rec["状态"] || "", t = rec["times"] || {}, self = rec["ck"] && rec["ex"] && rec["ck"] === rec["ex"];
    var ex = rec["ex"] || "执行方", ck = rec["ck"] || "检测方";
    var m = flowModel(st, t, self, rec["卡住前"] || "");
    var reason = (rec["卡住原因"] || "卡住").slice(0, 20);
    var live = function (v) { return '<span class="num live" data-start="' + (rec.seg_epoch || "") + '">' + esc(v || "—") + '</span>'; };
    var titles = ["① Claude 规划", "② " + ex + " 执行", self ? "③ 自测" : "③ 你 · 转交检测", "④ " + ck + " 测试"];
    var descs = ["制定计划并写出计划文件", "按计划实现 / 按计划测试", self ? "检测方就是执行方" : "把检测交给 " + ck, "运行检测并生成报告"];
    var doneTime = ["规划", "执行", "", "检测"];
    // 计划 2.3：会动 = AI 在做（青扫光 + 跳动的点 + 秒数）；等你 = 橙色实底不动；卡住 = 红色实底不动；超时还在做 = 红边但照样动
    var over = !!rec["over"];
    var nodes = [];
    for (var i = 0; i < 4; i++) {
      var nd = { b: titles[i], d: descs[i] };
      if (m.active === i && m.akind === "bad") { nd.cls = "n-bad"; nd.s = "⚠ 卡住 · " + esc(reason); }
      else if (m.active === i && m.akind === "you") { nd.cls = "n-you"; nd.s = "◷ 等你把检测交给 " + esc(ck); }
      else if (m.active === i && m.akind === "run") {
        nd.cls = over ? "n-over" : "n-run";   // 超时还在做：红边，照样有扫光和跳动的点
        var word = (i === 3 ? "检测中" : i === 1 ? "执行中" : "规划中");
        nd.s = '<span class="ndot"></span>' + word + " · 已用 " + live(rec["用时"]) + (over ? ' <span class="over">· 超时</span>' : "");
        nd.sc = over ? "var(--rd)" : "var(--cy)";
      }
      else if (m.done[i]) {
        nd.cls = "n-ok";
        nd.s = (i === 2) ? "✓ 已转交" : "✓ 已完成 · " + fmtDur(t[doneTime[i]] || 0);
        if (i === 2) nd.d = "已交给 " + ck;
        nd.sc = "var(--gr)";
      }
      else if (i === 2 && self) { nd.cls = "n-wait"; nd.s = "自测，不用转交"; nd.sc = "var(--gy)"; }
      else { nd.cls = "n-wait"; nd.s = "○ 未开始"; nd.sc = "var(--gy)"; }
      nodes.push(nd);
    }
    var lefts = [14, 266, 518, 770], widths = [214, 214, 214, 180], arrows = [232, 484, 736];
    // 四格之后的小标签：你 · 决定（橙、不动）/ Claude · 结论（青、带一个跳动的点）——放进第 ④ 格里面的最下一行（T037 预检②）
    var trail = trailingLabel(st);
    var html = "";
    nodes.forEach(function (nd, i) {
      var extra = (i === 3 && trail) ? ';height:auto;min-height:104px' : "";   // 带结论标签时第 ④ 格往下长一点
      var trailHtml = (i === 3 && trail) ? '<div style="margin-top:2px"><span class="chip" style="color:' + trail.c + ';font-size:12px;line-height:16px;padding:0 8px">' + (trail.dot ? '<span class="ndot"></span>' : '') + trail.t + '</span></div>' : "";
      html += '<div class="node ' + nd.cls + '" style="left:' + lefts[i] + 'px;width:' + widths[i] + 'px' + extra + '">' +
        '<b>' + esc(nd.b) + '</b><div class="d">' + esc(nd.d) + '</div><div class="s"' + (nd.sc ? ' style="color:' + nd.sc + '"' : '') + '>' + nd.s + '</div>' + trailHtml + '</div>';
      if (i < 3) {
        // 只有指向“AI 正在做的那一格”（下一格 n-run / n-over）的箭头在流动；其他箭头实线不动（计划 2.3）
        var nextCls = nodes[i + 1].cls, flowing = (nextCls === "n-run" || nextCls === "n-over");
        var col, dashAnim;
        if (flowing) {
          col = (nextCls === "n-over") ? "var(--rd)" : "var(--cy)";
          dashAnim = ' stroke-dasharray="5 5" style="animation:flow 1s linear infinite"';
        } else {
          var srcDone = nodes[i].cls === "n-ok" || nodes[i].cls === "n-run" || nodes[i].cls === "n-over";
          col = srcDone ? "var(--cy)" : "var(--gy)";
          dashAnim = "";
        }
        html += '<svg class="arrow" width="34" height="20" viewBox="0 0 34 20" aria-hidden="true" style="left:' + arrows[i] + 'px"><path d="M2 10h26M22 4l6 6-6 6" fill="none" stroke="' + col + '" stroke-width="2.5"' + dashAnim + '></path></svg>';
      }
    });
    // AI 投影在 #fg 前景层画（只画一次、更新不重建，T037 预检⑤），这里不放
    return html;
  }
  function trailingLabel(st) {
    if (st === "等待审核" || st === "等你确认") return { t: "你 · 决定", c: "var(--or)", dot: false };
    if (st === "待结论" || st === "结论中") return { t: "Claude · 结论", c: "var(--cy)", dot: true };
    return null;
  }
  // 列表视图 = 等你做的事（简版，点行看详情）
  function listView() {
    var todo = filteredList("等你做的事");
    if (!todo.length) return '<div class="muted-box" style="margin:14px">现在没有等你做的事。</div>';
    var rows = todo.map(function (x) {
      return '<tr data-uid="' + esc(x.uid) + '"><td class="num">' + esc(x["任务"] || "—") + '</td><td>' + esc(x["简称"] || "") +
        '</td><td>' + esc(x["阶段状态"] || "") + '</td><td><span class="tag ' + (x["要你做什么"] === "等你决定" ? "c-dec" : "c-hand") + '">' + esc(x["要你做什么"] || "") + '</span></td></tr>';
    }).join("");
    return '<div class="wrap" style="margin:8px 14px 14px"><table class="tbl"><tr><th>任务</th><th>简称</th><th>阶段 · 状态</th><th>要你做什么</th></tr>' + rows + '</table></div>';
  }

  // 7. 右栏任务详情
  function detail() {
    // 右栏和中间推荐显示同一个任务；选了项目就只认该项目的（T037 预检④）
    var x = resolveRec();
    // 没选项目时，推荐为空仍回退到第一个在进行/等你做的（右栏总有内容看）；选了项目则不跨项目回退
    if (!x && !state.proj) { var map = byUid(); x = (board()["正在进行"] || [])[0] || (board()["等你做的事"] || [])[0] || null; }
    // flex 列：标题/简称固定在上，内容区单独滚动，按钮固定在底（计划预检④）
    var pos = 'left:1286px;top:252px;width:376px;height:410px;padding:14px 16px;display:flex;flex-direction:column';
    if (!x) {
      var emptyMsg = state.proj ? "这个项目现在没有要处理的任务" : "点左边的卡片或表格行看详情。";
      return '<div class="pn" style="' + pos + '"><div class="ttl">任务详情</div><div class="muted-box" style="margin-top:10px">' + emptyMsg + '</div></div>';
    }
    var isTask = x["任务"] && x["任务"] !== "—";
    var rows = [];
    function row(k, v) { if (v) rows.push('<div class="row"><span class="k">' + k + '</span><span style="flex:1;min-width:0">' + v + '</span></div>'); }
    row("当前情况", esc(x["做什么"] || x["阶段状态"] || ""));
    if (x["卡住原因"]) row("卡住原因", '<span class="c-bad">' + esc(x["卡住原因"]) + '</span>');
    var where = '<span style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">';
    if (x["要你做什么"]) where += '<span class="chip ' + (x["要你做什么"] === "等你决定" ? "c-dec" : "c-hand") + '">' + esc(x["要你做什么"]) + '</span>';
    if (isTask) where += wsTags(x["工作空间"]);
    where += (x["指示"] ? '<span class="mu" style="flex-basis:100%">' + esc(x["指示"]) + '</span>' : "") + '</span>';
    if (x["要你做什么"] || isTask) row("在哪做", where);
    row("来源", esc(x["来源"] || ""));
    if (x["计划路径"]) row("计划路径", '<span style="display:flex;gap:6px;align-items:flex-start"><span class="clip2" title="' + esc(x["计划路径"]) + '" style="flex:1;min-width:0;font-size:12.5px">' + esc(x["计划路径"]) + '</span><button class="btn" data-copy="' + esc(x["计划路径"]) + '" aria-label="复制计划路径" style="height:24px;padding:0 8px;flex:none">⧉</button></span>');
    var rep = reportRow(x, isTask);
    var title = isTask ? ('任务详情 · <span class="num" style="font-size:14px">' + esc(x["任务"]) + '</span>') : esc(x["简称"] || "详情");
    return '<div class="pn" style="' + pos + '">' +
      '<div class="ttl" style="justify-content:space-between;flex:none"><span>' + title + '</span><span class="mu" data-close="1" style="cursor:pointer" aria-label="关闭">×</span></div>' +
      '<div style="font-size:18px;font-weight:700;margin:8px 0 10px;flex:none">' + esc(x["简称"] || "") + '</div>' +
      '<div class="detail-body" data-scroll="detail" style="flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;gap:9px">' + rows.join("") + rep + '</div>' +
      '<div style="display:flex;gap:8px;padding-top:12px;flex:none">' + detailButtons(x) + '</div></div>';
  }
  function reportRow(x, isTask) {
    if (x["报告"]) {
      if (state.detailFull) return '<div class="row"><span class="k">结果报告</span><span style="flex:1;min-width:0"><div class="report" data-scroll="report">' + esc(x["报告"]) + '</div><span class="c-ai" data-detailfull="1" style="cursor:pointer;font-size:13px">收起 ⌃</span></span></div>';
      var head = x["报告"].split("\n").slice(0, 3).join(" ").slice(0, 90);
      return '<div class="row"><span class="k">结果报告</span><span style="flex:1;min-width:0">' + esc(head) + '…<span class="c-ai" data-detailfull="1" style="cursor:pointer"> 展开全文 ⌄</span></span></div>';
    }
    if (isTask && (x["状态"] === "待检测" || x["状态"] === "待结论")) return '<div class="row"><span class="k">结果报告</span><span class="mu">计划里还没有填交付报告。</span></div>';
    return "";
  }
  function detailButtons(x) {
    var btns = [];
    if (x["复制"]) btns.push('<button class="btn pri" data-copy="' + esc(x["复制"]) + '" style="flex:1.4;justify-content:center">复制给 ' + esc(copyTo(x)) + '</button>');
    else if (x["状态"] === "卡住" && x["卡住原因"]) btns.push('<button class="btn pri" data-copy="' + esc(x["卡住原因"]) + '" style="flex:1.4;justify-content:center">复制问题</button>');
    btns.push('<button class="btn" data-exp="' + esc(x.uid || "") + '" style="flex:1;justify-content:center">看结果</button>');
    btns.push('<button class="btn" data-acc="' + esc(x["anchor"] || "") + '" style="flex:1;justify-content:center">怎么验收</button>');
    return btns.join("");
  }
  function copyTo(x) {
    if (x["kind"] === "merge") return "开发执行方";
    var st = x["状态"];
    if (st === "待执行") return x["ex"] || "开发执行方";
    if (st === "待检测") return x["ck"] || "测试执行方";
    return "规划方";
  }

  // 9. 底部队列
  function queueBlock() {
    var running = filteredList("正在进行");
    var todo = filteredList("等你做的事");
    var done = filteredList("已完成");
    var handoff = todo.filter(function (t) { return t["要你做什么"] === "等你转交"; });
    var decide = todo.filter(function (t) { return t["要你做什么"] === "等你决定"; });
    var tabs = [["queue", "执行队列", running], ["handoff", "待处理", handoff], ["decide", "决定", decide], ["done", "已完成", done]];
    if (["queue", "handoff", "decide", "done"].indexOf(state.tab) < 0) state.tab = "queue";
    var tabBar = tabs.map(function (t) {
      return '<button class="btn" data-tab="' + t[0] + '" style="height:38px;' + (state.tab === t[0] ? "background:color-mix(in srgb,var(--cy) 24%,transparent);font-weight:600" : "") + '">' + t[1] + ' (' + t[2].length + ')</button>';
    }).join("");
    var list = (tabs.filter(function (t) { return t[0] === state.tab; })[0] || tabs[0])[2];
    var cards = list.length ? list.map(qcard).join("") : '<div class="muted-box">这里暂时是空的。</div>';
    return '<div class="pn" style="left:322px;top:706px;width:832px;height:188px;padding:10px 14px">' +
      '<div style="display:flex;gap:8px;margin-bottom:10px">' + tabBar + '</div>' +
      '<div data-scroll="qcards" style="display:flex;gap:14px;overflow-x:auto;padding-bottom:4px">' + cards + '</div></div>';
  }
  function qcard(x) {
    var icon = pic("icon-project-" + projIcon(x["项目"]), 40, 40);
    var mid;
    if (x["seg_epoch"]) {
      var lim = x["超时上限分钟"] || x["limit"];
      var limTxt = lim ? ' · 上限 ' + lim + ' 分钟' : "";
      mid = '<div class="mu" style="font-size:13px">◷ 已用 <span class="num used" data-start="' + x["seg_epoch"] + '"' + (lim ? ' data-limit="' + lim + '"' : "") + '>' + esc(x["用时"] || "—") + '</span>' + limTxt + '</div>' +
        (lim ? '<div class="bar"><i class="usedbar" data-start="' + x["seg_epoch"] + '" data-limit="' + lim + '"></i></div>' : '<div class="bar"></div>');
    } else {
      var c = x["状态"] === "通过" ? "c-ok" : x["状态"] === "不通过" ? "c-bad" : "mu";
      mid = '<div class="' + c + '" style="font-size:13px;margin:4px 0 8px">' + esc(x["阶段状态"] || x["状态"] || "") + '</div>';
    }
    // 超时（已用 > 上限）的卡整张红闪，和卡住的卡一样（T037 预检③）；tick() 每秒再按实时用时增减 over
    var overCls = (x["seg_epoch"] && x["over"]) ? " over" : "";
    return '<div class="qc' + overCls + '" data-uid="' + esc(x.uid || "") + '">' + icon +
      '<div style="font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><span class="num" style="font-size:13px">' + esc(x["任务"] || "—") + '</span> ' + esc(x["简称"] || "") + '</div>' +
      mid + '<div class="wsrow">' + wsTagsQueue(x["工作空间"]) + '</div></div>';
  }

  // 10. AI 运行状态
  function aiStatus(absolute) {
    var ai = board()["AI"] || [];
    var slug = { "Claude": "claude", "Claude Code": "claude-code", "Codex": "codex", "规划方": "claude", "开发执行方": "claude-code", "测试执行方": "codex" };
    var cells = ai.map(function (r) {
      var tasks = (r["任务"] || []).filter(function (t) { return !state.proj || t["项目"] === state.proj; });
      var busy = tasks.length, line, cls = "ai";
      if (busy) {
        cls = "ai busy";
        // 每个任务一行、不换行；多任务放不下时汇总成“Txxx 等 N 个”，明细放 title（计划预检⑥）
        var anyOver = tasks.some(function (t) { return t["over"]; });
        var full = tasks.map(function (t) { return (t["tid"] || t["任务"] || "") + " · " + (t["用时"] || "") + (t["over"] ? " · 超时" : ""); }).join("；");
        var detail2;
        if (busy === 1) {
          var t0 = tasks[0];
          detail2 = '<div class="aitask' + (t0["over"] ? " over" : "") + '" title="' + esc(full) + '"><span class="num">' + esc(t0["tid"] || t0["任务"] || "") + '</span> · <span class="num used" data-start="' + (t0["seg_epoch"] || "") + '"' + (t0["limit"] ? ' data-limit="' + t0["limit"] + '"' : "") + '>' + esc(t0["用时"] || "") + '</span></div>';
        } else {
          detail2 = '<div class="aitask' + (anyOver ? " over" : "") + '" title="' + esc(full) + '"><span class="num">' + esc(tasks[0]["tid"] || tasks[0]["任务"] || "") + '</span> 等 ' + busy + ' 个</div>';
        }
        line = '<div class="c-ai" style="font-size:13.5px;margin-top:4px">● 执行中 ' + busy + ' 个</div>' + detail2;
      } else if (r["名字"] === "规划方" || r["名字"] === "Claude") {
        line = '<div class="c-ok" style="font-size:13.5px;margin-top:4px">✓ 空闲</div>';
      } else {
        line = '<div class="c-mu" style="font-size:13.5px;margin-top:4px">◷ 等待任务</div>';
      }
      return '<div class="' + cls + '"><div style="font-weight:600">' + esc(r["名字"]) + '</div>' + line + pic("ai-status-podium-" + (slug[r["名字"]] || "claude"), r["名字"] === "Claude" ? 132 : 134, 42) + '</div>';
    }).join("");
    var pos = absolute ? 'left:1172px;top:706px;width:490px;height:188px;padding:10px 12px' : "";
    var cls = absolute ? "pn" : "pn";
    return '<div class="' + cls + '" style="' + pos + '">' +
      '<div class="ttl" style="margin-bottom:8px"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--cy)" stroke-width="2" aria-hidden="true"><path d="M2 12h4l3-8 4 16 3-8h6"></path></svg>AI 运行状态</div>' +
      '<div style="display:flex;gap:8px">' + cells + '</div></div>';
  }

  /* ========== 主屏 ========== */
  function homeView() {
    return header() + overview() + meterCards() + sideProjects(true) + recommend() + detail() + queueBlock() + aiStatus(true);
  }

  /* ========== 另外四个视图：顶栏 + 左栏项目 + 一个大面板（计划 2.1） ========== */
  function viewFrame(content) {
    return header() + sideProjects(false) + '<div class="pn vbody" data-scroll="viewbody">' + content + '</div>';
  }
  function modTask(x) {
    if (!x["模块"] || (!x["tid"] && (!x["任务"] || x["任务"] === "—"))) return esc(x["简称"] || "");
    var ms = x["模块简称"] || "";
    var where = esc((x["项目"] || "") + (x["版本"] && x["版本"] !== "—" ? " " + x["版本"] : ""));
    var first = '<b>' + esc(x["模块"]) + (ms ? " " + esc(ms) : "") + '</b> <span class="mu">· ' + where + '</span>';
    return first + ((x["简称"] === ms) ? "" : '<div>' + esc(x["简称"] || "") + '</div>');
  }
  function isExp(id) { return state.expanded.indexOf(id) >= 0; }

  function aiView() {
    var running = filteredList("正在进行");
    return viewFrame('<div style="margin-bottom:14px">' + aiStatus(false) + '</div><div class="vhead">正在进行</div>' + nowTable(running));
  }
  function nowTable(list) {
    if (!list.length) return '<div class="muted-box">现在没有 AI 在做事。</div>';
    var rows = list.map(function (n) {
      var used = n["seg_epoch"] ? '<span class="num used" data-start="' + n["seg_epoch"] + '"' + (n["limit"] ? ' data-limit="' + n["limit"] + '"' : "") + '>' + esc(n["用时"] || "—") + '</span>' : esc(n["用时"] || "—");
      return '<tr class="' + (n["over"] ? "over" : "") + '" data-uid="' + esc(n.uid || "") + '"><td class="num">' + esc(n["任务"] || "—") + '</td><td>' + modTask(n) + '</td><td>' + wsTags(n["工作空间"]) + '</td><td>' + esc(n["类型"] || "—") + '</td><td><span class="tag t-run">' + esc(n["阶段状态"] || "") + '</span></td><td>' + esc(n["做什么"] || "") + '</td><td class="mu">' + esc(n["开始"] || "—") + '</td><td>' + used + '</td></tr>';
    }).join("");
    return '<div class="wrap"><table class="tbl"><tr><th>任务</th><th>模块 · 任务</th><th>在哪做</th><th>类型</th><th>阶段 · 状态</th><th>在做什么</th><th>从几点开始</th><th>已用时</th></tr>' + rows + '</table></div>';
  }
  function manualView() {
    var todo = filteredList("等你做的事");
    return viewFrame('<div class="vhead">等你做的事</div>' +
      '<p class="mu"><span class="tag c-dec">等你决定</span> 要你拍板；<span class="tag c-hand">等你转交</span> 把东西交给另一个 AI。排序：卡住 → 紧急 → 你刚处理过的 → 其余。</p>' + todoTable(todo));
  }
  function sortTodoStuck(todo) {
    return todo.slice().sort(function (a, b) { return (a["状态"] === "卡住" ? 0 : 1) - (b["状态"] === "卡住" ? 0 : 1); });
  }
  function todoTable(list) {
    if (!list.length) return '<div class="muted-box">现在没有等你做的事。</div>';
    list = sortTodoStuck(list);
    var out = '<div class="wrap"><table class="tbl"><tr><th>任务</th><th>模块 · 任务</th><th>在哪做</th><th>类型</th><th>阶段 · 状态</th><th>要你做什么</th><th>从哪拿 → 送到哪</th><th>操作</th></tr>';
    list.forEach(function (x) {
      var tcls = (x["要你做什么"] === "等你决定" || x["要你做什么"] === "没登记任务") ? "c-dec" : "c-hand";
      var stage = esc(x["阶段状态"] || "") + (x["卡住原因"] ? '<div class="over">要你决定：' + esc(x["卡住原因"]) + '</div>' : "");
      out += '<tr data-uid="' + esc(x.uid || "") + '"><td class="num">' + esc(x["任务"] || "—") + '</td><td>' + modTask(x) + '</td><td>' + (x["在哪做"] ? esc(x["在哪做"]) : "—") + '</td><td>' + esc(x["类型"] || "—") + '</td><td>' + stage + '</td><td><span class="tag ' + tcls + '">' + esc(x["要你做什么"] || "") + '</span></td><td>' + esc(x["从哪拿"] || "—") + '</td><td>' + opCell(x) + '</td></tr>';
      if (x["操作"] === "看结果" && isExp(x.uid)) out += '<tr><td colspan="8">' + reportBlock(x) + '</td></tr>';
    });
    return out + '</table></div>';
  }
  function opCell(x) {
    var btns = [];
    if (x["操作"] === "看结果") btns.push('<button class="btn" data-exp="' + esc(x.uid) + '">' + (isExp(x.uid) ? "收起" : "看结果") + '</button>');
    if (x["操作"] === "看计划" && x["计划路径"]) btns.push('<button class="btn" data-copy="' + esc(x["计划路径"]) + '">复制计划路径</button>');
    if (x["操作"] === "怎么验收") btns.push('<button class="btn" data-acc="' + esc(x["anchor"] || "") + '">怎么验收</button>');
    if (x["状态"] === "卡住" && x["卡住原因"]) btns.push('<button class="btn" data-copy="' + esc(x["卡住原因"]) + '">复制问题</button>');
    if (x["复制"]) btns.push('<button class="btn pri" data-copy="' + esc(x["复制"]) + '">复制</button>');
    return btns.join(" ") || '<span class="mu">—</span>';
  }
  function reportBlock(x) {
    var rep = x["报告"] ? '<div class="report" data-scroll="report-' + esc(x.uid || "") + '">' + esc(x["报告"]) + '</div>' : '<div class="muted-box">计划里还没有填交付报告。</div>';
    var plan = x["计划路径"] ? '<div class="mu" style="margin-top:4px">计划：<code>' + esc(x["计划路径"]) + '</code></div>' : "";
    return rep + plan;
  }
  function moduleView() {
    var versions = (board()["模块管理"] || []).filter(function (v) { return !state.proj || v["项目"] === state.proj; });
    if (!versions.length) return viewFrame('<div class="muted-box">没有开发中的版本。</div>');
    var body = versions.map(function (v) {
      var active = v["模块"].filter(function (m) { return !m["通过"]; });
      var passed = v["模块"].filter(function (m) { return m["通过"]; });
      var plans = (v["计划"] && v["计划"].length) ? '<div class="mu" style="margin:4px 0">给 Codex 的计划：' + v["计划"].map(function (p) { return esc(p["状态"]) + " " + esc(baseName(p["路径"])); }).join("；") + '</div>' : "";
      var head = '<div class="vhead">' + esc(v["项目"]) + ' ' + esc(v["版本"]) + ' <span class="mu">' + esc(v["阶段"] || "") + '</span></div>' +
        '<div class="mu">模块清单最后更新：' + esc(v["清单时间"]) + (v["读不到"] && v["读不到"].length ? ' · 读不到：' + esc(v["读不到"].join("、")) : "") + '</div>' + plans;
      var tbl = active.length ? modTable(active, true) : '<div class="muted-box">模块都通过了。</div>';
      var pass = passed.length ? '<details style="margin-top:10px"><summary class="mu" style="cursor:pointer">已通过 ' + passed.length + ' 个模块（点开看）</summary>' + modTable(passed, false) + '</details>' : "";
      return '<div style="margin-bottom:18px">' + head + tbl + pass + '</div>';
    }).join("");
    return viewFrame(body + overviewTable());
  }
  function overviewTable() {
    var ov = (board()["版本总览"] || []).filter(function (o) { return !state.proj || o["项目"] === state.proj; });
    if (!ov.length) return "";
    var rows = ov.map(function (o) { return '<tr><td>' + esc(o["项目"]) + '</td><td class="num">' + esc(o["版本"]) + '</td><td>' + esc(o["阶段"] || "") + '</td><td class="mu">' + esc(o["模块"] || "—") + '</td></tr>'; }).join("");
    return '<div class="vhead">所有没归档的版本</div><div class="wrap"><table class="tbl"><tr><th>项目</th><th>版本</th><th>阶段</th><th>模块</th></tr>' + rows + '</table></div>';
  }
  var MOD_COLS = ["后端", "前端", "自审", "检验", "状态", "分支"];
  function modTable(mods, warn) {
    var head = '<tr><th>编号</th><th>简称</th><th>模块</th><th>等级</th><th>模块阶段</th><th>当前任务</th>' +
      MOD_COLS.map(function (c) { return "<th>" + c + "</th>"; }).join("") + '<th>球在谁手里</th><th>最近变化</th><th>最近提交</th>' + (warn ? "<th>提醒</th>" : "") + '</tr>';
    var rows = mods.map(function (m) {
      var cells = MOD_COLS.map(function (c) {
        var ci = m["栏"][c];
        var t = ci["类"] ? '<span class="tag t-' + ci["类"] + '">' + esc(ci["词"]) + '</span>' : (esc(ci["词"]) + (ci["问题"] ? " ⚠" : ""));
        return '<td title="' + esc(ci["原文"]) + '">' + t + '</td>';
      }).join("");
      return '<tr><td>' + esc(m["编号"]) + '</td><td>' + esc(m["简称"]) + '</td><td>' + esc(m["模块"]) + '</td>' +
        '<td><span class="tag t-idle">' + esc(m["等级"]) + '</span></td><td><span class="tag t-' + m["阶段类"] + '">' + esc(m["阶段"]) + '</span></td>' +
        '<td class="num">' + esc(m["当前任务"]) + '</td>' + cells + '<td>' + esc(m["球"]) + '</td>' +
        '<td class="mu">' + esc(m["变化"] || "—") + '</td><td class="mu">' + esc(m["提交"] || "—") + '</td>' +
        (warn ? ('<td>' + (m["落后"] ? '<span class="tag t-bad" title="' + esc(m["落后"]) + '">可能落后</span>' : "") + '</td>') : "") + '</tr>';
    }).join("");
    return '<div class="wrap"><table class="tbl">' + head + rows + '</table></div>';
  }
  function acceptView() {
    var acc = (board()["验收"] || []).filter(function (a) { return !state.proj || a["项目"] === state.proj; });
    var body = acc.length ? acc.map(function (a) {
      var hl = (state.accHl && a["anchor"] === state.accHl) ? " hl" : "";
      var note = a["原文"] ? '<div class="mu">计划还没写“你怎么验收”，下面是第 8 节验收路径原文：<code>' + esc(a["路径"]) + '</code></div>' : "";
      return '<div class="acccard' + hl + '" id="' + esc(a["anchor"]) + '"><div class="vhead" style="font-size:15px">' + esc(a["标题"]) + '</div>' + note + (a["行"] || '<div class="muted-box">计划里没找到验收路径。</div>') + '</div>';
    }).join("") : '<div class="muted-box">现在没有等你验收的模块。</div>';
    return viewFrame('<p class="mu">每个等你验收的模块怎么验收。看完回 Claude 一句“Mxx 通过”，有不对的告诉它第几步、看到了什么。</p>' + body);
  }

  function renderInner() {
    switch (state.view) {
      case "ai": return aiView();
      case "manual": return manualView();
      case "module": return moduleView();
      case "accept": return acceptView();
      default: return homeView();
    }
  }

  /* ========== 背景（#bg，只建一次；装饰图片随视图切换重建，但不随 10 秒轮询重建） ========== */
  function bgHome() {
    // 品牌标志、进度环图片、山体、地球、AI 投影——图片 + 代码画的转动叠加
    // 品牌标志移到顶栏、AI 投影移到推荐面板内（都在面板之上，不被 backdrop-filter 糊住，见计划预检①③）
    return '' +
      '<div class="floor deco" aria-hidden="true"></div>' +
      // 总览进度环底图（慢转）——不在任何面板下方，保持清晰
      '<div class="deco" style="position:absolute;left:20px;top:84px;width:180px;height:155px">' +
        pic("project-progress-ring", 180, 155, "", "position:absolute;left:0;top:0;transform-origin:90px 78px;animation:spin 40s linear infinite") + '</div>' +
      // 山体（上下浮动）——在面板上方，不被糊
      '<div class="deco" aria-hidden="true" style="position:absolute;left:582px;top:64px;width:513px;height:183px;animation:float 9s ease-in-out infinite">' + pic("holographic-terrain", 513, 183) + '</div>' +
      // 地球——不在任何面板下方
      globeScene();
  }
  // AI 投影场景：画在 #fg 前景层（board 坐标，在面板之上、清晰可见，又只画一次不随数据更新重建，T037 预检①⑤）
  function aiScene() {
    return '<div class="deco" aria-hidden="true" style="position:absolute;left:306px;top:446px;width:959px;height:242px">' +
      pic("holographic-ai-scene", 959, 242) +
      '<svg width="959" height="242" viewBox="0 0 959 242" style="position:absolute;inset:0">' +
        '<ellipse cx="482" cy="62" rx="150" ry="20" fill="none" stroke="var(--cy)" stroke-opacity=".75" stroke-width="1.6" stroke-dasharray="10 14" class="dash"></ellipse>' +
        /* 底座两层光圈一快一慢：内圈 rx300 保持 2.2 秒、外圈 rx400 改 4 秒，方向相反（T037 预检⑥） */
        '<ellipse cx="480" cy="205" rx="300" ry="30" fill="none" stroke="var(--cy)" stroke-opacity=".6" stroke-width="1.5" stroke-dasharray="14 18" class="dash"></ellipse>' +
        '<ellipse cx="480" cy="210" rx="400" ry="38" fill="none" stroke="var(--cy)" stroke-opacity=".35" stroke-width="1.2" stroke-dasharray="4 12" class="dash rev" style="animation-duration:4s"></ellipse>' +
        '<circle cx="270" cy="128" r="54" fill="none" stroke="var(--cy)" stroke-opacity=".6" stroke-width="1.4" stroke-dasharray="4 10" class="orb"></circle>' +
        '<circle cx="481" cy="160" r="64" fill="none" stroke="var(--cy)" stroke-opacity=".6" stroke-width="1.4" stroke-dasharray="4 10" class="orb rev"></circle>' +
        '<circle cx="722" cy="128" r="54" fill="none" stroke="var(--cy)" stroke-opacity=".6" stroke-width="1.4" stroke-dasharray="4 10" class="orb"></circle></svg>' +
      '<div class="beam" style="left:60px"></div><div class="beam" style="right:60px;animation-delay:-1.5s"></div></div>';
  }
  function globeScene() {
    return '<div class="deco" aria-hidden="true" style="position:absolute;left:0;top:641px;width:308px;height:298px;animation:float 11s ease-in-out infinite">' +
      pic("holographic-globe", 308, 298) +
      '<div style="position:absolute;left:21px;top:11px;width:254px;height:254px;border-radius:50%;overflow:hidden">' +
        '<div class="gband"></div>' +
        '<svg width="254" height="254" viewBox="0 0 254 254" style="position:absolute;inset:0">' +
          '<ellipse class="mer" cx="127" cy="127" rx="125" ry="125" fill="none"></ellipse>' +
          '<ellipse class="mer" cx="127" cy="127" rx="125" ry="125" fill="none" style="animation-delay:-3s"></ellipse>' +
          '<ellipse class="mer" cx="127" cy="127" rx="125" ry="125" fill="none" style="animation-delay:-6s"></ellipse>' +
          '<ellipse class="mer" cx="127" cy="127" rx="125" ry="125" fill="none" style="animation-delay:-9s"></ellipse></svg></div>' +
      '<svg width="308" height="298" viewBox="0 0 308 298" style="position:absolute;inset:0"><ellipse class="orbit" cx="150" cy="150" rx="150" ry="34" fill="none" transform="rotate(-14 150 150)"></ellipse></svg></div>';
  }
  function bgFor(view) { return view === "home" ? bgHome() : '<div class="floor deco" aria-hidden="true"></div>'; }
  // 前景层（在面板之上）：品牌标志 + AI 投影——只画一次、只在视图/流程视图切换时重建，不随 10 秒更新重建（T037 预检①⑤）
  function fgFor(view, recView) {
    var brand = '<div class="deco" style="position:absolute;left:24px;top:8px;width:70px;height:62px">' +
      '<svg width="70" height="62" viewBox="0 0 70 62" aria-hidden="true" style="position:absolute;inset:0;animation:spin 16s linear infinite"><circle cx="35" cy="31" r="29" fill="none" stroke="var(--cy)" stroke-opacity=".7" stroke-width="1.5" stroke-dasharray="3 7"></circle></svg>' +
      pic("brand-logo", 70, 59, "", "position:absolute;left:0;top:2px;animation:logo 4s ease-in-out infinite") + '</div>';
    var scene = (view === "home" && recView === "flow") ? aiScene() : "";
    return brand + scene;
  }

  /* ========== 渲染 + 缩放 + 保持位置 ========== */
  var board_el = null, bg = null, deck = null, fg = null, bgView = null, fgKey = null;
  function ensureStage() {
    if (board_el) return;
    var app = document.getElementById("app");
    var boot = document.getElementById("boot");
    if (boot && boot.parentNode) boot.parentNode.removeChild(boot);
    app.innerHTML = '<div class="stage" id="stage"><div class="board" id="board"><div id="bg" aria-hidden="true"></div><div id="deck"></div><div id="fg" aria-hidden="true"></div></div></div>';
    board_el = document.getElementById("board");
    bg = document.getElementById("bg");
    deck = document.getElementById("deck");
    fg = document.getElementById("fg");
    if (!document.getElementById("zoomtoast")) {   // 显示大小提示（放在 board 外，不受缩放/transform 影响）
      var zt = document.createElement("div"); zt.id = "zoomtoast"; zt.className = "ztoast";
      document.body.appendChild(zt);
    }
    window.addEventListener("resize", fit);
  }
  // 显示大小（T037 第7处）：
  //  auto  —— 等比缩放铺满窗口、居中、不出整页滚动条（transform-origin 0 0，缩放+平移居中）
  //  固定  —— 画布按 1672×941×比例用 CSS zoom 显示，比窗口大就出页面滚动条、浏览器 Cmd+ 能再放大，比窗口小就居中
  function fit() {
    if (!board_el) return;
    var stage = document.getElementById("stage");
    if (state.zoom === "auto" || !ZOOM_RATIO[state.zoom]) {
      if (stage) stage.classList.remove("zoomfix");
      board_el.style.zoom = "";
      var k = Math.min(window.innerWidth / CW, window.innerHeight / CH);
      board_el.style.transform = "translate(" + ((window.innerWidth - CW * k) / 2) + "px," + ((window.innerHeight - CH * k) / 2) + "px) scale(" + k + ")";
    } else {
      if (stage) stage.classList.add("zoomfix");
      board_el.style.transform = "none";
      board_el.style.zoom = ZOOM_RATIO[state.zoom];   // 固定档位：不随窗口重算，浏览器放大就能放大
    }
  }
  var zoomToastTimer = null;
  function showZoomToast(text) {
    var el = document.getElementById("zoomtoast"); if (!el) return;
    el.textContent = "显示大小 " + text; el.classList.add("show");
    if (zoomToastTimer) clearTimeout(zoomToastTimer);
    zoomToastTimer = setTimeout(function () { el.classList.remove("show"); }, 1500);
  }
  function setZoom(z, rerender) {
    if (ZOOM_LEVELS.indexOf(z) < 0) z = "auto";
    state.zoom = z; lsSet("board-zoom", z);
    if (rerender) render(); else fit();
    showZoomToast(zoomLabel(z));
  }
  function applyTheme() {
    var cls = themeClass() + (state.orig ? " orig" : " soft");
    document.body.className = themeClass();
    if (board_el) board_el.className = "board " + cls;
  }
  function render() {
    ensureStage();
    applyTheme();
    // 背景/前景装饰只在视图（或流程视图）变了时重建，10 秒轮询数据更新不重建、动画不从头开始（T037 预检⑤）
    if (bgView !== state.view) { bg.innerHTML = bgFor(state.view); bgView = state.view; }
    var fk = state.view + ":" + state.recView;
    if (fgKey !== fk) { fg.innerHTML = fgFor(state.view, state.recView); fgKey = fk; }
    // 记下各可滚动区的 scrollTop 和 scrollLeft（含展开报告、队列横滚），重画后都恢复（T034 / T037 预检⑤）
    var scrolls = {};
    deck.querySelectorAll("[data-scroll]").forEach(function (el) { scrolls[el.getAttribute("data-scroll")] = { t: el.scrollTop, l: el.scrollLeft }; });
    deck.innerHTML = renderInner();
    deck.querySelectorAll("[data-scroll]").forEach(function (el) {
      var key = el.getAttribute("data-scroll"), s = scrolls[key];
      if (s) { el.scrollTop = s.t; el.scrollLeft = s.l; }
    });
    if (state.view === "accept" && state.accHl) {
      var a = document.getElementById(state.accHl);
      if (a && a.scrollIntoView) { a.scrollIntoView({ block: "center" }); }
      state.accHl = "";
    }
    fit();
    tick();
  }

  /* ---------- 每秒：时钟 + 已用时 + 超时 ---------- */
  function tick() {
    try {
      var now = new Date();
      var t = new Intl.DateTimeFormat("zh-CN", { timeZone: "America/Los_Angeles", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(now);
      var d = new Intl.DateTimeFormat("zh-CN", { timeZone: "America/Los_Angeles", year: "numeric", month: "2-digit", day: "2-digit", weekday: "short" }).format(now);
      var ce = document.getElementById("clock"); if (ce) ce.textContent = t;
      var de = document.getElementById("cdate"); if (de) de.innerHTML = "<div>" + esc(d) + "</div><div class=\"mu\">洛杉矶时间</div>";
    } catch (e) {}
    var nowSec = Date.now() / 1000;
    document.querySelectorAll(".used[data-start]").forEach(function (el) {
      var start = parseFloat(el.getAttribute("data-start"));
      if (!start) return;
      var used = Math.max(0, nowSec - start), lim = el.getAttribute("data-limit");
      var over = lim && used > parseFloat(lim) * 60;
      el.innerHTML = fmtDur(used) + (over ? ' <span class="over">· 超时</span>' : "");
    });
    document.querySelectorAll(".live[data-start]").forEach(function (el) {
      var start = parseFloat(el.getAttribute("data-start"));
      if (start) el.textContent = fmtSec(Math.max(0, nowSec - start));
    });
    document.querySelectorAll(".usedbar[data-start]").forEach(function (el) {
      var start = parseFloat(el.getAttribute("data-start")), lim = parseFloat(el.getAttribute("data-limit"));
      if (!start || !lim) return;
      var pct = Math.min(100, Math.max(0, (nowSec - start) / (lim * 60) * 100));
      el.style.width = pct.toFixed(0) + "%";
      var over = (nowSec - start) > lim * 60;
      el.classList.toggle("over", over);
      var card = el.closest && el.closest(".qc");          // 超时时整张队列卡也红闪（T037 预检③）
      if (card) card.classList.toggle("over", over);
    });
  }

  /* ---------- 10 秒更新 ---------- */
  var reloadSeq = 0;
  function pollData() {
    reloadSeq++;
    var s = document.createElement("script");
    s.src = DATAFILE + "?t=" + reloadSeq + "_" + Date.now();
    s.onload = function () {
      if (board()["生成时间"] !== state.lastStamp) onNewData();
      s.parentNode && s.parentNode.removeChild(s);
    };
    s.onerror = function () { s.parentNode && s.parentNode.removeChild(s); };
    document.head.appendChild(s);
  }
  function onNewData() {
    var first = state.lastStamp === null;
    if (!first) playSoundFor(state.prevSnap, snapshot());
    state.lastStamp = board()["生成时间"];
    state.prevSnap = snapshot();
    render();
  }

  /* ---------- 音效 ---------- */
  function snapshot() {
    var b = board();
    return {
      待处理: (b["等你做的事"] || []).filter(function (x) { return x["要你做什么"] === "等你决定" || x["要你做什么"] === "等你转交"; }).map(function (x) { return x.uid; }),
      通过: (b["已完成"] || []).filter(function (x) { return x["状态"] === "通过"; }).map(function (x) { return x["任务"]; }),
      卡住: (b["等你做的事"] || []).filter(function (x) { return x["状态"] === "卡住"; }).map(function (x) { return x.uid; }),
      超时: (b["正在进行"] || []).filter(function (x) { return x["over"]; }).map(function (x) { return x.uid; })
    };
  }
  function playSoundFor(prev, cur) {
    if (!prev) return;
    function added(before, after) { return after.some(function (x) { return before.indexOf(x) < 0; }); }
    if (added(prev["卡住"], cur["卡住"]) || added(prev["超时"], cur["超时"])) { playSound("alert"); return; }
    if (added(prev["通过"], cur["通过"])) { playSound("done"); return; }
    if (added(prev["待处理"], cur["待处理"])) { playSound("new"); return; }
  }
  function playSound(kind) {
    if (state.muted || !state.soundReady) return;
    try { new Audio("../scripts/assets/sounds/" + kind + ".mp3").play().catch(function () {}); } catch (e) {}
  }

  /* ---------- 事件 ---------- */
  function onClick(e) {
    var t = e.target;
    var nav = t.closest("[data-view]");
    if (nav) { state.view = nav.getAttribute("data-view"); ssSet("board-view", state.view); state.bell = state.setmenu = false; render(); return; }
    var proj = t.closest("[data-proj]");
    if (proj) {
      state.proj = proj.getAttribute("data-proj"); ssSet("board-proj", state.proj);
      state.sel = ""; ssSet("board-sel", "");   // 切项目清掉之前点选的任务，一定落到该项目的推荐或正在进行（计划 2.2）
      render(); return;
    }
    if (t.closest("[data-backrec]")) { state.sel = ""; ssSet("board-sel", ""); render(); return; }
    var copy = t.closest("[data-copy]");
    if (copy) { doCopy(copy); return; }
    var dfull = t.closest("[data-detailfull]");
    if (dfull) { state.detailFull = !state.detailFull; render(); return; }
    var expEl = t.closest("[data-exp]");
    if (expEl) {
      var id = expEl.getAttribute("data-exp");
      if (state.view === "home") { state.sel = id; ssSet("board-sel", id); state.detailFull = true; render(); return; }
      var i = state.expanded.indexOf(id);
      if (i >= 0) state.expanded.splice(i, 1); else state.expanded.push(id);
      ssSet("board-exp", JSON.stringify(state.expanded)); render(); return;
    }
    var acc = t.closest("[data-acc]");
    if (acc) { state.view = "accept"; ssSet("board-view", "accept"); state.accHl = acc.getAttribute("data-acc"); render(); return; }
    if (t.closest("[data-close]")) { state.sel = ""; ssSet("board-sel", ""); render(); return; }
    if (t.closest("#bell")) { state.bell = !state.bell; state.setmenu = false; render(); return; }
    if (t.closest("#setbtn")) { state.setmenu = !state.setmenu; state.bell = false; render(); return; }
    var th = t.closest("[data-th]");
    if (th) { state.theme = th.getAttribute("data-th"); lsSet("board-theme", state.theme); state.setmenu = false; render(); return; }
    var zm = t.closest("[data-zoom]");
    if (zm) { state.setmenu = false; setZoom(zm.getAttribute("data-zoom"), true); return; }
    if (t.closest("#sound")) { toggleSound(); return; }
    var tab = t.closest("[data-tab]");
    if (tab) { state.tab = tab.getAttribute("data-tab"); ssSet("board-tab", state.tab); render(); return; }
    var rv = t.closest("[data-rv]");
    if (rv) { state.recView = rv.getAttribute("data-rv"); ssSet("board-recview", state.recView); render(); return; }
    var uidEl = t.closest("[data-uid]");
    if (uidEl && uidEl.getAttribute("data-uid")) { state.sel = uidEl.getAttribute("data-uid"); ssSet("board-sel", state.sel); state.detailFull = false; render(); return; }
    if ((state.bell || state.setmenu) && !t.closest(".dropdown") && !t.closest(".menu")) { state.bell = state.setmenu = false; render(); }
  }
  function doCopy(btn) {
    var text = btn.getAttribute("data-copy") || "";
    function ok() { var o = btn.textContent; btn.textContent = "已复制"; setTimeout(function () { btn.textContent = o; }, 1500); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, fallback);
    else fallback();
    function fallback() {
      var ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); ok(); } catch (e) {}
      document.body.removeChild(ta);
    }
  }
  function toggleSound() { state.muted = !state.muted; lsSet("board-mute", state.muted ? "1" : "0"); render(); }
  function markSoundReady() { state.soundReady = true; }

  /* ---------- 启动 ---------- */
  // 键盘 + / - 在四档显示大小之间切换（输入框里不触发；按住 Cmd/Ctrl 的留给浏览器自己缩放）
  function onKey(e) {
    var tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || (e.target && e.target.isContentEditable)) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    var dir = (e.key === "+" || e.key === "=") ? 1 : (e.key === "-" || e.key === "_") ? -1 : 0;
    if (!dir) return;
    var i = ZOOM_LEVELS.indexOf(state.zoom); if (i < 0) i = 0;
    var ni = Math.max(0, Math.min(ZOOM_LEVELS.length - 1, i + dir));
    if (ni === i) return;
    e.preventDefault();
    setZoom(ZOOM_LEVELS[ni], state.setmenu);   // 菜单开着才需要重渲染更新打勾
  }

  function boot() {
    document.addEventListener("click", onClick, true);
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", markSoundReady, { once: true });
    document.addEventListener("keydown", markSoundReady, { once: true });
    var m = /[?&]theme=(dark|light)/.exec(location.search);   // ?theme= 临时指定主题（不记住），方便截图/分享
    if (m) state.theme = m[1];
    var mv = /[?&]view=(home|ai|manual|module|accept)/.exec(location.search);
    if (mv) state.view = mv[1];
    var msel = /[?&]sel=([^&]+)/.exec(location.search);                    // ?sel=任务号 临时选中某任务（截图/分享用）
    if (msel) state.sel = decodeURIComponent(msel[1]);
    var storedProj = null;
    try { storedProj = sessionStorage.getItem("board-proj"); } catch (e) {}
    if (storedProj === null && board()["默认项目"]) state.proj = board()["默认项目"];
    state.lastStamp = board()["生成时间"] || null;
    state.prevSnap = snapshot();
    render();
    setInterval(tick, 1000);
    setInterval(pollData, 10000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
