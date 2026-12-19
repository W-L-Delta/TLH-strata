/* TLH-strata frontend: no framework, no build step, no external network. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const ACTIVE_KEY = "tlh-strata-active";
  const WORKSPACE_KEY = "tlh-strata-workspace";
  const THEME_KEY = "tlh-strata-theme";
  const EFFORT_LABELS = { "": "默认", none: "关闭", low: "低", high: "高", xhigh: "超高" };
  const S = {
    state: null,
    activeId: null,
    active: null,
    streaming: false,
    abort: null,
    streamMsgId: null,
    localSending: false,
    renderTimer: null,
    convSig: "",
    autoScroll: true,
    gotStart: false,
    consoleOpen: false,
    settingsOpen: false,
    profileAvatarDraft: "",
    profileSaving: false,
    effortSaving: false,
    lastBusy: false,
    wasConnected: false,
    polling: false,
    toastSeq: 0,
    activeWsId: null,
    onboardingOpen: false,
    onboardingSaving: false,
    rootSaving: false,
    pickerOpen: false,
    pickerPath: "",
    pickerDir: "",
    pickerFile: "",
    pickerMode: "folder",
    pickerResolve: null,
    modelInspecting: false,
    modelApplying: false,
    modelProbe: null,
    modelProbePath: "",
  };

  // --------------------------------------------------------------- utilities
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function fmtNumber(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return "0";
    return Math.round(n).toLocaleString("zh-CN");
  }
  function fmtContext(value) {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return "—";
    return n >= 1024 ? Math.round(n / 1024) + "K" : String(n);
  }
  function fmtSpeed(value) {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return "";
    return (n >= 100 ? n.toFixed(0) : n >= 10 ? n.toFixed(1) : n.toFixed(2)) + " tok/s";
  }
  function fmtExactTime(ts) {
    if (!Number.isFinite(Number(ts))) return "";
    try {
      return new Date(Number(ts) * 1000).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
    } catch (e) { return ""; }
  }
  function relativeTime(ts) {
    const seconds = Date.now() / 1000 - Number(ts || 0);
    if (!Number.isFinite(seconds) || ts <= 0) return "";
    if (seconds < 60) return "刚刚";
    if (seconds < 3600) return Math.max(1, Math.floor(seconds / 60)) + " 分钟前";
    if (seconds < 86400) return Math.floor(seconds / 3600) + " 小时前";
    if (seconds < 172800) return "昨天";
    try { return new Date(Number(ts) * 1000).toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" }); }
    catch (e) { return ""; }
  }
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) { /* fall through to the old path */ }
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.left = "-9999px";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      area.remove();
      return ok;
    } catch (e) { return false; }
  }
  function toast(message, kind) {
    const id = "toast-" + (++S.toastSeq);
    const el = document.createElement("div");
    el.className = "toast" + (kind ? " " + kind : "");
    el.id = id;
    el.textContent = message;
    $("toastStack").appendChild(el);
    while ($("toastStack").children.length > 3) $("toastStack").firstElementChild.remove();
    setTimeout(() => { const node = $(id); if (node) node.remove(); }, kind === "error" ? 5200 : 3000);
  }
  async function fetchJSON(url, options) {
    const response = await fetch(url, options || {});
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok || (data && data.ok === false && data.error)) {
      const error = new Error((data && data.error) || ("请求失败 · HTTP " + response.status));
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }
  function postJSON(url, payload) {
    return fetchJSON(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    });
  }
  function localModelLabel(st) {
    const label = String((st && st.custom_label) || "").trim();
    if (label) return label;
    const path = String((st && st.model_path) || "").trim();
    const part = path.split(/[\\/]/).filter(Boolean).pop();
    return part || "本地模型";
  }
  function prettyModel(st) {
    if (st && String(st.model_path || "").trim()) return localModelLabel(st);
    const model = String((st && st.model) || "UD-IQ4_XS");
    const fam = String((st && st.family) || "qwen4-35b-a3b");
    const title = fam.toLowerCase().startsWith("qwen4") ? "Qwen4-35B-A3B" : fam.toUpperCase();
    return title + " · " + model;
  }
  function modelTag(st) {
    if (st && String(st.model_path || "").trim()) return "本地模型";
    const model = String((st && st.model) || "UD-IQ4_XS").replace(/^UD-/, "");
    return "Qwen4 · " + model;
  }
  const DEFAULT_USER_AVATAR = "/assets/avatars/user.png";
  function profileOf() {
    const p = S.state && S.state.profile;
    return p && typeof p === "object" ? p : {};
  }
  function profileName() {
    const name = String(profileOf().name || "").trim();
    return name || "我";
  }
  function profileAvatar() {
    return String(profileOf().avatar || "") || DEFAULT_USER_AVATAR;
  }

  // -------------------------------------------- workspace hierarchy (TLH-style)
  // 总工作区（root_workspace）→ 工作区（workspaces[]）→ 会话（workspace_id）。
  // 会话仍保存在 data/conversations.json；工作区文件夹只负责目录层级。
  function rootWorkspace() {
    return String((S.state && S.state.root_workspace) || "").trim();
  }
  function workspaceList() {
    return Array.isArray(S.state && S.state.workspaces) ? S.state.workspaces : [];
  }
  function activeWorkspace() {
    return workspaceList().find((w) => w.id === S.activeWsId) || null;
  }
  function storeActiveWorkspace(id) {
    S.activeWsId = id || "";
    try {
      if (S.activeWsId) localStorage.setItem(WORKSPACE_KEY, S.activeWsId);
      else localStorage.removeItem(WORKSPACE_KEY);
    } catch (e) { /* ignore */ }
  }
  function syncWorkspaceSelection(data, preferredId) {
    const list = Array.isArray(data && data.workspaces) ? data.workspaces : [];
    let wanted = preferredId || S.activeWsId;
    if (!list.some((w) => w.id === wanted)) {
      try { wanted = localStorage.getItem(WORKSPACE_KEY); } catch (e) { wanted = ""; }
    }
    if (!list.some((w) => w.id === wanted)) wanted = list.length ? list[0].id : "";
    storeActiveWorkspace(wanted);
    return wanted;
  }
  function workspaceConversations() {
    const key = S.activeWsId || "";
    return ((S.state && S.state.conversations) || []).filter((c) => (c.workspace_id || "") === key);
  }

  // -------------------------------------------------------- markdown renderer
  // Everything is escaped first. Only fenced/inline code and KaTeX math are
  // allowed to produce HTML, and link hrefs are limited to http(s)/mailto.
  const CODE_STORE = new Map();
  let CODE_SEQ = 0;

  function highlightCode(raw, lang) {
    const aliases = { py: "python", python3: "python", js: "javascript", jsx: "javascript", node: "javascript",
      ts: "typescript", tsx: "typescript", sh: "bash", shell: "bash", zsh: "bash", ps1: "powershell",
      pwsh: "powershell", yml: "yaml", md: "markdown", html: "plain", htm: "plain", xml: "plain", text: "plain", txt: "plain" };
    const key = aliases[lang.toLowerCase()] || lang.toLowerCase();
    const kw = {
      python: "False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield",
      javascript: "await async break case catch class const continue debugger default delete do else export extends finally for function if import in instanceof let new of return static super switch this throw try typeof var void while with yield",
      typescript: "await async break case catch class const continue debugger default delete do else export extends finally for function if import in instanceof let new of return static super switch this throw try typeof var void while with yield interface type enum implements public private protected readonly declare namespace abstract as",
      json: "true false null",
      bash: "if then else elif fi for while in do done case esac function select until time source export local readonly declare return exit echo cd",
      powershell: "if elseif else foreach for while do switch function param return try catch finally throw class enum using filter begin process end",
      sql: "SELECT FROM WHERE INSERT UPDATE DELETE CREATE TABLE DROP ALTER JOIN LEFT RIGHT INNER OUTER ON GROUP BY ORDER LIMIT HAVING AS AND OR NOT NULL IS LIKE IN EXISTS UNION ALL VALUES SET INTO",
      c: "auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while",
      cpp: "auto break case char const constexpr continue default do double else enum extern float for if inline int long namespace new delete private protected public return short signed sizeof static struct switch template this throw try catch typedef typename union unsigned using virtual void volatile while class public override noexcept",
      java: "abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for goto if implements import instanceof int interface long native new package private protected public return short static strictfp super switch synchronized this throw throws transient try void volatile while var record",
      rust: "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while",
      go: "break default func interface select case defer go map struct chan else goto package switch const fallthrough if range type continue for import return var",
      csharp: "abstract as base bool break byte case catch char checked class const continue decimal default delegate do double else enum event explicit extern false finally fixed float for foreach goto if implicit in int interface internal is lock long namespace new null object operator out override params private protected public readonly ref return sbyte sealed short sizeof stackalloc static string struct switch this throw true try typeof uint ulong unchecked unsafe ushort using virtual void volatile while async await var record",
      ruby: "begin break case class def defined do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield require",
      yaml: "true false null yes no on off",
      css: "",
    };
    const languages = key === "mysql" || key === "postgresql" ? "sql" : key;
    const words = kw[languages];
    if (!words) return esc(raw);
    const STRING = /"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`/;
    const NUMBER = /\b(?:0x[\da-fA-F]+|0b[01]+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b/i;
    const FN = /\b[A-Za-z_$][\w$]*(?=\s*\()/;
    const KW = new RegExp("\\b(?:" + words.trim().split(/\s+/).join("|") + ")\\b");
    let comment = "";
    if (["python", "bash", "powershell", "ruby", "yaml"].includes(languages)) comment = "#[^\\n]*";
    if (["javascript", "typescript", "java", "c", "cpp", "rust", "go", "csharp"].includes(languages)) comment = "\\/\\*[\\s\\S]*?\\*\\/|\\/\\/[^\\n]*";
    if (languages === "sql") comment = "--[^\\n]*";
    if (languages === "css") comment = "\\/\\*[\\s\\S]*?\\*\\/";
    const parts = [];
    const kinds = [];
    if (comment) { parts.push("(" + comment + ")"); kinds.push("comment"); }
    parts.push("(" + STRING.source + ")"); kinds.push("string");
    parts.push("(" + NUMBER.source + ")"); kinds.push("number");
    if (languages !== "json" && languages !== "yaml") { parts.push("(" + KW.source + ")"); kinds.push("keyword"); }
    if (languages !== "json" && languages !== "yaml") { parts.push("(" + FN.source + ")"); kinds.push("function"); }
    let regex;
    try { regex = new RegExp(parts.join("|"), "g"); } catch (e) { return esc(raw); }
    let out = "";
    let last = 0;
    let match;
    while ((match = regex.exec(raw)) !== null) {
      if (match[0] === "") { regex.lastIndex++; continue; }
      out += esc(raw.slice(last, match.index));
      let kind = "";
      for (let i = 0; i < kinds.length; i++) if (match[i + 1] !== undefined) { kind = kinds[i]; break; }
      out += '<span class="tok-' + kind + '">' + esc(match[0]) + "</span>";
      last = regex.lastIndex;
    }
    out += esc(raw.slice(last));
    return out;
  }

  function codeBlock(lang, raw, collector) {
    const safeLang = String(lang || "text").trim().split(/\s+/)[0].slice(0, 24) || "text";
    const id = "code-" + (++CODE_SEQ);
    CODE_STORE.set(id, raw);
    if (collector) collector.push(id);
    return '<div class="code-block"><div class="code-head"><span class="code-lang">' + esc(safeLang) +
      '</span><button class="code-copy" type="button" data-code="' + id + '">复制</button></div><pre><code>' +
      highlightCode(raw, safeLang) + "</code></pre></div>";
  }

  function renderMath(tex, display) {
    try {
      if (window.katex && typeof window.katex.renderToString === "function") {
        return window.katex.renderToString(String(tex), { displayMode: !!display, throwOnError: false, strict: "ignore", trust: false });
      }
    } catch (e) { /* show the source below */ }
    return '<code class="inline-code">' + esc(tex) + "</code>";
  }

  function renderMarkdown(input, codeCollector) {
    const tokens = [];
    const stash = (html) => { tokens.push(html); return "\uE000" + (tokens.length - 1) + "\uE001"; };
    let text = String(input || "").replace(/\r\n?/g, "\n");

    // Fenced code blocks first: math inside code must stay literal.
    text = text.replace(/```([^\n`]*)\n([\s\S]*?)```/g, (m, lang, code) => stash(codeBlock(lang, code.replace(/\n$/, ""), codeCollector)));
    text = text.replace(/~~~([^\n`]*)\n([\s\S]*?)~~~/g, (m, lang, code) => stash(codeBlock(lang, code.replace(/\n$/, ""), codeCollector)));
    // Inline code.
    text = text.replace(/`+([^`\n]+?)`+/g, (m, code) => stash('<code class="inline-code">' + esc(code) + "</code>"));
    // Math delimiters.
    text = text.replace(/\$\$([\s\S]+?)\$\$/g, (m, tex) => stash(renderMath(tex.trim(), true)));
    text = text.replace(/\\\[([\s\S]+?)\\\]/g, (m, tex) => stash(renderMath(tex.trim(), true)));
    text = text.replace(/\\\(([\s\S]+?)\\\)/g, (m, tex) => stash(renderMath(tex.trim(), false)));
    text = text.replace(/(^|[^\w\\])\$(?![\s$])((?:\\.|[^$\n\\])+?)(?<![\s\\])\$(?!\d)/g,
      (m, before, tex) => before + stash(renderMath(tex.trim(), false)));

    const placeholders = /\uE000(\d+)\uE001/g;
    function inline(s) {
      let out = String(s);
      // Inline emphasis. The raw text is already escaped: no raw HTML survives.
      out = out.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
      out = out.replace(/~~([^~\n]+?)~~/g, "<del>$1</del>");
      out = out.replace(/(^|[^\w*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
      out = out.replace(/\[([^\]\n]+?)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\)/g,
        '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
      out = out.replace(/(^|[\s(])(https?:\/\/[^\s<]+[^\s<.,;:!?。)])/g,
        '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
      return out.replace(placeholders, (m, index) => tokens[Number(index)] || "");
    }
    function isSpecial(line) {
      const s = line.trim();
      return !s || /^#{1,6}\s/.test(line) || /^ {0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line) ||
        /^\s*>/.test(line) || /^```/.test(line) || /^~~~/.test(line) || /^\uE000\d+\uE001\s*$/.test(line) ||
        /^(\s*)([-*+]|\d+[.)])\s+/.test(line);
    }
    const lines = text.split("\n");
    const out = [];
    let i = 0;
    let para = [];
    function flushPara() {
      if (para.length) {
        out.push("<p>" + para.map((l) => inline(l.trim())).join("<br>") + "</p>");
        para = [];
      }
    }
    function isTableStart(at) {
      if (at + 1 >= lines.length) return false;
      const cur = lines[at];
      const separator = lines[at + 1];
      if (!cur.includes("|") || !separator.includes("-")) return false;
      const cells = tableCells(separator);
      return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c.trim()));
    }
    function tableCells(line) {
      let s = line.trim();
      if (s.startsWith("|")) s = s.slice(1);
      if (s.endsWith("|")) s = s.slice(0, -1);
      return s.split("|").map((c) => c.trim());
    }
    function parseTable(at) {
      const header = tableCells(lines[at]);
      const aligns = tableCells(lines[at + 1]).map((c) => {
        const l = c.startsWith(":"); const r = c.endsWith(":");
        return l && r ? "center" : r ? "right" : l ? "left" : "";
      });
      let j = at + 2;
      let body = "";
      while (j < lines.length && lines[j].trim() && lines[j].includes("|") && !/^```/.test(lines[j])) {
        const cells = tableCells(lines[j]);
        body += "<tr>" + header.map((_, k) => '<td' + (aligns[k] ? ' style="text-align:' + aligns[k] + '"' : "") + ">" + inline(cells[k] || "") + "</td>").join("") + "</tr>";
        j++;
      }
      let html = '<div class="table-wrap"><table><thead><tr>' +
        header.map((h, k) => "<th" + (aligns[k] ? ' style="text-align:' + aligns[k] + '"' : "") + ">" + inline(h) + "</th>").join("") +
        "</tr></thead><tbody>" + body + "</tbody></table></div>";
      return { html, next: j };
    }
    function parseList(at) {
      let html = "";
      const stack = [];
      let j = at;
      while (j < lines.length) {
        const line = lines[j];
        if (!line.trim()) break;
        const m = line.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
        if (!m) {
          if (/^\s+/.test(line) && stack.length) { html += "<br>" + inline(line.trim()); j++; continue; }
          break;
        }
        const indent = m[1].replace(/\t/g, "    ").length;
        const type = /^[-*+]$/.test(m[2]) ? "ul" : "ol";
        if (!stack.length) {
          stack.push({ type, indent }); html += "<" + type + ">";
        } else {
          const top = stack[stack.length - 1];
          if (indent > top.indent) {
            stack.push({ type, indent }); html += "<" + type + ">";
          } else {
            while (stack.length && indent < stack[stack.length - 1].indent) {
              const done = stack.pop(); html += "</li></" + done.type + ">";
            }
            const now = stack[stack.length - 1];
            if (now && now.type !== type) {
              html += "</li></" + now.type + ">"; stack.pop();
              html += "<" + type + ">"; stack.push({ type, indent });
            } else if (now) {
              html += "</li>";
            } else {
              html += "<" + type + ">"; stack.push({ type, indent });
            }
          }
        }
        html += "<li>" + inline(m[3]);
        j++;
        while (j < lines.length && lines[j].trim() && !/^\s*(?:[-*+]|\d+[.)])\s+/.test(lines[j])) {
          const next = lines[j];
          if (/^\s+/.test(next) || !isSpecial(next)) {
            html += "<br>" + inline(next.trim()); j++;
          } else break;
        }
      }
      while (stack.length) { const done = stack.pop(); html += "</li></" + done.type + ">"; }
      return { html, next: j };
    }

    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { flushPara(); i++; continue; }
      const wholeToken = line.trim().match(/^\uE000(\d+)\uE001$/);
      if (wholeToken) { flushPara(); out.push(tokens[Number(wholeToken[1])] || ""); i++; continue; }
      const heading = line.match(/^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$/);
      if (heading) { flushPara(); const level = heading[1].length; out.push("<h" + level + ">" + inline(heading[2]) + "</h" + level + ">"); i++; continue; }
      if (/^ {0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)) { flushPara(); out.push("<hr>"); i++; continue; }
      if (/^ {0,3}>/.test(line)) {
        flushPara(); const quote = [];
        while (i < lines.length && /^ {0,3}>/.test(lines[i])) { quote.push(lines[i].replace(/^ {0,3}>\s?/, "")); i++; }
        out.push("<blockquote>" + renderMarkdown(quote.join("\n"), codeCollector) + "</blockquote>"); continue;
      }
      if (/^```/.test(line)) {
        flushPara(); let code = []; i++;
        while (i < lines.length && !/^```/.test(lines[i])) { code.push(lines[i]); i++; }
        i++; out.push(codeBlock("", code.join("\n"), codeCollector)); continue;
      }
      if (isTableStart(i)) { flushPara(); const table = parseTable(i); out.push(table.html); i = table.next; continue; }
      if (/^(\s*)([-*+]|\d+[.)])\s+/.test(line)) { flushPara(); const list = parseList(i); out.push(list.html); i = list.next; continue; }
      para.push(line); i++;
    }
    flushPara();
    return out.join("\n");
  }

  // ---------------------------------------------------------- sidebar / state
  function renderSidebar(force) {
    const wsList = workspaceList();
    const root = rootWorkspace();
    const convs = workspaceConversations();
    const sig = JSON.stringify([
      root, S.activeWsId,
      wsList.map((w) => [w.id, w.name, w.folder, !!w.legacy, w.conversation_count]),
      convs.map((c) => [c.id, c.title, c.updated, c.message_count, c.preview, c.workspace_id]),
    ]);
    $("convCount").textContent = String(convs.length);
    $("convEmpty").hidden = convs.length > 0;
    if (!force && sig === S.convSig) return;
    S.convSig = sig;
    const iconFolder = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l1.8 2.2h7.2A1.5 1.5 0 0 1 19 9.7v7.8A1.5 1.5 0 0 1 17.5 19h-13A1.5 1.5 0 0 1 3 17.5z"/></svg>';
    const iconChat = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 15a3 3 0 0 1-3 3H9l-4 3V6a3 3 0 0 1 3-3h9a3 3 0 0 1 3 3Z"/></svg>';
    const iconRename = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m4 20 4.2-1 10.4-10.4a2 2 0 0 0-2.8-2.8L5.4 16.2 4 20Z"/><path d="m13.8 7.8 2.8 2.8"/></svg>';
    const iconDelete = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13M10 11v5m4-5v5"/></svg>';

    $("rootWorkspacePath").textContent = root || "未设置 · 点击选择";
    $("rootWorkspaceBtn").classList.toggle("unset", !root);
    $("rootWorkspaceBtn").title = root ? "总工作区：" + root + " · 点击在设置中更改" : "点击选择总工作区";
    $("wsList").innerHTML = wsList.map((w) =>
      '<div class="ws-item' + (w.id === S.activeWsId ? " active" : "") + '" data-ws-id="' + esc(w.id) + '" role="button" tabindex="0" title="' + esc(w.folder || w.name) + '">' +
        '<span class="ws-glyph">' + iconFolder + "</span>" +
        '<span class="ws-copy"><b>' + esc(w.name || "工作区") + "</b><small>" +
          (w.legacy ? '<span class="ws-legacy">旧路径</span>' : "") + esc(String(w.conversation_count || 0)) + " 个对话</small></span>" +
        '<span class="ws-actions">' +
          '<button class="ws-action" type="button" data-ws-act="rename" data-ws-id="' + esc(w.id) + '" title="重命名工作区" aria-label="重命名工作区">' + iconRename + "</button>" +
          '<button class="ws-action danger" type="button" data-ws-act="delete" data-ws-id="' + esc(w.id) + '" title="删除工作区" aria-label="删除工作区">' + iconDelete + "</button>" +
        "</span></div>"
    ).join("");
    $("wsEmpty").hidden = wsList.length > 0;
    $("convList").innerHTML = convs.map((c) =>
      '<div class="conv-item' + (c.id === S.activeId ? " active" : "") + '" data-id="' + esc(c.id) + '" role="button" tabindex="0" title="' + esc(c.title) + '">' +
        '<span class="conv-glyph">' + iconChat + "</span>" +
        '<span class="conv-copy"><b>' + esc(c.title || "新会话") + "</b><small>" + esc(c.preview || "空会话") + " · " + esc(relativeTime(c.updated)) + "</small></span>" +
        '<span class="conv-actions">' +
          '<button class="conv-action" type="button" data-act="rename" data-id="' + esc(c.id) + '" title="重命名" aria-label="重命名会话">' + iconRename + "</button>" +
          '<button class="conv-action danger" type="button" data-act="delete" data-id="' + esc(c.id) + '" title="删除" aria-label="删除会话">' + iconDelete + "</button>" +
        "</span></div>"
    ).join("");
  }

  function renderHeader() {
    const conv = S.active;
    $("convTitle").textContent = (conv && conv.title) || "新会话";
    const runtime = (S.state && S.state.runtime) || {};
    const st = (S.state && S.state.strata) || {};
    const count = conv && conv.messages ? conv.messages.filter((m) => m.role === "user").length : 0;
    const ws = activeWorkspace();
    $("convSub").textContent = (ws ? ws.name + " · " : "") + (conv ? (count ? count + " 轮对话 · " : "") : "") + prettyModel({ ...st, model: runtime.model, family: runtime.family });
  }

  function showWelcome() {
    S.activeId = null;
    S.active = null;
    try { localStorage.removeItem(ACTIVE_KEY); } catch (e) { /* ignore */ }
    $("welcome").hidden = false;
    $("messages").hidden = true;
    $("messages").innerHTML = "";
    $("convTitle").textContent = "新会话";
    renderHeader();
    renderSidebar(true);
    $("chatView").scrollTop = 0;
    updateScrollButton();
  }

  function renderMessages() {
    if (!S.active) return;
    const conv = S.active;
    const st = (S.state && S.state.strata) || {};
    CODE_STORE.clear();
    const streamingId = S.streaming ? S.streamMsgId : null;
    const parts = [];
    for (const m of conv.messages || []) {
      if (m.role === "user") {
        parts.push('<article class="msg user" data-mid="' + esc(m.id) + '">' +
          '<img class="user-avatar" src="' + esc(profileAvatar()) + '" alt="" title="' + esc(profileName()) + '">' +
          '<div class="user-body"><div class="user-name">' + esc(profileName()) + '</div>' +
          '<div class="user-bubble">' + esc(m.content || "") + "</div>" +
          '<div class="user-meta">' + (m.created ? "<span>" + esc(fmtExactTime(m.created)) + "</span>" : "") +
          '<button class="mini-action" type="button" data-act="copy-msg" data-id="' + esc(m.id) + '">复制</button></div></div></article>');
        continue;
      }
      if (m.role !== "assistant") continue;
      const id = String(m.id || "");
      const isStreaming = S.streaming && id === streamingId;
      const content = String(m.content || "");
      const reasoning = String(m.reasoning || "");
      let body = "";
      if (reasoning) {
        const open = isStreaming && !content ? " open" : "";
        body += '<details class="reasoning' + (isStreaming ? " streaming" : "") + '"' + open + ">" +
          "<summary>思考过程" + (isStreaming && !content ? " · 正在思考" : "") +
          '<span class="reasoning-chevron">›</span></summary><div class="reasoning-body">' + esc(reasoning) + "</div></details>";
      }
      if (content) {
        body += '<div class="assistant-content' + (isStreaming ? " stream-cursor" : "") + '">' + renderMarkdown(content) + "</div>";
      } else if (isStreaming) {
        body += '<div class="thinking-line"><span class="thinking-dots"><i></i><i></i><i></i></span><span>' +
          (reasoning ? "正在组织回答…" : "正在准备回答…") + "</span></div>";
      } else if (m.error) {
        // rendered below
      } else if (!reasoning) {
        body += '<div class="thinking-line"><span>（没有返回内容）</span></div>';
      }
      if (m.error) body += '<div class="message-error">' + esc(m.error) + "</div>";
      let meta = "";
      if (isStreaming) {
        meta = '<span class="meta-live">正在生成</span>';
      } else if (id) {
        const bits = [];
        if (m.created) bits.push(esc(fmtExactTime(m.created)));
        const usage = m.usage && typeof m.usage === "object" ? m.usage : {};
        const completion = Number(usage.completion_tokens || (m.timings && m.timings.predicted_n) || 0);
        if (completion > 0) bits.push(fmtNumber(completion) + " tokens");
        const t = m.timings && typeof m.timings === "object" ? m.timings : {};
        let speed = Number(t.predicted_per_second || 0);
        if (!(speed > 0) && t.predicted_ms && completion) speed = completion / (Number(t.predicted_ms) / 1000);
        const speedText = fmtSpeed(speed);
        if (speedText && !m.error) bits.push(speedText);
        if (m.interrupted || m.finish_reason === "aborted") bits.push('<span class="meta-aborted">已停止</span>');
        if (m.error || m.finish_reason === "error") bits.push('<span class="meta-error">生成失败</span>');
        let metaText = bits.map((b, i) => (i ? '<span class="meta-dot"></span>' : "") + "<span>" + b + "</span>").join("");
        meta = metaText + '<span class="assistant-actions">' +
          (content ? '<button class="mini-action" type="button" data-act="copy-msg" data-id="' + esc(id) + '">' +
            '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="11" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h2"/></svg>复制</button>' : "") +
          "</span>";
      }
      parts.push('<article class="msg assistant" data-mid="' + esc(id) + '"><img class="bot-avatar" src="/assets/logo.svg" alt="">' +
        '<div class="bot-body"><div class="bot-name-line"><span class="bot-name">TLH-strata</span><span class="bot-model-tag">' + esc(modelTag(st)) + "</span></div>" +
        body + (meta ? '<div class="assistant-meta">' + meta + "</div>" : "") + "</div></article>");
    }
    $("messages").innerHTML = parts.join("");
    if (S.autoScroll) scrollToBottom(false);
    updateScrollButton();
  }

  // Streaming patches ONLY the live assistant bubble.  Replacing the whole
  // message list for every delta recreated the DOM (and its CSS entrance
  // animation) many times a second, which showed up as flicker and scroll jank.
  function updateStreamingMessage() {
    if (!S.active || !S.streaming || !S.streamMsgId) return;
    const msg = (S.active.messages || []).find((m) => m.id === S.streamMsgId);
    if (!msg) return;
    let el = null;
    for (const node of $("messages").querySelectorAll(".msg.assistant")) {
      if (node.dataset.mid === S.streamMsgId) { el = node; break; }
    }
    if (!el) return;
    const body = el.querySelector(".bot-body");
    if (!body) return;
    const meta = body.querySelector(".assistant-meta");
    const content = String(msg.content || "");
    const reasoning = String(msg.reasoning || "");

    // Reasoning is plain pre-wrap text, so append by textContent only.
    let details = body.querySelector("details.reasoning");
    if (reasoning) {
      if (!details) {
        details = document.createElement("details");
        details.className = "reasoning streaming";
        const summary = document.createElement("summary");
        summary.textContent = "思考过程";
        const chevron = document.createElement("span");
        chevron.className = "reasoning-chevron";
        chevron.textContent = "›";
        summary.appendChild(chevron);
        const inner = document.createElement("div");
        inner.className = "reasoning-body";
        details.appendChild(summary);
        details.appendChild(inner);
        // Keep the order name → reasoning → answer → meta, even if a chunk
        // happens to arrive in a different order.
        body.insertBefore(details, body.querySelector(".thinking-line, .assistant-content, .message-error, .assistant-meta"));
        details.dataset.autoOpen = content ? "0" : "1";
        details.open = !content;
      }
      details.classList.add("streaming");
      const reasoningBody = details.querySelector(".reasoning-body");
      if (reasoningBody && reasoningBody.textContent !== reasoning) reasoningBody.textContent = reasoning;
      const summary = details.querySelector("summary");
      if (summary && summary.firstChild && summary.firstChild.nodeType === 3) {
        summary.firstChild.nodeValue = "思考过程" + (!content ? " · 正在思考" : "");
      }
      // Collapse automatically once the answer starts, but never fight a
      // reader who opens it again while generation continues.
      if (content && details.dataset.autoOpen === "1") {
        details.open = false;
        details.dataset.autoOpen = "0";
      }
    }

    const thinking = body.querySelector(".thinking-line");
    if (content) {
      if (thinking) thinking.remove();
      let contentEl = body.querySelector(".assistant-content");
      if (!contentEl) {
        contentEl = document.createElement("div");
        contentEl.className = "assistant-content";
        body.insertBefore(contentEl, meta || null);
      }
      contentEl.classList.add("stream-cursor");
      // Only this bubble's Markdown is rebuilt.  Its code-copy ids are
      // released first so a streamed code block cannot leak map entries.
      if (Array.isArray(contentEl._codeIds)) {
        for (const oldId of contentEl._codeIds) CODE_STORE.delete(oldId);
      }
      const ids = [];
      const html = renderMarkdown(content, ids);
      if (contentEl._tlHtml !== html) {
        contentEl.innerHTML = html;
        contentEl._tlHtml = html;
      }
      contentEl._codeIds = ids;
    } else if (thinking) {
      const label = thinking.lastElementChild;
      if (label) label.textContent = reasoning ? "正在组织回答…" : "正在准备回答…";
    }
    if (S.autoScroll) scrollToBottom(false);
    updateScrollButton();
  }

  function scheduleRender() {
    if (S.renderTimer) return;
    S.renderTimer = setTimeout(() => {
      S.renderTimer = null;
      updateStreamingMessage();
    }, 55);
  }
  function scrollToBottom(smooth) {
    const view = $("chatView");
    try { view.scrollTo({ top: view.scrollHeight, behavior: smooth ? "smooth" : "auto" }); }
    catch (e) { view.scrollTop = view.scrollHeight; }
  }
  function distanceFromBottom() {
    const view = $("chatView");
    return view.scrollHeight - view.scrollTop - view.clientHeight;
  }
  function updateScrollButton() {
    $("scrollBottom").classList.toggle("show", !$("messages").hidden && distanceFromBottom() > 260);
  }

  // ------------------------------------------------------ thinking effort menu
  function effortValue() {
    const chat = (S.state && S.state.chat) || {};
    return chat.reasoning_effort || "";
  }
  function updateEffortUI() {
    const value = effortValue();
    $("effortHint").textContent = "思考强度：" + (EFFORT_LABELS[value] || "默认");
    const trigger = $("effortTrigger");
    trigger.classList.toggle("active", !!value);
    for (const option of $("effortMenu").querySelectorAll(".effort-option")) {
      const selected = (option.dataset.effort || "") === value;
      option.classList.toggle("selected", selected);
      option.setAttribute("aria-selected", selected ? "true" : "false");
    }
  }
  function openEffortMenu() {
    $("effortMenu").hidden = false;
    $("effortTrigger").setAttribute("aria-expanded", "true");
  }
  function closeEffortMenu() {
    $("effortMenu").hidden = true;
    $("effortTrigger").setAttribute("aria-expanded", "false");
  }
  async function selectEffort(value) {
    const next = value || null;
    closeEffortMenu();
    if ((effortValue() || null) === next || S.effortSaving) return;
    S.effortSaving = true;
    try {
      const data = await postJSON("/api/settings/chat", { reasoning_effort: next });
      if (S.state) S.state.chat = data.chat;
      updateEffortUI();
      toast("思考强度已设为：" + (EFFORT_LABELS[next || ""] || "默认"), "ok");
    } catch (e) {
      toast(e.message || "无法修改思考强度", "error");
    } finally {
      S.effortSaving = false;
    }
  }

  // ---------------------------------------------------------------- status UI
  function updateStatusUI() {
    const st = (S.state && S.state.strata) || {};
    const connected = !!st.connected && !st.busy;
    const busy = !!st.busy;
    const offline = !connected && !busy;
    const label = connected ? "已连接" : busy ? (st.action || "启动中") + "…" : "未连接";
    $("engineDot").className = "status-dot " + (connected ? "online" : busy ? "busy" : "offline");
    $("engineMiniText").textContent = connected ? (st.service === "strata" ? "Strata 引擎已就绪" : "OpenAI 服务已连接") : busy ? "正在准备或重启引擎" : "未连接到本地引擎";
    $("engineStateText").textContent = label;
    $("engineCard").className = "engine-mini" + (connected ? " online" : busy ? " busy" : "");
    $("modelPill").classList.toggle("disconnected", !connected);
    $("modelPillText").textContent = connected ? prettyModel(st) : (busy ? "Strata 正在启动…" : "Strata 未连接");
    $("ctxHint").textContent = fmtContext(connected ? st.context : (S.state && S.state.runtime && S.state.runtime.context)) + " 上下文";
    updateEffortUI();
    renderHeader();

    $("panelDot").className = "status-dot " + (connected ? "online" : busy ? "busy" : "offline");
    $("panelStatusTitle").textContent = connected ? "Strata 已连接" : busy ? "Strata 正在启动" : "Strata 未连接";
    $("panelStatusSub").textContent = (st.base_url || "http://127.0.0.1:8080") + (st.data_dir ? "  ·  " + st.data_dir : "");
    $("stModel").textContent = prettyModel({ ...st, model: st.model || (S.state && S.state.runtime && S.state.runtime.model), family: st.family });
    $("stContext").textContent = fmtContext(connected ? st.context : (S.state && S.state.runtime && S.state.runtime.context));
    $("stBuild").textContent = st.build_info || "—";
    $("stState").textContent = connected ? (st.loaded === false ? "待加载" : "运行中") : busy ? (st.action || "启动中") : "已停止";
    $("aboutVersion").textContent = (st.build_info || "Strata").replace(/^Strata\s*/i, "");
    $("btnStartStrata").disabled = busy;
    $("statusActions").hidden = connected || busy;
    $("statusBusy").hidden = !busy;
    $("statusBusyText").textContent = busy ? ((st.action || "启动中") + " Strata… 首次运行需要下载或准备模型，可能更久") : "";
    const err = offline ? String(st.last_error || "") : "";
    $("statusError").hidden = !err;
    $("statusError").textContent = err;
    $("btnStopStrata").hidden = !connected && !busy;
    $("applyRuntime").disabled = busy;
    $("btnSaveChatSettings").disabled = false;
    updateModelSourceUI();
    updateComposerUI();
  }

  function updateComposerUI() {
    const input = $("input");
    const st = (S.state && S.state.strata) || {};
    const online = !!st.connected && !st.busy;
    const hasText = input.value.trim().length > 0;
    $("sendBtn").hidden = S.streaming;
    $("stopBtn").hidden = !S.streaming;
    $("sendBtn").disabled = S.streaming || !hasText || !online;
    input.disabled = S.streaming;
    $("input").placeholder = online ? "给 TLH-strata 发消息…" : (st.busy ? "Strata 正在启动，请稍候…" : "Strata 未连接，打开控制台启动引擎…");
  }

  function populateConsole(force) {
    if (!S.state) return;
    const chat = S.state.chat || {};
    $("tempInput").value = chat.temperature == null ? "" : String(chat.temperature);
    const maxTokens = String(chat.max_tokens || 2048);
    if (![...$("maxTokensInput").options].some((o) => o.value === maxTokens)) {
      const opt = document.createElement("option"); opt.value = maxTokens; opt.textContent = fmtNumber(maxTokens) + " tokens"; $("maxTokensInput").appendChild(opt);
    }
    $("maxTokensInput").value = maxTokens;
    $("systemPromptInput").value = chat.system_prompt || "";
    const context = String((S.state.runtime && S.state.runtime.context) || 32768);
    if (![...$("contextInput").options].some((o) => o.value === context)) {
      const opt = document.createElement("option"); opt.value = context; opt.textContent = fmtContext(context); $("contextInput").appendChild(opt);
    }
    if (force || document.activeElement !== $("contextInput")) $("contextInput").value = context;
    populateModelSettings(force);
  }

  // ---------------------------------------------------------- local model file
  function updateModelSourceUI() {
    if (!S.state) return;
    const rt = S.state.runtime || {};
    const custom = String(rt.model_path || "").trim();
    const busy = !!(S.state.strata && S.state.strata.busy);
    const card = $("modelCurrent");
    card.classList.toggle("is-custom", !!custom);
    if (custom) {
      $("modelCurrentName").textContent = String(rt.custom_label || "").trim() || localModelLabel(rt);
      const base = [rt.custom_family, rt.custom_model].filter(Boolean).join(" / ");
      $("modelCurrentDetail").textContent = custom + (base ? "\n识别为基础：" + base : "");
      $("aboutModelSource").textContent = "本地模型文件（原地使用）";
    } else {
      $("modelCurrentName").textContent = prettyModel({ family: rt.family, model: rt.model });
      $("modelCurrentDetail").textContent = "Strata 官方模型 · " + String(rt.family || "") + " / " + String(rt.model || "");
      $("aboutModelSource").textContent = "由 Strata 官方包管理";
    }
    $("modelResetRow").hidden = !custom;
    $("btnResetModel").disabled = busy || S.modelApplying;
    $("btnApplyModel").disabled = busy || S.modelApplying || !S.modelProbe || !S.modelProbe.accepted || S.modelProbePath !== $("modelPathInput").value.trim();
  }
  function setModelInspectNote(message, kind) {
    const note = $("modelInspectNote");
    note.className = "model-inspect" + (kind ? " " + kind : "");
    note.textContent = message || "";
    note.hidden = !message;
  }
  function populateModelSettings(force) {
    if (!S.state) return;
    const rt = S.state.runtime || {};
    if (force) {
      $("modelPathInput").value = String(rt.model_path || "");
      $("modelLabelInput").value = String(rt.custom_label || "");
      S.modelProbe = null;
      S.modelProbePath = "";
      setModelInspectNote("", "");
    }
    if (force && document.activeElement !== $("modelPathInput")) {
      $("modelPathInput").value = String(rt.model_path || "");
    }
    if (force && document.activeElement !== $("modelLabelInput")) {
      $("modelLabelInput").value = String(rt.custom_label || "");
    }
    updateModelSourceUI();
  }
  function invalidateModelProbe(message) {
    S.modelProbe = null;
    S.modelProbePath = "";
    setModelInspectNote(message || "", message ? "" : "");
    updateModelSourceUI();
  }
  function formatModelBytes(value) {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return "";
    if (n >= 1024 ** 3) return (n / 1024 ** 3).toFixed(2) + " GB";
    if (n >= 1024 ** 2) return (n / 1024 ** 2).toFixed(1) + " MB";
    if (n >= 1024) return Math.round(n / 1024) + " KB";
    return Math.round(n) + " B";
  }
  function modelPathDirname(value) {
    const s = String(value || "").trim().replace(/^["']|["']$/g, "");
    const cut = Math.max(s.lastIndexOf("\\"), s.lastIndexOf("/"));
    if (cut < 0) return "";
    let dir = s.slice(0, cut);
    if (/^[a-zA-Z]:$/.test(dir)) dir += "\\";
    if (/^[a-zA-Z]:\\$/.test(dir)) return dir;
    return dir.length > 1 ? dir.replace(/[\\/]+$/, "") : dir;
  }
  async function inspectModelFile() {
    if (S.modelInspecting || S.modelApplying) return false;
    const raw = $("modelPathInput").value.trim();
    if (!raw) { setModelInspectNote("请先选择模型文件，或填写 .gguf / .strata 文件 / 分片文件夹的绝对路径。", "bad"); $("modelPathInput").focus(); return false; }
    S.modelInspecting = true;
    S.modelProbe = null;
    S.modelProbePath = "";
    $("btnInspectModel").disabled = true;
    $("btnInspectModel").textContent = "正在检测…";
    updateModelSourceUI();
    setModelInspectNote("正在请 Strata 识别模型文件并做只读预检，较大的文件可能需要十几秒…", "working");
    try {
      const data = await postJSON("/api/models/inspect", { path: raw });
      if ($("modelPathInput").value.trim() !== raw) return false;
      if (!data.accepted) {
        const lines = [];
        const messages = (data.messages || []).concat(data.plain_issues || [], data.issues || []);
        [...new Set(messages.filter(Boolean))].slice(0, 4).forEach((m) => lines.push("• " + m));
        setModelInspectNote("Strata 不能直接使用这个模型文件或文件夹。" + (lines.length ? "\n" + lines.join("\n") : ""), "bad");
        return false;
      }
      S.modelProbe = data;
      S.modelProbePath = raw;
      const cand = data.candidate || {};
      const title = data.launch_plan && data.launch_plan.title ? data.launch_plan.title : ((cand.family_title || cand.family || "") + " " + (cand.model || ""));
      const lines = ["Strata 已识别：" + String(title).trim()];
      lines.push("基础规格：" + String(cand.family || "") + " / " + String(cand.model || "") + "；你选择的文件会原地使用。");
      if (data.launch_plan && data.launch_plan.engine_missing) lines.push("提示：切换时 Strata 可能需要先为这个模型系列准备或下载匹配的引擎，首次启动会更久。");
      const seen = new Set();
      for (const m of (data.messages || [])) { if (m && !seen.has(m)) { seen.add(m); lines.push("• " + m); } }
      setModelInspectNote(lines.join("\n"), "ok");
      const labelInput = $("modelLabelInput");
      if (!labelInput.value.trim() && cand.suggested_label) labelInput.value = cand.suggested_label;
      return true;
    } catch (e) {
      if ($("modelPathInput").value.trim() === raw) setModelInspectNote(e.message || "检测模型文件失败", "bad");
      return false;
    } finally {
      S.modelInspecting = false;
      $("btnInspectModel").disabled = false;
      $("btnInspectModel").textContent = "检测文件";
      updateModelSourceUI();
    }
  }
  function watchStrataRestart(button, oldText, onSettled) {
    button.textContent = "正在重启 Strata…";
    let attempts = 0;
    const wait = setInterval(async () => {
      attempts++;
      await refreshState();
      const st = (S.state && S.state.strata) || {};
      if (button.isConnected) {
        if (st.busy) { button.textContent = "正在重启 Strata…"; return; }
        clearInterval(wait);
        button.textContent = oldText;
        button.disabled = false;
        S.modelApplying = false;
        populateConsole(true);
        if (onSettled) onSettled(st);
      } else { clearInterval(wait); S.modelApplying = false; }
      if (attempts > 600) { clearInterval(wait); S.modelApplying = false; }
    }, 1200);
  }
  async function applyModelSettings() {
    if (S.modelApplying || S.modelInspecting) return;
    if (S.streaming) { toast("正在生成回答，请先停止再切换模型", "error"); return; }
    const st = (S.state && S.state.strata) || {};
    if (st.busy) { toast("Strata 正在启动或重启，请稍后再试", "error"); return; }
    const path = $("modelPathInput").value.trim();
    if (!path) { toast("请先选择模型文件或分片文件夹", "error"); $("btnBrowseModel").focus(); return; }
    if (!S.modelProbe || S.modelProbePath !== path || !S.modelProbe.accepted) {
      const ok = await inspectModelFile();
      if (!ok) return;
    }
    const probe = S.modelProbe;
    const label = $("modelLabelInput").value.trim() || (probe.candidate && probe.candidate.suggested_label) || "";
    const shownTitle = probe.launch_plan && probe.launch_plan.title ? probe.launch_plan.title : path;
    const okay = window.confirm("将把 Strata 切换为本地模型文件：\n\n" + shownTitle + "\n" + path + (label ? "\n显示名称：" + label : "") + "\n\n需要重启引擎，正在进行的生成会被阻止。Strata 会按这个基础系列选择引擎；首次切换可能需要下载引擎或准备文件。\n\n继续切换并重启？");
    if (!okay) return;
    const button = $("btnApplyModel");
    S.modelApplying = true;
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在预检并切换模型…";
    try {
      const data = await postJSON("/api/settings/model", { model_path: path, custom_label: label });
      if (S.state && data.changed) {
        S.state.runtime.model_path = data.model_path;
        S.state.runtime.custom_label = data.custom_label;
        S.state.runtime.custom_family = data.custom_family;
        S.state.runtime.custom_model = data.custom_model;
      }
      S.modelProbe = null;
      S.modelProbePath = "";
      toast(data.restart_started ? "已开始用本地模型重启 Strata…" : "模型设置没有变化", "ok");
      await refreshState();
      if (!data.restart_started) {
        S.modelApplying = false; button.disabled = false; button.textContent = oldText;
        populateConsole(true);
        return;
      }
      watchStrataRestart(button, oldText, (after) => {
        if (after.connected) toast("Strata 已用本地模型启动：" + localModelLabel(S.state.runtime), "ok");
      });
    } catch (e) {
      S.modelApplying = false;
      button.disabled = false;
      button.textContent = oldText;
      toast(e.message || "切换模型失败", "error");
      updateModelSourceUI();
    }
  }
  async function resetOfficialModel() {
    if (S.modelApplying || S.modelInspecting) return;
    if (S.streaming) { toast("正在生成回答，请先停止再切换模型", "error"); return; }
    const st = (S.state && S.state.strata) || {};
    if (st.busy) { toast("Strata 正在启动或重启，请稍后再试", "error"); return; }
    if (!window.confirm("恢复官方默认模型并重启 Strata？\n\n当前本地模型配置会被清空，官方模型文件不受影响；本地文件也不会被删除。")) return;
    const button = $("btnResetModel");
    S.modelApplying = true;
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在恢复…";
    try {
      const data = await postJSON("/api/settings/model", { model_path: "", custom_label: "" });
      if (S.state && data.changed) {
        S.state.runtime.model_path = "";
        S.state.runtime.custom_label = "";
        S.state.runtime.custom_family = "";
        S.state.runtime.custom_model = "";
      }
      toast(data.restart_started ? "已开始用官方默认模型重启 Strata…" : "当前已经是官方默认模型", "ok");
      await refreshState();
      if (!data.restart_started) {
        S.modelApplying = false; button.disabled = false; button.textContent = oldText;
        populateConsole(true);
        return;
      }
      watchStrataRestart(button, oldText, (after) => {
        if (after.connected) toast("Strata 已恢复官方默认模型", "ok");
      });
    } catch (e) {
      S.modelApplying = false;
      button.disabled = false;
      button.textContent = oldText;
      toast(e.message || "恢复官方模型失败", "error");
    }
  }

  // ------------------------------------------------------------- state / load
  async function refreshState(options) {
    const opts = options || {};
    if (S.polling) return;
    S.polling = true;
    try {
      const data = await fetchJSON("/api/state");
      const prev = S.state && S.state.strata ? S.state.strata : {};
      const wasBusy = !!prev.busy;
      S.state = data;
      syncWorkspaceSelection(data, S.activeWsId);
      S.wasConnected = !!prev.connected;
      renderSidebar(false);
      updateStatusUI();
      const activeSummary = (data.conversations || []).find((c) => c.id === S.activeId);
      const activeStillVisible = activeSummary && (activeSummary.workspace_id || "") === (S.activeWsId || "");
      if (S.activeId && !activeStillVisible && !S.streaming) showWelcome();
      if (opts.populate) populateConsole(false);
      if (wasBusy && !data.strata.busy) {
        if (data.strata.connected) toast("Strata 已就绪", "ok");
        else if (data.strata.last_error) toast("Strata 启动失败，详情见控制台", "error");
      }
    } catch (e) {
      // The web client itself is down; leave the last state visible.
      if (!S.state) toast("无法连接 TLH-strata 后端", "error");
    } finally {
      S.polling = false;
    }
  }

  async function loadConversation(id, options) {
    const opts = options || {};
    if (!id) { showWelcome(); return false; }
    if (S.streaming && !opts.force) { toast("正在生成回答，请先停止再切换会话"); return false; }
    try {
      const data = await fetchJSON("/api/conversations/" + encodeURIComponent(id));
      const convWs = data.conversation.workspace_id || "";
      if (workspaceList().some((w) => w.id === convWs)) storeActiveWorkspace(convWs);
      S.activeId = data.conversation.id;
      S.active = data.conversation;
      try { localStorage.setItem(ACTIVE_KEY, S.activeId); } catch (e) { /* ignore */ }
      $("welcome").hidden = true;
      $("messages").hidden = false;
      S.autoScroll = true;
      renderHeader();
      renderMessages();
      renderSidebar(true);
      closeMobileSidebar();
      return true;
    } catch (e) {
      if (opts.initial) showWelcome(); else { toast(e.message || "无法读取会话", "error"); showWelcome(); }
      return false;
    }
  }

  async function initialLoad() {
    try {
      const data = await fetchJSON("/api/state");
      S.state = data;
      syncWorkspaceSelection(data);
      renderSidebar(true);
      populateConsole(true);
      updateStatusUI();
      if (data.onboarding_required) openOnboarding();
      let wanted = null;
      try { wanted = localStorage.getItem(ACTIVE_KEY); } catch (e) { wanted = null; }
      const visible = workspaceConversations();
      if (wanted && visible.some((c) => c.id === wanted)) await loadConversation(wanted, { initial: true });
      else if (visible.length) await loadConversation(visible[0].id, { initial: true });
      else showWelcome();
    } catch (e) {
      toast("无法连接本地后端：" + e.message, "error");
      showWelcome();
    }
  }

  // ------------------------------------------------------------------- chat
  function handleEvent(ev) {
    if (!ev || !ev.type) return;
    if (ev.type === "start") {
      S.gotStart = true;
      if (ev.conversation_id) {
        S.activeId = ev.conversation_id;
        try { localStorage.setItem(ACTIVE_KEY, ev.conversation_id); } catch (e) { /* ignore */ }
      }
      if (ev.assistant_id) S.streamMsgId = ev.assistant_id;
      if (ev.conversation) {
        S.active = ev.conversation;
        const convWs = ev.conversation.workspace_id || "";
        if (workspaceList().some((w) => w.id === convWs)) storeActiveWorkspace(convWs);
      }
      $("welcome").hidden = true;
      $("messages").hidden = false;
      renderHeader();
      renderMessages();
      return;
    }
    if (!S.active) return;
    if (ev.type === "content" || ev.type === "reasoning") {
      if (ev.assistant_id && S.streamMsgId !== ev.assistant_id) S.streamMsgId = ev.assistant_id;
      const msg = (S.active.messages || []).find((m) => m.id === S.streamMsgId);
      if (msg) {
        msg[ev.type] = String(msg[ev.type] || "") + String(ev.delta || "");
        scheduleRender();
      }
      return;
    }
    if (ev.type === "done" || ev.type === "error") {
      if (ev.message && ev.message.id) {
        const list = S.active.messages || [];
        const index = list.findIndex((m) => m.id === ev.message.id);
        if (index >= 0) list[index] = ev.message; else list.push(ev.message);
      } else if (ev.type === "error" && S.streamMsgId) {
        const msg = (S.active.messages || []).find((m) => m.id === S.streamMsgId);
        if (msg) msg.error = ev.error || "生成失败";
      }
      if (ev.type === "error") {
        toast(ev.error || "生成失败", "error");
        renderMessages();
      }
      // A normal "done" is finalized once in sendMessage's finally block,
      // after S.streaming is false; no intermediate full re-render is needed.
    }
  }

  function parseSseBlock(block) {
    const dataLines = block.split(/\r?\n/).filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trimStart());
    if (!dataLines.length) return null;
    try { return JSON.parse(dataLines.join("\n")); } catch (e) { return null; }
  }

  async function sendMessage(override) {
    if (S.streaming) return;
    const input = $("input");
    const text = String(override != null ? override : input.value).trim();
    if (!text) { input.focus(); return; }
    const st = (S.state && S.state.strata) || {};
    if (!st.connected || st.busy) {
      toast(st.busy ? "Strata 正在启动，请稍等片刻" : "Strata 未连接，请先在控制台启动引擎", "error");
      return;
    }
    if (override == null) { input.value = ""; resizeInput(); }
    const previousActive = S.active;
    const previousId = S.activeId;
    if (!S.active) S.active = { id: "", title: "新会话", created: Date.now() / 1000, updated: Date.now() / 1000, messages: [], workspace_id: S.activeWsId || "" };
    const now = Date.now() / 1000;
    const tempUserId = "local-user-" + now;
    const tempAssistantId = "local-assistant-" + now;
    S.active.messages.push({ id: tempUserId, role: "user", content: text, created: now });
    S.active.messages.push({ id: tempAssistantId, role: "assistant", content: "", reasoning: "", created: now });
    S.streaming = true;
    S.gotStart = false;
    S.streamMsgId = tempAssistantId;
    S.autoScroll = true;
    const abort = new AbortController();
    S.abort = abort;
    $("welcome").hidden = true;
    $("messages").hidden = false;
    renderMessages();
    updateComposerUI();
    scrollToBottom(false);
    let finishedNormally = false;
    let aborted = false;
    try {
      const response = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: previousId || null, workspace_id: S.activeWsId || "", message: text }),
        signal: abort.signal,
      });
      if (!response.ok) {
        let error = "发送失败 · HTTP " + response.status;
        try { const body = await response.json(); if (body && body.error) error = body.error; } catch (e) { /* ignore */ }
        throw new Error(error);
      }
      if (!response.body || !response.body.getReader) throw new Error("当前浏览器不支持流式读取");
      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true }).replace(/\r\n/g, "\n");
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) >= 0) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const ev = parseSseBlock(block);
          if (ev) {
            if (ev.type === "done") finishedNormally = true;
            handleEvent(ev);
          }
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) { const ev = parseSseBlock(buffer); if (ev) { if (ev.type === "done") finishedNormally = true; handleEvent(ev); } }
      if (!finishedNormally && S.gotStart) {
        // The relay closed without a done event (for example the tab slept).
        // Re-read the stored turn after a very short grace period.
        setTimeout(() => { if (!S.streaming && S.activeId) loadConversation(S.activeId, { force: true }); }, 250);
      }
    } catch (e) {
      if (e && e.name === "AbortError") {
        aborted = true;
      } else {
        if (!S.gotStart) {
          // The request was rejected before the backend created anything.
          S.streaming = false;
          if (previousId) await loadConversation(previousId, { force: true }); else showWelcome();
          toast(e.message || "发送失败", "error");
        } else {
          toast(e.message || "连接中断", "error");
        }
      }
    } finally {
      S.streaming = false;
      S.abort = null;
      S.streamMsgId = null;
      // Let the server finish persisting the final (or aborted) assistant message.
      setTimeout(async () => {
        if (!S.streaming) {
          await refreshState({ preserveActive: true });
          if (S.activeId && (aborted || !finishedNormally)) await loadConversation(S.activeId, { force: true });
        }
      }, aborted ? 500 : 120);
      if (aborted) {
        const last = S.active && S.active.messages ? S.active.messages[S.active.messages.length - 1] : null;
        if (last && last.role === "assistant" && !last.error && !last.content && !last.reasoning) {
          // Nothing arrived yet; keep the bubble quiet until the poll reload.
        } else renderMessages();
        toast("已停止生成");
      } else if (finishedNormally) {
        renderMessages();
      }
      updateComposerUI();
      setTimeout(() => { if (!S.streaming) input.focus(); }, 30);
    }
  }

  async function stopGeneration() {
    if (!S.streaming || !S.abort) return;
    try { S.abort.abort(); } catch (e) { /* ignore */ }
  }

  // ------------------------------------------------------------- conv actions
  async function newChat() {
    if (S.streaming) { toast("正在生成回答，请先停止"); return; }
    showWelcome();
    closeMobileSidebar();
    await refreshState();
    $("input").focus();
  }
  async function renameConversation(id) {
    const item = ((S.state && S.state.conversations) || []).find((c) => c.id === id);
    if (!item) return;
    const next = window.prompt("重命名会话", item.title || "新会话");
    if (next == null) return;
    const title = next.trim();
    if (!title) { toast("标题不能为空"); return; }
    try {
      const data = await postJSON("/api/conversations/rename", { id, title });
      if (S.active && S.active.id === id) { S.active.title = data.conversation.title; renderHeader(); }
      await refreshState();
    } catch (e) { toast(e.message || "重命名失败", "error"); }
  }
  async function deleteConversation(id) {
    const item = ((S.state && S.state.conversations) || []).find((c) => c.id === id);
    if (!item) return;
    if (!window.confirm("删除会话「" + item.title + "」？此操作不可撤销。")) return;
    try {
      await postJSON("/api/conversations/delete", { id });
      if (S.activeId === id) showWelcome();
      await refreshState();
      toast("会话已删除");
    } catch (e) { toast(e.message || "删除失败", "error"); }
  }

  // --------------------------------------------------------- workspace actions
  async function switchWorkspace(id) {
    if (!workspaceList().some((w) => w.id === id)) return;
    if (S.streaming) { toast("正在生成回答，请先停止再切换工作区"); return; }
    if (id === S.activeWsId) { closeMobileSidebar(); return; }
    storeActiveWorkspace(id);
    S.convSig = "";
    renderSidebar(true);
    closeMobileSidebar();
    const convs = workspaceConversations();
    if (convs.length) await loadConversation(convs[0].id);
    else showWelcome();
    $("input").focus();
  }

  async function createWorkspaceFlow() {
    if (S.streaming) { toast("正在生成回答，请先停止再新建工作区"); return; }
    if (!rootWorkspace()) { openOnboarding(); return; }
    const suggestion = "工作区 " + (workspaceList().length + 1);
    const raw = window.prompt("新建工作区\n\n会在总工作区下创建同名子文件夹。", suggestion);
    if (raw == null) return;
    const name = raw.trim();
    if (!name) { toast("工作区名称不能为空", "error"); return; }
    try {
      const data = await postJSON("/api/workspaces/new", { name });
      S.state = data.state;
      storeActiveWorkspace(data.workspace.id);
      S.activeId = null;
      S.active = null;
      try { localStorage.removeItem(ACTIVE_KEY); } catch (e) { /* ignore */ }
      renderSidebar(true);
      updateStatusUI();
      showWelcome();
      toast("已创建工作区「" + data.workspace.name + "」", "ok");
    } catch (e) { toast(e.message || "创建工作区失败", "error"); }
  }

  async function renameWorkspace(id) {
    const w = workspaceList().find((x) => x.id === id);
    if (!w) return;
    const raw = window.prompt("重命名工作区\n\n只改显示名，不改变文件夹路径。", w.name || "");
    if (raw == null) return;
    const name = raw.trim();
    if (!name) { toast("工作区名称不能为空", "error"); return; }
    if (name === w.name) return;
    try {
      const data = await postJSON("/api/workspaces/rename", { id, name });
      S.state = data.state;
      S.convSig = "";
      renderSidebar(true);
      renderHeader();
      toast("工作区已重命名", "ok");
    } catch (e) { toast(e.message || "重命名工作区失败", "error"); }
  }

  async function deleteWorkspace(id) {
    const w = workspaceList().find((x) => x.id === id);
    if (!w) return;
    if (S.streaming) { toast("正在生成回答，请先停止再删除工作区"); return; }
    if (workspaceList().length <= 1) { toast("至少保留一个工作区", "error"); return; }
    const n = Number(w.conversation_count || 0);
    if (!window.confirm("删除工作区「" + w.name + "」及其 " + n + " 个对话？\n\n磁盘上的文件夹会保留，只删除 TLH-strata 里的工作区记录和对话，此操作不可撤销。")) return;
    try {
      const wasActive = w.id === S.activeWsId;
      const data = await postJSON("/api/workspaces/delete", { id });
      S.state = data.state;
      if (wasActive) {
        S.activeId = null;
        S.active = null;
        try { localStorage.removeItem(ACTIVE_KEY); } catch (e) { /* ignore */ }
      }
      syncWorkspaceSelection(data.state, wasActive ? "" : S.activeWsId);
      S.convSig = "";
      renderSidebar(true);
      updateStatusUI();
      if (wasActive) {
        const convs = workspaceConversations();
        if (convs.length) await loadConversation(convs[0].id);
        else showWelcome();
      }
      toast("工作区已删除；磁盘文件夹保留");
    } catch (e) { toast(e.message || "删除工作区失败", "error"); }
  }

  // ------------------------------------------- first-use total workspace setup
  function setOnboardingError(message) {
    const box = $("onboardingError");
    box.textContent = message || "";
    box.hidden = !message;
  }
  function openOnboarding() {
    S.onboardingOpen = true;
    const input = $("onboardingRootPath");
    if (!input.value.trim()) input.value = rootWorkspace();
    setOnboardingError("");
    $("onboardingMask").classList.add("open");
    $("onboardingMask").setAttribute("aria-hidden", "false");
    setTimeout(() => { if (S.onboardingOpen) { input.focus(); input.select(); } }, 120);
  }
  function hideOnboarding() {
    S.onboardingOpen = false;
    $("onboardingMask").classList.remove("open");
    $("onboardingMask").setAttribute("aria-hidden", "true");
  }
  function dismissOnboarding() {
    hideOnboarding();
    toast("已稍后设置 · 可从侧栏「总工作区」或设置里补选");
  }
  async function chooseOnboardingRoot() {
    if (S.onboardingSaving) return;
    const input = $("onboardingRootPath");
    const raw = input.value.trim();
    if (!raw) { setOnboardingError("请先填写或选择总工作区文件夹"); input.focus(); return; }
    const button = $("btnChooseRoot");
    S.onboardingSaving = true;
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在准备…";
    setOnboardingError("");
    const keep = S.activeId;
    try {
      const data = await postJSON("/api/workspaces/root", { path: raw });
      S.state = data.state;
      const created = data.workspace && data.workspace.id;
      syncWorkspaceSelection(data.state, created || S.activeWsId);
      S.convSig = "";
      renderSidebar(true);
      updateStatusUI();
      hideOnboarding();
      input.value = data.state.root_workspace || raw;
      const stillThere = keep && (data.state.conversations || []).some((c) => c.id === keep && (c.workspace_id || "") === (S.activeWsId || ""));
      if (stillThere) await loadConversation(keep, { initial: true });
      else {
        const convs = workspaceConversations();
        if (convs.length) await loadConversation(convs[0].id, { initial: true });
        else showWelcome();
      }
      toast(created ? "已设置总工作区，并创建「默认工作区」" : "总工作区已设置", "ok");
    } catch (e) {
      setOnboardingError(e.message || "无法设置总工作区");
    } finally {
      S.onboardingSaving = false;
      button.disabled = false;
      button.textContent = oldText;
    }
  }

  // ------------------------------------------- folder / model-file picker modal
  const PICKER_FOLDER_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l1.8 2.2h7.2A1.5 1.5 0 0 1 19 9.7v7.8A1.5 1.5 0 0 1 17.5 19h-13A1.5 1.5 0 0 1 3 17.5z"/></svg>';
  const PICKER_FILE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h4M9 13h6m-6 4h6"/></svg>';
  function pickerMessage(text, isError) {
    const el = $("pickerMessage");
    el.textContent = text;
    el.style.color = isError ? "var(--red)" : "";
  }
  function pickerRows(rows) {
    const list = $("pickerList");
    list.innerHTML = "";
    if (!rows.length) {
      list.innerHTML = '<div class="picker-empty">' + (S.pickerMode === "model" ? "（没有可用模型文件或子文件夹）" : "（没有子文件夹）") + "</div>";
      return;
    }
    rows.forEach((row) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "picker-item" + (row.file ? " file" : "") + (row.file && row.path === S.pickerFile ? " selected" : "");
      item.title = row.path;
      const icon = document.createElement("span");
      icon.className = "picker-item-icon";
      if (row.file) icon.innerHTML = PICKER_FILE_ICON;
      else if (row.parent) icon.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5m6-6-6 6 6 6"/></svg>';
      else icon.innerHTML = PICKER_FOLDER_ICON;
      const name = document.createElement("span");
      name.className = "picker-item-name";
      name.textContent = row.label;
      item.appendChild(icon);
      item.appendChild(name);
      if (row.file) {
        const size = document.createElement("span");
        size.className = "picker-item-size";
        size.textContent = formatModelBytes(row.size);
        item.appendChild(size);
        item.addEventListener("click", () => {
          S.pickerFile = row.path;
          list.querySelectorAll(".picker-item.selected").forEach((node) => node.classList.remove("selected"));
          item.classList.add("selected");
          $("btnPickerChoose").disabled = false;
          $("btnPickerChoose").textContent = "使用此文件";
          pickerMessage("已选中模型文件。确认后点「使用此文件」，回到控制台会自动检测。", false);
        });
      } else {
        item.addEventListener("click", () => loadPickerDir(row.path));
      }
      list.appendChild(item);
    });
  }
  async function loadPickerDir(pathValue) {
    if (!S.pickerOpen) return;
    const seq = (S.pickerSeq || 0) + 1;
    S.pickerSeq = seq;
    const modelMode = S.pickerMode === "model";
    S.pickerPath = "";
    S.pickerDir = "";
    S.pickerFile = "";
    $("btnPickerChoose").disabled = true;
    $("btnPickerChoose").textContent = modelMode ? "使用此文件夹" : "选择此文件夹";
    $("pickerList").innerHTML = '<div class="picker-empty">正在读取…</div>';
    pickerMessage(modelMode
      ? "只读浏览。点文件夹进入；也可以直接选中 .gguf / .strata 文件，或把当前文件夹作为分片目录。"
      : "只读浏览子文件夹；点文件夹进入，选中当前目录后点「选择此文件夹」。", false);
    try {
      const api = "/api/fs?path=" + encodeURIComponent(pathValue || "") + (modelMode ? "&files=models" : "");
      const data = await fetchJSON(api);
      if (!S.pickerOpen || seq !== S.pickerSeq) return;
      const cur = data.path || "";
      S.pickerPath = cur;
      S.pickerDir = cur;
      $("pickerPath").value = cur || pathValue || "";
      $("btnPickerChoose").disabled = !cur;
      const rows = [];
      if (!pathValue) {
        (data.roots || []).forEach((p) => rows.push({ label: p, path: p }));
      } else {
        if (data.parent) rows.push({ label: "..（上一级）", path: data.parent, parent: true });
        const sep = cur.startsWith("/") ? "/" : "\\";
        const base = cur.replace(/[\\/]+$/, "");
        (data.entries || []).forEach((e) => rows.push({
          label: e.dir ? e.name + sep : e.name, path: base + sep + e.name,
          file: !e.dir, size: e.size,
        }));
      }
      pickerRows(rows);
    } catch (e) {
      if (!S.pickerOpen || seq !== S.pickerSeq) return;
      $("pickerList").innerHTML = '<div class="picker-empty error">无法读取这个目录</div>';
      pickerMessage(e.message || "无法读取目录", true);
      $("btnPickerChoose").disabled = true;
    }
  }
  function openPathPicker(start, mode) {
    if (S.pickerOpen && S.pickerResolve) { const old = S.pickerResolve; S.pickerResolve = null; old(null); }
    return new Promise((resolve) => {
      S.pickerOpen = true;
      S.pickerResolve = resolve;
      S.pickerMode = mode === "model" ? "model" : "folder";
      S.pickerFile = "";
      S.pickerDir = "";
      $("pickerTitle").textContent = S.pickerMode === "model" ? "选择模型文件" : "选择文件夹";
      $("pickerKicker").textContent = S.pickerMode === "model" ? "MODEL FILE BROWSER" : "FOLDER BROWSER";
      const initial = String(start || "").trim();
      $("pickerPath").value = initial;
      $("pickerMask").classList.add("open");
      $("pickerMask").setAttribute("aria-hidden", "false");
      loadPickerDir(initial);
      setTimeout(() => { if (S.pickerOpen) $("pickerPath").focus(); }, 100);
    });
  }
  function openFolderPicker(start) { return openPathPicker(start, "folder"); }
  function openModelPicker(start) { return openPathPicker(start, "model"); }
  function finishPicker(value) {
    if (!S.pickerOpen) return;
    S.pickerOpen = false;
    $("pickerMask").classList.remove("open");
    $("pickerMask").setAttribute("aria-hidden", "true");
    const resolve = S.pickerResolve;
    S.pickerResolve = null;
    S.pickerFile = "";
    S.pickerDir = "";
    if (resolve) resolve(value || null);
  }
  async function browseModelIntoInput() {
    if (S.modelApplying || S.modelInspecting) return;
    const picked = await openModelPicker(modelPathDirname($("modelPathInput").value));
    if (!picked) return;
    $("modelPathInput").value = picked;
    invalidateModelProbe("文件已选择，正在请 Strata 检测…");
    await inspectModelFile();
  }
  async function browseRootInto(inputId) {
    const picked = await openFolderPicker($(inputId).value.trim());
    if (picked) {
      $(inputId).value = picked;
      if (inputId === "onboardingRootPath") setOnboardingError("");
      if (inputId === "settingsRootPath") $("rootSaveNote").textContent = "目录已选 · 记得保存";
      $(inputId).focus();
    }
  }

  // --------------------------------------------------------------- console UI
  function openConsole() {
    if (S.settingsOpen) closeSettings();
    closeEffortMenu();
    S.consoleOpen = true;
    populateConsole(true);
    $("consolePanel").classList.add("open");
    $("consolePanel").setAttribute("aria-hidden", "false");
    $("consoleBackdrop").classList.add("open");
    closeMobileSidebar();
    setTimeout(() => { const x = $("closeConsole"); if (x) x.focus(); }, 120);
  }
  function closeConsole() {
    S.consoleOpen = false;
    $("consolePanel").classList.remove("open");
    $("consolePanel").setAttribute("aria-hidden", "true");
    $("consoleBackdrop").classList.remove("open");
  }
  function openMobileSidebar() { $("sidebar").classList.add("open"); $("scrim").classList.add("open"); }
  function closeMobileSidebar() { $("sidebar").classList.remove("open"); $("scrim").classList.remove("open"); }

  // -------------------------------------------------------- centred settings
  function updateRootLegacyNote() {
    const legacy = workspaceList().filter((w) => w.legacy);
    const note = $("settingsLegacyNote");
    note.hidden = !legacy.length;
    if (legacy.length) {
      const names = legacy.slice(0, 3).map((w) => "「" + w.name + "」").join("、") + (legacy.length > 3 ? " 等" : "");
      note.textContent = "有 " + legacy.length + " 个工作区不在当前总工作区下：" + names + "。它们被标记为「旧路径」，仍可继续使用；新建工作区会放在当前总工作区下。";
    }
  }
  async function saveRootFromSettings() {
    if (S.rootSaving) return;
    if (S.streaming) { toast("正在生成回答，请稍候再修改总工作区"); return; }
    const raw = $("settingsRootPath").value.trim();
    if (!raw) { toast("请先填写或选择总工作区", "error"); $("settingsRootPath").focus(); return; }
    if (rootWorkspace() && workspaceList().length && raw !== rootWorkspace()) {
      const okay = window.confirm("修改总工作区不会自动移动已有工作区。\n\n它们会保留在原路径并标记为「旧路径」，仍可继续使用；之后新建的工作区会放在新的总工作区下。\n\n继续保存？");
      if (!okay) return;
    }
    const button = $("btnSaveRoot");
    S.rootSaving = true;
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在保存…";
    $("rootSaveNote").textContent = "";
    try {
      const data = await postJSON("/api/workspaces/root", { path: raw });
      S.state = data.state;
      syncWorkspaceSelection(data.state, (data.workspace && data.workspace.id) || S.activeWsId);
      S.convSig = "";
      renderSidebar(true);
      updateStatusUI();
      $("settingsRootPath").value = data.state.root_workspace || raw;
      updateRootLegacyNote();
      $("rootSaveNote").textContent = data.workspace ? "已保存，并创建了「默认工作区」" : "已保存";
      toast(data.workspace ? "总工作区已保存，并创建「默认工作区」" : "总工作区已保存", "ok");
    } catch (e) {
      $("rootSaveNote").textContent = "";
      toast(e.message || "保存总工作区失败", "error");
    } finally {
      S.rootSaving = false;
      button.disabled = false;
      button.textContent = oldText;
    }
  }
  function openSettings() {
    if (S.consoleOpen) closeConsole();
    closeEffortMenu();
    const profile = profileOf();
    S.profileAvatarDraft = String(profile.avatar || "");
    $("settingsUserName").value = String(profile.name || "");
    $("settingsAvatarPreview").src = S.profileAvatarDraft || DEFAULT_USER_AVATAR;
    $("settingsSavedNote").textContent = "";
    $("settingsRootPath").value = rootWorkspace();
    $("rootSaveNote").textContent = "";
    updateRootLegacyNote();
    $("settingsMask").classList.add("open");
    $("settingsMask").setAttribute("aria-hidden", "false");
    S.settingsOpen = true;
    closeMobileSidebar();
    setTimeout(() => { const name = $("settingsUserName"); if (name && S.settingsOpen) { name.focus(); name.select(); } }, 140);
  }
  function closeSettings() {
    S.settingsOpen = false;
    $("settingsMask").classList.remove("open");
    $("settingsMask").setAttribute("aria-hidden", "true");
  }
  function loadAvatarFile(file) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => resolve({ img, url });
      img.onerror = () => { try { URL.revokeObjectURL(url); } catch (e) { /* ignore */ } reject(new Error("无法读取这张图片，请换一张")); };
      img.src = url;
    });
  }
  async function makeAvatarDataUrl(file) {
    const allowed = ["image/png", "image/jpeg", "image/webp", "image/gif"];
    if (!file || !allowed.includes(file.type)) throw new Error("请选择 PNG、JPG、WebP 或 GIF 图片");
    if (file.size > 20 * 1024 * 1024) throw new Error("图片大于 20 MB，请换一张小一些的图片");
    const loaded = await loadAvatarFile(file);
    try {
      const img = loaded.img;
      const w = img.naturalWidth || img.width;
      const h = img.naturalHeight || img.height;
      const side = Math.min(w, h);
      if (!side) throw new Error("图片没有有效尺寸");
      const size = 128;
      const canvas = document.createElement("canvas");
      canvas.width = size;
      canvas.height = size;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("当前浏览器无法处理图片");
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(img, (w - side) / 2, (h - side) / 2, side, side, 0, 0, size, size);
      return canvas.toDataURL("image/png");
    } finally {
      try { URL.revokeObjectURL(loaded.url); } catch (e) { /* ignore */ }
    }
  }
  async function saveProfile() {
    if (S.profileSaving) return;
    if (S.streaming) { toast("正在生成回答，请稍候再保存资料"); return; }
    const button = $("btnSaveProfile");
    S.profileSaving = true;
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在保存…";
    try {
      const data = await postJSON("/api/settings/profile", {
        name: $("settingsUserName").value,
        avatar: S.profileAvatarDraft || "",
      });
      if (S.state) S.state.profile = data.profile;
      closeSettings();
      if (S.active) renderMessages();
      toast("设置已保存", "ok");
    } catch (e) {
      toast(e.message || "保存设置失败", "error");
    } finally {
      S.profileSaving = false;
      button.disabled = false;
      button.textContent = oldText;
    }
  }

  async function saveChatSettings() {
    const button = $("btnSaveChatSettings");
    const rawTemp = $("tempInput").value.trim();
    const payload = {
      temperature: rawTemp === "" ? null : Number(rawTemp),
      max_tokens: Number($("maxTokensInput").value),
      // reasoning_effort is intentionally omitted: it is adjusted inline in
      // the composer and saving this form must not overwrite that choice.
      system_prompt: $("systemPromptInput").value,
    };
    if (rawTemp !== "" && (!Number.isFinite(payload.temperature) || payload.temperature < 0 || payload.temperature > 2)) {
      toast("温度需要在 0 到 2 之间", "error"); $("tempInput").focus(); return;
    }
    button.disabled = true;
    try {
      const data = await postJSON("/api/settings/chat", payload);
      if (S.state) S.state.chat = data.chat;
      $("chatSavedNote").textContent = "已保存 · 下一次发送生效";
      updateStatusUI();
      toast("对话参数已保存", "ok");
      setTimeout(() => { $("chatSavedNote").textContent = ""; }, 3600);
    } catch (e) { toast(e.message || "保存失败", "error"); }
    finally { button.disabled = false; }
  }

  async function applyRuntimeSettings() {
    const context = Number($("contextInput").value);
    const current = Number((S.state && S.state.runtime && S.state.runtime.context) || 0);
    if (context === current) { toast("上下文已经是 " + fmtContext(context)); return; }
    if (S.streaming) { toast("正在生成回答，请先停止再重启 Strata"); return; }
    if (!window.confirm("将把 Strata 的上下文改为 " + fmtContext(context) + " 并重启引擎。\n模型会重新载入，过程中暂时不能发消息。继续吗？")) return;
    const button = $("applyRuntime");
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = "正在请求重启…";
    try {
      const data = await postJSON("/api/settings/runtime", { context });
      if (S.state && data.context) S.state.runtime.context = data.context;
      toast(data.restart_started ? "已开始重启 Strata…" : "设置已保存", "ok");
      button.textContent = "正在重启 Strata…";
      await refreshState();
      // Keep the button's progress label until polling sees busy finish.
      let attempts = 0;
      const wait = setInterval(async () => {
        attempts++;
        await refreshState();
        const st = (S.state && S.state.strata) || {};
        if (button.isConnected) {
          if (st.busy) { button.textContent = "正在重启 Strata…"; return; }
          clearInterval(wait);
          button.textContent = oldText;
          button.disabled = false;
          populateConsole(true);
          if (st.connected) toast("Strata 已用 " + fmtContext(context) + " 上下文重启", "ok");
        } else { clearInterval(wait); }
        if (attempts > 240) { clearInterval(wait); }
      }, 1200);
    } catch (e) {
      button.disabled = false; button.textContent = oldText;
      toast(e.message || "无法修改上下文", "error");
    }
  }

  async function startStrata() {
    const button = $("btnStartStrata");
    button.disabled = true;
    button.textContent = "正在启动…";
    try {
      await postJSON("/api/strata/start", {});
      toast("Strata 正在启动，首次准备可能需要几分钟", "ok");
      await refreshState();
      populateConsole(true);
    } catch (e) {
      toast(e.message || "无法启动 Strata", "error");
    } finally { button.disabled = false; button.textContent = "启动 Strata"; }
  }
  async function stopStrata() {
    if (!window.confirm("停止 Strata 引擎？当前模型会从显存/内存中卸载。")) return;
    try {
      await postJSON("/api/strata/stop", {});
      toast("Strata 已停止");
      await refreshState();
    } catch (e) { toast(e.message || "无法停止 Strata", "error"); }
  }

  // --------------------------------------------------------------- DOM events
  function bindEvents() {
    $("newChat").addEventListener("click", newChat);
    $("newWorkspace").addEventListener("click", createWorkspaceFlow);
    $("rootWorkspaceBtn").addEventListener("click", () => { if (rootWorkspace()) openSettings(); else openOnboarding(); });
    $("wsList").addEventListener("click", (e) => {
      const action = e.target.closest("[data-ws-act]");
      if (action) {
        e.stopPropagation();
        if (action.dataset.wsAct === "rename") renameWorkspace(action.dataset.wsId);
        else if (action.dataset.wsAct === "delete") deleteWorkspace(action.dataset.wsId);
        return;
      }
      const item = e.target.closest(".ws-item");
      if (item) switchWorkspace(item.dataset.wsId);
    });
    $("wsList").addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.classList && e.target.classList.contains("ws-item")) {
        e.preventDefault(); e.target.click();
      }
    });
    $("btnOnboardingBrowse").addEventListener("click", () => browseRootInto("onboardingRootPath"));
    $("btnChooseRoot").addEventListener("click", chooseOnboardingRoot);
    $("btnRootLater").addEventListener("click", dismissOnboarding);
    $("onboardingRootPath").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); chooseOnboardingRoot(); } });
    $("btnSettingsBrowse").addEventListener("click", () => browseRootInto("settingsRootPath"));
    $("btnSaveRoot").addEventListener("click", saveRootFromSettings);
    $("settingsRootPath").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); saveRootFromSettings(); } });
    $("btnPickerGo").addEventListener("click", () => loadPickerDir($("pickerPath").value.trim()));
    $("pickerPath").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); loadPickerDir($("pickerPath").value.trim()); } });
    $("btnPickerChoose").addEventListener("click", () => finishPicker(S.pickerFile || S.pickerPath));
    $("btnPickerCancel").addEventListener("click", () => finishPicker(null));
    $("closePicker").addEventListener("click", () => finishPicker(null));
    $("pickerMask").addEventListener("click", (e) => { if (e.target === $("pickerMask")) finishPicker(null); });
    $("modelPathInput").addEventListener("input", () => {
      invalidateModelProbe($("modelPathInput").value.trim() ? "路径已更改，请重新检测模型文件。" : "");
    });
    $("modelLabelInput").addEventListener("input", () => updateModelSourceUI());
    $("btnBrowseModel").addEventListener("click", browseModelIntoInput);
    $("btnInspectModel").addEventListener("click", inspectModelFile);
    $("btnApplyModel").addEventListener("click", applyModelSettings);
    $("btnResetModel").addEventListener("click", resetOfficialModel);
    $("openSettings").addEventListener("click", openSettings);
    $("topConsole").addEventListener("click", openConsole);
    $("closeConsole").addEventListener("click", closeConsole);
    $("consoleBackdrop").addEventListener("click", closeConsole);
    $("closeSettings").addEventListener("click", closeSettings);
    $("btnCancelSettings").addEventListener("click", closeSettings);
    $("btnSaveProfile").addEventListener("click", saveProfile);
    $("settingsMask").addEventListener("click", (e) => { if (e.target === $("settingsMask")) closeSettings(); });
    $("settingsUserName").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); saveProfile(); } });
    $("btnUploadAvatar").addEventListener("click", () => $("userAvatarFile").click());
    $("btnResetAvatar").addEventListener("click", () => {
      S.profileAvatarDraft = "";
      $("settingsAvatarPreview").src = DEFAULT_USER_AVATAR;
      $("settingsSavedNote").textContent = "已选默认头像 · 记得保存";
    });
    $("userAvatarFile").addEventListener("change", async () => {
      const picker = $("userAvatarFile");
      const file = picker.files && picker.files[0];
      if (!file) return;
      try {
        const dataUrl = await makeAvatarDataUrl(file);
        S.profileAvatarDraft = dataUrl;
        $("settingsAvatarPreview").src = dataUrl;
        $("settingsSavedNote").textContent = "新头像已预览 · 记得保存";
      } catch (e) {
        toast(e.message || "无法处理这张图片", "error");
      } finally {
        picker.value = "";
      }
    });
    $("menuBtn").addEventListener("click", openMobileSidebar);
    $("sidebarClose").addEventListener("click", closeMobileSidebar);
    $("scrim").addEventListener("click", closeMobileSidebar);
    $("themeBtn").addEventListener("click", () => {
      const root = document.documentElement;
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* ignore */ }
    });

    $("convList").addEventListener("click", (e) => {
      const action = e.target.closest("[data-act]");
      if (action) {
        e.stopPropagation();
        if (action.dataset.act === "rename") renameConversation(action.dataset.id);
        else if (action.dataset.act === "delete") deleteConversation(action.dataset.id);
        return;
      }
      const item = e.target.closest(".conv-item");
      if (item) { if (S.streaming) { toast("正在生成回答，请先停止再切换会话"); return; } loadConversation(item.dataset.id); }
    });
    $("convList").addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.classList && e.target.classList.contains("conv-item")) {
        e.preventDefault(); e.target.click();
      }
    });

    const input = $("input");
    input.addEventListener("input", () => { resizeInput(); updateComposerUI(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault(); if (!S.streaming) sendMessage();
      }
    });
    $("sendBtn").addEventListener("click", () => sendMessage());
    $("stopBtn").addEventListener("click", stopGeneration);
    $("effortTrigger").addEventListener("click", (e) => {
      e.stopPropagation();
      if ($("effortMenu").hidden) { updateEffortUI(); openEffortMenu(); } else closeEffortMenu();
    });
    $("effortMenu").addEventListener("click", (e) => {
      const option = e.target.closest(".effort-option");
      if (option) selectEffort(option.dataset.effort || "");
    });
    document.addEventListener("click", (e) => {
      if (!$("effortMenu").hidden && !e.target.closest("#effortMenu") && !e.target.closest("#effortTrigger")) closeEffortMenu();
    });

    $("suggestGrid").addEventListener("click", (e) => {
      const card = e.target.closest(".suggest-card");
      if (!card) return;
      const prompt = card.dataset.prompt || "";
      if (S.streaming) { toast("正在生成回答，请稍等"); return; }
      if (/\n\n$/.test(prompt)) {
        input.value = prompt; resizeInput(); input.focus(); updateComposerUI();
        input.setSelectionRange(input.value.length, input.value.length);
      } else sendMessage(prompt);
    });

    $("chatView").addEventListener("scroll", () => {
      S.autoScroll = distanceFromBottom() < 110;
      updateScrollButton();
    }, { passive: true });
    $("scrollBottom").addEventListener("click", () => { S.autoScroll = true; scrollToBottom(true); updateScrollButton(); });

    $("messages").addEventListener("click", async (e) => {
      const codeBtn = e.target.closest(".code-copy");
      if (codeBtn) {
        const ok = await copyText(CODE_STORE.get(codeBtn.dataset.code) || "");
        codeBtn.textContent = ok ? "已复制" : "复制失败";
        setTimeout(() => { if (codeBtn.isConnected) codeBtn.textContent = "复制"; }, 1400);
        return;
      }
      const action = e.target.closest("[data-act]");
      if (action && action.dataset.act === "copy-msg") {
        const msg = (S.active && S.active.messages || []).find((m) => m.id === action.dataset.id);
        if (!msg) return;
        const ok = await copyText(msg.content || "");
        const old = action.innerHTML;
        action.textContent = ok ? "已复制" : "复制失败";
        if (ok) toast("已复制到剪贴板");
        setTimeout(() => { if (action.isConnected) action.innerHTML = old; }, 1400);
      }
    });

    $("btnSaveChatSettings").addEventListener("click", saveChatSettings);
    $("applyRuntime").addEventListener("click", applyRuntimeSettings);
    $("btnStartStrata").addEventListener("click", startStrata);
    $("btnRefreshStatus").addEventListener("click", async () => { await refreshState(); toast("状态已刷新"); });
    $("btnStopStrata").addEventListener("click", stopStrata);

    document.addEventListener("keydown", (e) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === "k") { e.preventDefault(); newChat(); }
      if (e.key === "Escape") {
        if (S.pickerOpen) { finishPicker(null); return; }
        if (S.onboardingOpen) { if (!S.onboardingSaving) dismissOnboarding(); return; }
        if (!$("effortMenu").hidden) { closeEffortMenu(); return; }
        if (S.settingsOpen) { closeSettings(); return; }
        if (S.consoleOpen) { closeConsole(); return; }
        closeMobileSidebar();
      }
    });
  }

  function resizeInput() {
    const input = $("input");
    input.style.height = "auto";
    const next = Math.min(180, Math.max(28, input.scrollHeight));
    input.style.height = next + "px";
  }

  function init() {
    bindEvents();
    resizeInput();
    updateComposerUI();
    initialLoad().then(() => {
      setInterval(async () => {
        if (document.hidden || S.polling) return;
        await refreshState();
      }, 2500);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
