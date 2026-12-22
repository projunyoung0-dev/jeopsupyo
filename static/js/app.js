/* 접수표 — 날짜(D-day) 계산, 상황·조건 필터, 내 접수표(localStorage), .ics, 공유 PNG, 상태 화면 */
(function () {
  "use strict";

  var STORE_KEY = "jeopsupyo.my.v1";
  var dataEl = document.getElementById("jeopsu-data");
  var JEOPSU = { certs: {}, site: { url: "" } };
  try { if (dataEl) JEOPSU = JSON.parse(dataEl.textContent); } catch (e) { /* noop */ }

  // ------------------------------------------------------------ date helpers
  function kstToday() {
    try {
      var s = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
      var p = s.split("-");
      return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    } catch (e) {
      var n = new Date();
      return new Date(Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()));
    }
  }
  function parseISO(iso) {
    var p = (iso || "").split("-");
    return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
  }
  function diffDays(iso, today) {
    return Math.round((parseISO(iso) - today) / 86400000);
  }
  function ddayText(iso, today) {
    var n = diffDays(iso, today);
    if (isNaN(n)) return "";
    if (n === 0) return "오늘";
    return n > 0 ? "D-" + n : "D+" + (-n);
  }
  var WD = ["일", "월", "화", "수", "목", "금", "토"];
  function mdText(iso) {
    var d = parseISO(iso);
    return (d.getUTCMonth() + 1) + "." + d.getUTCDate() + "(" + WD[d.getUTCDay()] + ")";
  }
  function mdRange(a, b) {
    if (!a) return "";
    if (!b || a === b) return mdText(a);
    return mdText(a) + "~" + mdText(b);
  }
  function won(n) { return n == null ? "—" : Number(n).toLocaleString("ko-KR") + "원"; }

  function initDates() {
    var today = kstToday();
    var t = document.getElementById("today-date");
    if (t) {
      t.textContent = today.getUTCFullYear() + ". " + (today.getUTCMonth() + 1) + ". " + today.getUTCDate() + ".(" + WD[today.getUTCDay()] + ")";
      t.setAttribute("datetime", today.toISOString().slice(0, 10));
    }
    document.querySelectorAll("time.js-dday[data-date]").forEach(function (el) {
      var txt = ddayText(el.getAttribute("data-date"), today);
      if (txt) el.textContent = txt;
      var n = diffDays(el.getAttribute("data-date"), today);
      if (n < 0) el.classList.add("is-past");
    });
  }

  // ------------------------------------------------------------ toast
  var toastTimer = null;
  function toast(msg) {
    var el = document.getElementById("toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.setAttribute("role", "status");
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("is-on"); }, 2600);
  }

  // ------------------------------------------------------------ home table
  function initTable() {
    var table = document.getElementById("jeopsu-table");
    if (!table) return;
    var tbody = table.querySelector("tbody");
    var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr.jrow"));
    var noResult = document.getElementById("no-result-row");
    var countEl = document.getElementById("result-count");
    var showAllBtn = document.getElementById("f-showall");
    var labelEl = document.getElementById("table-audience-label");
    var chips = Array.prototype.slice.call(document.querySelectorAll(".chip[data-chip]"));
    var budgetBtns = Array.prototype.slice.call(document.querySelectorAll(".fbtn[data-budget]"));
    var cbNoPre = document.getElementById("f-noprereq");
    var cbQnet = document.getElementById("f-qnet");
    var cbJan = document.getElementById("f-jan");
    var sortSel = document.getElementById("f-sort");

    var params = new URLSearchParams(location.search);
    var state = {
      chip: params.get("aud") || (chips[0] ? chips[0].getAttribute("data-chip") : "midlife"),
      budget: "all", noPre: false, qnet: false, jan: false, showAll: false, sort: "rank"
    };
    if (chips.every(function (c) { return c.getAttribute("data-chip") !== state.chip; }) && chips[0]) state.chip = chips[0].getAttribute("data-chip");

    function setActiveChip() {
      chips.forEach(function (c) {
        var on = c.getAttribute("data-chip") === state.chip;
        c.classList.toggle("is-active", on);
        c.setAttribute("aria-pressed", on ? "true" : "false");
        if (on && labelEl) labelEl.textContent = c.textContent.trim();
      });
    }
    function numAttr(row, k) { var v = row.getAttribute(k); return v ? Number(v) : null; }

    function apply(reorder) {
      var today = kstToday();
      var vis = [];
      rows.forEach(function (row) {
        var rank = numAttr(row, "data-rank-" + state.chip);
        var fee = row.getAttribute("data-fee");
        var ok = true;
        if (state.budget !== "all") ok = ok && fee !== "" && Number(fee) <= Number(state.budget);
        if (state.noPre) ok = ok && row.getAttribute("data-prereq") === "0";
        if (state.qnet) ok = ok && row.getAttribute("data-qnet") === "1";
        if (state.jan) ok = ok && row.getAttribute("data-jan") === "1";
        if (!state.showAll) ok = ok && rank !== null;
        var jr = row.querySelector(".jrank");
        if (jr) jr.textContent = rank !== null ? String(rank) : "—";
        var ai = row.querySelector('[data-ai-for="' + state.chip + '"]');
        row.querySelectorAll("[data-ai-for]").forEach(function (el) {
          el.hidden = el.getAttribute("data-ai-for") !== state.chip;
        });
        var qlink = row.querySelector(".jai a");
        if (qlink) {
          var q = row.getAttribute("data-q-" + state.chip);
          if (q) qlink.href = q;
        }
        row.hidden = !ok;
        row.dataset.visRank = rank === null ? "" : String(rank);
        if (ok) vis.push(row);
      });

      if (reorder !== false) {
        vis.sort(function (a, b) {
          var ra = a.dataset.visRank === "" ? 999 : +a.dataset.visRank;
          var rb = b.dataset.visRank === "" ? 999 : +b.dataset.visRank;
          var fa = a.getAttribute("data-fee") === "" ? 1e12 : +a.getAttribute("data-fee");
          var fb = b.getAttribute("data-fee") === "" ? 1e12 : +b.getAttribute("data-fee");
          var da = a.getAttribute("data-next") || "9999-12-31";
          var db = b.getAttribute("data-next") || "9999-12-31";
          if (state.sort === "fee") return fa - fb || ra - rb;
          if (state.sort === "deadline") return da < db ? -1 : da > db ? 1 : ra - rb;
          return ra - rb || fa - fb;
        });
        vis.forEach(function (r) { tbody.insertBefore(r, noResult || null); });
      }
      if (noResult) noResult.hidden = vis.length > 0;
      if (countEl) countEl.textContent = vis.length + "종목";
      var unranked = rows.filter(function (r) { return numAttr(r, "data-rank-" + state.chip) === null; }).length;
      if (showAllBtn) {
        showAllBtn.textContent = state.showAll ? "추천 밖 종목 숨기기" : "추천 밖 " + unranked + "종목 더 보기";
        showAllBtn.setAttribute("aria-pressed", state.showAll ? "true" : "false");
        showAllBtn.classList.toggle("is-active", state.showAll);
        showAllBtn.hidden = unranked === 0;
      }
    }

    chips.forEach(function (c) {
      c.addEventListener("click", function () {
        state.chip = c.getAttribute("data-chip");
        setActiveChip();
        try {
          var u = new URL(location.href);
          u.searchParams.set("aud", state.chip);
          history.replaceState(null, "", u.toString());
        } catch (e) { /* noop */ }
        apply(true);
      });
    });
    budgetBtns.forEach(function (b) {
      b.addEventListener("click", function () {
        state.budget = b.getAttribute("data-budget");
        budgetBtns.forEach(function (x) {
          var on = x === b;
          x.classList.toggle("is-active", on);
          x.setAttribute("aria-pressed", on ? "true" : "false");
        });
        apply(true);
      });
    });
    if (cbNoPre) cbNoPre.addEventListener("change", function () { state.noPre = cbNoPre.checked; apply(true); });
    if (cbQnet) cbQnet.addEventListener("change", function () { state.qnet = cbQnet.checked; apply(true); });
    if (cbJan) cbJan.addEventListener("change", function () { state.jan = cbJan.checked; apply(true); });
    if (sortSel) sortSel.addEventListener("change", function () { state.sort = sortSel.value; apply(true); });
    if (showAllBtn) showAllBtn.addEventListener("click", function () { state.showAll = !state.showAll; apply(true); });

    setActiveChip();
    apply(true);
  }

  // ------------------------------------------------------------ my list
  function loadMy() {
    try {
      var v = JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
      return Array.isArray(v) ? v.filter(function (s) { return JEOPSU.certs[s]; }) : [];
    } catch (e) { return []; }
  }
  function saveMy(list) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(list)); } catch (e) { /* noop */ }
  }

  function nextRegOf(cert, today) {
    var regs = (cert.events || []).filter(function (e) { return e.type === "reg"; });
    var ts = today.toISOString().slice(0, 10);
    for (var i = 0; i < regs.length; i++) if (regs[i].start <= ts && ts <= regs[i].end) return { e: regs[i], ongoing: true };
    for (var j = 0; j < regs.length; j++) if (regs[j].start > ts) return { e: regs[j], ongoing: false };
    return null;
  }

  function renderMy() {
    var list = loadMy();
    var ol = document.getElementById("my-list");
    var empty = document.getElementById("my-empty");
    var sumEl = document.getElementById("my-sum");
    var navCount = document.getElementById("nav-my-count");
    if (navCount) navCount.textContent = String(list.length);
    document.querySelectorAll("[data-add-cert]").forEach(function (btn) {
      var slug = btn.getAttribute("data-add-cert");
      var on = list.indexOf(slug) >= 0;
      btn.classList.toggle("is-added", on);
      btn.textContent = on ? "내 접수표에서 빼기" : "내 접수표에 담기";
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (!ol) return;
    ol.textContent = "";
    var today = kstToday();
    var total = 0, soonest = null, soonestName = "";
    list.forEach(function (slug) {
      var c = JEOPSU.certs[slug];
      if (!c) return;
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = c.url; a.className = "my__name"; a.textContent = c.name;
      var meta = document.createElement("span");
      meta.className = "my__meta";
      meta.textContent = c.feeText + (c.feeTotal ? "" : " · 발급 50,000원");
      a.appendChild(meta);
      var dd = document.createElement("span");
      dd.className = "my__dday";
      var nr = nextRegOf(c, today);
      if (nr) {
        dd.textContent = (nr.ongoing ? "접수 중 · " : mdText(nr.e.start) + " · ") + ddayText(nr.ongoing ? nr.e.end : nr.e.start, today);
        if (nr.e.start > soonest || soonest === null) { soonest = nr.e.start; soonestName = c.name; }
      } else {
        dd.textContent = "일정 없음";
      }
      var rm = document.createElement("button");
      rm.type = "button"; rm.className = "my__rm"; rm.textContent = "빼기";
      rm.setAttribute("aria-label", c.name + " 내 접수표에서 빼기");
      rm.addEventListener("click", function () {
        var l = loadMy().filter(function (s) { return s !== slug; });
        saveMy(l); renderMy(); toast(c.name + "을(를) 뺐습니다.");
      });
      li.appendChild(a); li.appendChild(dd); li.appendChild(rm);
      ol.appendChild(li);
      if (c.feeTotal) total += c.feeTotal;
    });
    if (empty) empty.hidden = list.length > 0;
    if (sumEl) {
      sumEl.hidden = list.length === 0;
      if (list.length) {
        sumEl.innerHTML = "";
        var s1 = document.createElement("span");
        s1.appendChild(document.createTextNode("담은 " + list.length + "종목 · 응시료 합계 "));
        var st = document.createElement("strong");
        st.textContent = won(total);
        s1.appendChild(st);
        s1.appendChild(document.createTextNode(" · 가장 급한 접수 " + (soonestName ? soonestName + " " + mdText(soonest) + " " + ddayText(soonest, today) : "없음")));
        sumEl.appendChild(s1);
      }
    }
  }

  function addOrRemove(slug) {
    var list = loadMy();
    var i = list.indexOf(slug);
    var c = JEOPSU.certs[slug];
    if (i >= 0) {
      list.splice(i, 1); saveMy(list); renderMy();
      toast((c ? c.name : slug) + "을(를) 내 접수표에서 뺐습니다.");
    } else {
      list.push(slug); saveMy(list); renderMy();
      var extra = "";
      if (c && c.nextReg) extra = " · 다음 접수 " + c.nextReg.label + " " + ddayText(c.nextReg.start, kstToday());
      toast((c ? c.name : slug) + "을(를) 담았습니다" + extra);
    }
  }

  // ------------------------------------------------------------ ICS in browser
  function icsEscape(s) { return String(s || "").replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n"); }
  function addDays(iso, n) {
    var d = parseISO(iso); d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10).replace(/-/g, "");
  }
  function buildICS(slugs) {
    var today = kstToday().toISOString().slice(0, 10).replace(/-/g, "");
    var out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//jeopsupyo//2027 browser//KO", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:" + icsEscape("접수표 2027 — 내 접수표"), "X-WR-TIMEZONE:Asia/Seoul"];
    slugs.forEach(function (slug) {
      var c = JEOPSU.certs[slug]; if (!c) return;
      (c.events || []).forEach(function (e, idx) {
        out.push("BEGIN:VEVENT");
        out.push("UID:" + slug + "-" + idx + "-" + e.start.replace(/-/g, "") + "@jeopsupyo");
        out.push("DTSTAMP:" + today + "T000000Z");
        out.push("DTSTART;VALUE=DATE:" + e.start.replace(/-/g, ""));
        out.push("DTEND;VALUE=DATE:" + addDays(e.end || e.start, 1));
        out.push("SUMMARY:" + icsEscape(c.name + " " + e.label));
        out.push("DESCRIPTION:" + icsEscape(c.name + " " + e.label + " · " + mdRange(e.start, e.end) + " · 공식 자료 확인 2026-12-22 · 접수표"));
        out.push("URL:" + (/^https?:/.test(c.url) ? c.url : location.origin + c.url));
        out.push("END:VEVENT");
      });
    });
    out.push("END:VCALENDAR");
    return out.join("\r\n") + "\r\n";
  }
  function downloadBlob(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 3000);
  }

  // ------------------------------------------------------------ share card (canvas 1080x1350)
  function drawShareCard(slugs, filename) {
    var canvas = document.createElement("canvas");
    canvas.width = 1080; canvas.height = 1350;
    var ctx = canvas.getContext("2d");
    var today = kstToday();
    var PAPER = "#f4efe2", INK = "#15161a", NAVY = "#1d3a5f", STAMP = "#c8322b", SOFT = "#58564e";
    ctx.fillStyle = PAPER; ctx.fillRect(0, 0, 1080, 1350);
    ctx.fillStyle = INK; ctx.fillRect(0, 0, 1080, 16);
    ctx.strokeStyle = INK; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(64, 150); ctx.lineTo(1016, 150); ctx.stroke();
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(64, 158); ctx.lineTo(1016, 158); ctx.stroke();

    function font(weight, size, family) { return weight + " " + size + "px " + family; }
    var SERIF = '"JS Serif", "Noto Serif KR", serif';
    var SANS = '"JS Sans", "Noto Sans KR", sans-serif';
    var MONO = '"JS Mono", ui-monospace, monospace';

    ctx.fillStyle = INK; ctx.font = font(700, 58, SERIF); ctx.textBaseline = "top";
    ctx.fillText("접수표", 64, 58);
    ctx.fillStyle = SOFT; ctx.font = font(400, 24, SANS);
    ctx.fillText("AI가 뽑은 자격증 1위, 2027년 접수표로", 250, 84);
    ctx.fillStyle = NAVY; ctx.font = font(400, 24, MONO); ctx.textAlign = "right";
    ctx.fillText("측정 " + ((JEOPSU.week && JEOPSU.week.code) || "") + " · 출처: GenRank.com", 1016, 80);
    ctx.textAlign = "left";

    var title = slugs.length === 1 && JEOPSU.certs[slugs[0]] ? JEOPSU.certs[slugs[0]].name : "내 접수표";
    ctx.fillStyle = INK;
    var tsize = title.length > 14 ? 68 : 84;
    ctx.font = font(700, tsize, SERIF);
    ctx.fillText(title, 64, 206);
    ctx.fillStyle = SOFT; ctx.font = font(400, 28, SANS);
    ctx.fillText((slugs.length === 1 ? "2027년 접수표" : "담은 자격증 " + slugs.length + "종목 · 2027년 접수표") + " · " + today.getUTCFullYear() + ". " + (today.getUTCMonth() + 1) + ". " + today.getUTCDate() + ".(" + WD[today.getUTCDay()] + ")", 64, 206 + tsize + 18);

    // stamp
    ctx.save();
    ctx.translate(900, 260); ctx.rotate(-7 * Math.PI / 180);
    ctx.strokeStyle = STAMP; ctx.lineWidth = 6; ctx.strokeRect(-100, -54, 200, 108);
    ctx.lineWidth = 2; ctx.strokeRect(-90, -44, 180, 88);
    ctx.fillStyle = STAMP; ctx.font = font(700, 52, SERIF); ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("2027", 0, 4);
    ctx.restore();
    ctx.textAlign = "left"; ctx.textBaseline = "top";

    var y = 400;
    ctx.strokeStyle = INK; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(64, y); ctx.lineTo(1016, y); ctx.stroke();
    var total = 0;
    slugs.slice(0, 6).forEach(function (slug, idx) {
      var c = JEOPSU.certs[slug]; if (!c) return;
      if (c.feeTotal) total += c.feeTotal;
      ctx.fillStyle = STAMP; ctx.font = font(700, 30, MONO);
      ctx.fillText(String(idx + 1), 64, y + 24);
      ctx.fillStyle = INK; ctx.font = font(700, 40, SERIF);
      ctx.fillText(c.name, 112, y + 18);
      ctx.fillStyle = NAVY; ctx.font = font(400, 26, MONO);
      var nr = nextRegOf(c, today);
      var line = c.feeText + (nr ? " · " + (nr.ongoing ? "접수 중" : mdText(nr.e.start)) + " " + ddayText(nr.ongoing ? nr.e.end : nr.e.start, today) : " · 일정 없음");
      ctx.fillText(line, 112, y + 70);
      ctx.strokeStyle = "#c3baa5"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(64, y + 118); ctx.lineTo(1016, y + 118); ctx.stroke();
      y += 124;
    });
    if (slugs.length > 6) {
      ctx.fillStyle = SOFT; ctx.font = font(400, 26, SANS);
      ctx.fillText("외 " + (slugs.length - 6) + "종목", 112, y + 16);
      y += 50;
    }
    ctx.fillStyle = INK; ctx.font = font(700, 34, MONO);
    ctx.fillText("응시료 합계  " + won(total), 64, y + 22);

    ctx.strokeStyle = INK; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(64, 1216); ctx.lineTo(1016, 1216); ctx.stroke();
    ctx.fillStyle = SOFT; ctx.font = font(400, 24, SANS);
    ctx.fillText("AI 순위 출처: GenRank.com (측정 " + ((JEOPSU.week && JEOPSU.week.code) || "") + ") · 공식 자료 확인 2026-12-22", 64, 1240);
    ctx.fillStyle = NAVY; ctx.font = font(400, 24, MONO);
    ctx.fillText((JEOPSU.site.url || "").replace(/^https?:\/\//, ""), 64, 1278);

    var finish = function () {
      canvas.toBlob(function (blob) {
        if (!blob) { toast("이미지를 만들지 못했습니다."); return; }
        downloadBlob(blob, filename || "jeopsupyo-card.png");
        toast("접수표 이미지를 저장했습니다.");
      }, "image/png");
    };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(finish); else finish();
  }

  function initMy() {
    renderMy();
    document.querySelectorAll("[data-add-cert]").forEach(function (btn) {
      btn.addEventListener("click", function () { addOrRemove(btn.getAttribute("data-add-cert")); });
    });
    var clearBtn = document.getElementById("my-clear");
    if (clearBtn) clearBtn.addEventListener("click", function () {
      if (!loadMy().length) { toast("담은 자격증이 없습니다."); return; }
      saveMy([]); renderMy(); toast("내 접수표를 비웠습니다.");
    });
    var icsBtn = document.getElementById("my-ics");
    if (icsBtn) icsBtn.addEventListener("click", function () {
      var list = loadMy();
      if (!list.length) { toast("먼저 접수표에 자격증을 담아 주세요."); return; }
      downloadBlob(new Blob([buildICS(list)], { type: "text/calendar;charset=utf-8" }), "jeopsupyo-my-2027.ics");
      toast("담은 " + list.length + "종목 일정을 .ics로 저장했습니다.");
    });
    var shareBtn = document.getElementById("my-share");
    if (shareBtn) shareBtn.addEventListener("click", function () {
      var list = loadMy();
      if (!list.length) { toast("먼저 접수표에 자격증을 담아 주세요."); return; }
      drawShareCard(list, "jeopsupyo-nae-jeopsupyo.png");
    });
    document.querySelectorAll("[data-share-cert]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var slug = btn.getAttribute("data-share-cert");
        drawShareCard([slug], "jeopsupyo-" + slug + ".png");
      });
    });
  }

  // ------------------------------------------------------------ state panel (?state=empty|slow|error)
  function initState() {
    var panel = document.getElementById("state-panel");
    if (!panel) return;
    var params = new URLSearchParams(location.search);
    var state = params.get("state");
    if (!state || ["empty", "slow", "error"].indexOf(state) < 0) return;
    var box = document.getElementById("state-" + state);
    if (!box) return;
    panel.hidden = false;
    panel.querySelectorAll(".state-panel__box").forEach(function (b) { b.hidden = b !== box; });
    if (state === "slow") {
      var msg = document.getElementById("state-slow-msg");
      setTimeout(function () {
        if (msg) msg.textContent = "그래도 응답이 없으면 저장본으로 계속 보기를 누르세요. 화면의 수치는 마지막 저장본 그대로입니다.";
      }, 2600);
    }
    function close() {
      panel.hidden = true;
      try {
        var u = new URL(location.href);
        u.searchParams.delete("state");
        history.replaceState(null, "", u.toString());
      } catch (e) { /* noop */ }
    }
    panel.querySelectorAll("[data-state-close]").forEach(function (b) { b.addEventListener("click", close); });
    panel.addEventListener("click", function (e) { if (e.target === panel) close(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
  }

  function init() {
    initDates();
    initTable();
    initMy();
    initState();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
