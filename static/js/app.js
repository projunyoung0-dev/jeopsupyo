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
        var qlink = row.querySelector(".js-gr-q");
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
        saveMy(l); renderMy(); toast("내 접수표에서 뺐습니다: " + c.name);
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
      toast("내 접수표에서 뺐습니다: " + (c ? c.name : slug));
    } else {
      list.push(slug); saveMy(list); renderMy();
      var extra = "";
      if (c && c.nextReg) extra = " · 다음 접수 " + c.nextReg.label + " " + ddayText(c.nextReg.start, kstToday());
      toast("내 접수표에 담았습니다: " + (c ? c.name : slug) + extra);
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
        if (e.type === "reg") {
          out.push("BEGIN:VALARM");
          out.push("ACTION:DISPLAY");
          out.push("DESCRIPTION:" + icsEscape(c.name + " " + e.label + " 오늘 시작 — 원서접수"));
          out.push("TRIGGER;VALUE=DATE-TIME:" + e.start.replace(/-/g, "") + "T000000Z");
          out.push("END:VALARM");
        }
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
  function drawShareCard(slugs, filename, opts) {
    opts = opts || {};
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
    ctx.fillText("AI가 놓친 시험 일정, 2027 수험표로", 250, 84);
    ctx.fillStyle = NAVY; ctx.font = font(400, 24, MONO); ctx.textAlign = "right";
    ctx.fillText("측정 " + ((JEOPSU.week && JEOPSU.week.code) || "") + " · 출처: GenRank.com", 1016, 80);
    ctx.textAlign = "left";

    var title = opts.heading || (slugs.length === 1 && JEOPSU.certs[slugs[0]] ? JEOPSU.certs[slugs[0]].name : "내 접수표");
    ctx.fillStyle = INK;
    var tsize = title.length > 14 ? 68 : 84;
    ctx.font = font(700, tsize, SERIF);
    ctx.fillText(title, 64, 206);
    ctx.fillStyle = SOFT; ctx.font = font(400, 28, SANS);
    var subline = opts.sub || ((slugs.length === 1 ? "2027년 접수표" : "담은 자격증 " + slugs.length + "종목 · 2027년 접수표") + " · " + today.getUTCFullYear() + ". " + (today.getUTCMonth() + 1) + ". " + today.getUTCDate() + ".(" + WD[today.getUTCDay()] + ")");
    var subSize = subline.length > 30 ? 22 : 28;
    ctx.font = font(400, subSize, SANS);
    ctx.fillText(subline, 64, 206 + tsize + 18 + (28 - subSize));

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
      var nameW = ctx.measureText(c.name).width;
      if (c.officialBadge) {
        ctx.fillStyle = NAVY; ctx.font = font(400, 21, MONO);
        var badgeLine = "공식 원문 대조 · " + c.officialBadge;
        if (c.aiCheck) badgeLine += " · AI 접수일 " + c.aiCheck.reg_n + "/" + c.aiCheck.n;
        ctx.fillText(badgeLine, Math.min(112 + nameW + 14, 1016 - ctx.measureText(badgeLine).width), y + 30);
      }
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
    ctx.fillStyle = STAMP; ctx.font = font(700, 22, SANS);
    ctx.fillText("AI 6곳 모두 접수일 미표기 0/36 · 응시료 금액 1/36 (2.8%) · 2024 개정 320시간 정정", 64, 1232);
    ctx.fillStyle = SOFT; ctx.font = font(400, 21, SANS);
    ctx.fillText("출처: GenRank.com (측정 " + ((JEOPSU.week && JEOPSU.week.code) || "") + ") · 큐넷·국시원·주관처 2027 공식 공고 23건 대조 · 확인 2026-12-22", 64, 1264);
    ctx.fillStyle = NAVY; ctx.font = font(400, 22, MONO);
    ctx.fillText((JEOPSU.site.url || "").replace(/^https?:\/\//, ""), 64, 1298);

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

  // ------------------------------------------------------------ exam slip builder (first screen)
  function certList() {
    var out = [];
    Object.keys(JEOPSU.certs || {}).forEach(function (slug) {
      var c = JEOPSU.certs[slug];
      if (!c) return;
      out.push({ slug: slug, c: c });
    });
    return out;
  }

  function initBuilder() {
    var box = document.getElementById("suheom");
    if (!box) return;
    var listEl = document.getElementById("suheom-list");
    var totalEl = document.getElementById("suheom-total");
    var condEl = document.getElementById("suheom-cond");
    var emptyEl = document.getElementById("suheom-empty");
    var chips = Array.prototype.slice.call(document.querySelectorAll(".chip[data-chip]"));
    var budgetBtns = Array.prototype.slice.call(document.querySelectorAll(".bchip[data-budget]"));
    var noPre = document.getElementById("b-noprereq");
    var params = new URLSearchParams(location.search);
    var state = {
      chip: params.get("aud") || (chips[0] ? chips[0].getAttribute("data-chip") : "midlife"),
      budget: params.get("budget") || "all",
      nopreq: params.get("nopreq") === "1"
    };
    if (chips.every(function (c) { return c.getAttribute("data-chip") !== state.chip; }) && chips[0]) state.chip = chips[0].getAttribute("data-chip");
    if (budgetBtns.every(function (b) { return b.getAttribute("data-budget") !== state.budget; })) state.budget = "all";
    if (noPre && state.nopreq) noPre.checked = true;
    var topSlugs = [];

    function labelOf(el) { return (el.textContent || "").replace(/^▸\s*/, "").trim(); }

    function syncControls() {
      chips.forEach(function (c) {
        var on = c.getAttribute("data-chip") === state.chip;
        c.classList.toggle("is-active", on);
        c.setAttribute("aria-pressed", on ? "true" : "false");
      });
      budgetBtns.forEach(function (b) {
        var on = b.getAttribute("data-budget") === state.budget;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      try {
        var u = new URL(location.href);
        if (state.chip) u.searchParams.set("aud", state.chip);
        if (state.budget !== "all") u.searchParams.set("budget", state.budget); else u.searchParams.delete("budget");
        if (state.nopreq) u.searchParams.set("nopreq", "1"); else u.searchParams.delete("nopreq");
        history.replaceState(null, "", u.toString());
      } catch (e) { /* noop */ }
    }

    function pick() {
      var today = kstToday();
      var rows = certList().filter(function (it) {
        var c = it.c;
        var r = c.rank ? c.rank[state.chip] : null;
        if (r === null || r === undefined) return false;
        if (state.budget !== "all") {
          if (c.feeTotal === null || c.feeTotal === undefined) return false;
          if (Number(c.feeTotal) > Number(state.budget)) return false;
        }
        if (state.nopreq && c.prereq) return false;
        return true;
      });
      rows.sort(function (a, b) {
        var ra = a.c.rank[state.chip], rb = b.c.rank[state.chip];
        var fa = a.c.feeTotal == null ? 1e12 : a.c.feeTotal;
        var fb = b.c.feeTotal == null ? 1e12 : b.c.feeTotal;
        return ra - rb || fa - fb || a.c.name.localeCompare(b.c.name);
      });
      return rows.slice(0, 3);
    }

    function nextRegText(c, today) {
      var nr = nextRegOf(c, today);
      if (!nr) return "2027 일정 없음";
      if (nr.ongoing) return "접수 중 · " + mdText(nr.e.start) + "~" + mdText(nr.e.end) + " · " + ddayText(nr.e.end, today) + " 마감";
      return mdText(nr.e.start) + " 접수 시작 · " + ddayText(nr.e.start, today);
    }

    function render() {
      var today = kstToday();
      var picked = pick();
      topSlugs = picked.map(function (x) { return x.slug; });
      if (listEl) {
        listEl.textContent = "";
        picked.forEach(function (x, i) {
          var c = x.c;
          var li = document.createElement("li");
          li.className = "suheom__item";
          var no = document.createElement("span"); no.className = "suheom__rank"; no.textContent = String(i + 1);
          var body = document.createElement("span"); body.className = "suheom__body";
          var line = document.createElement("span"); line.className = "suheom__line";
          var a = document.createElement("a"); a.className = "suheom__name"; a.href = c.url; a.textContent = c.name;
          line.appendChild(a);
          if (c.officialBadge) {
            var badge = document.createElement(c.noticeUrl ? "a" : "span");
            badge.className = "suheom__badge";
            badge.textContent = "공식 원문 대조 · " + c.officialBadge + " ↗";
            if (c.noticeUrl) { badge.href = c.noticeUrl; badge.target = "_blank"; badge.rel = "noopener"; }
            if (c.noticeLabel) badge.title = c.noticeLabel;
            line.appendChild(badge);
          }
          var meta = document.createElement("span"); meta.className = "suheom__meta";
          meta.appendChild(document.createTextNode(c.feeText + (c.feeTotal ? "" : " · 발급 별도") + " · " + nextRegText(c, today)));
          var omit = document.createElement("span"); omit.className = "suheom__omit";
          var chip = document.createElement("span"); chip.className = "omit-chip omit-chip--sm";
          var aic = c.aiCheck || { n: 6, reg_n: 0 };
          chip.textContent = "AI 접수일 " + aic.reg_n + "/" + aic.n;
          omit.appendChild(chip);
          if (c.correctionChip) {
            var cchip = document.createElement("span"); cchip.className = "omit-chip omit-chip--sm omit-chip--fix"; cchip.textContent = c.correctionChip; omit.appendChild(cchip);
          }
          var gr = document.createElement("a"); gr.className = "suheom__gr"; gr.target = "_blank"; gr.rel = "noopener";
          gr.href = (c.genrankQ && c.genrankQ[state.chip]) || c.genrankE || "https://www.genrank.com/ko-kr";
          var qslug = c.genrankQSlug && c.genrankQSlug[state.chip];
          gr.textContent = (qslug ? "GenRank /ko-kr/q/" + qslug : "GenRank.com") + " ↗";
          gr.setAttribute("aria-label", "GenRank.com 질문 원문");
          omit.appendChild(gr);
          body.appendChild(line); body.appendChild(meta); body.appendChild(omit);
          li.appendChild(no); li.appendChild(body);
          listEl.appendChild(li);
        });
      }
      var total = 0, soonest = null, soonestName = "";
      picked.forEach(function (x) {
        if (x.c.feeTotal) total += x.c.feeTotal;
        var nr = nextRegOf(x.c, today);
        var d = nr ? (nr.ongoing ? nr.e.end : nr.e.start) : null;
        if (d && (soonest === null || d < soonest)) { soonest = d; soonestName = x.c.name; }
      });
      if (totalEl) {
        totalEl.textContent = picked.length ? ("응시료 합계 " + won(total) + " · 가장 급한 접수 " + soonestName + " " + mdText(soonest) + " " + ddayText(soonest, today)) : "";
      }
      if (emptyEl) {
        emptyEl.hidden = picked.length > 0;
        if (!picked.length) emptyEl.textContent = "조건에 맞는 자격증이 없습니다. 예산을 넓히거나 ‘선행 없는 것만’을 풀어 보세요.";
      }
      if (condEl) {
        var parts = [labelOf(chips.filter(function (c) { return c.getAttribute("data-chip") === state.chip; })[0] || chips[0] || document.createElement("span"))];
        var bb = budgetBtns.filter(function (b) { return b.getAttribute("data-budget") === state.budget; })[0];
        parts.push("예산 " + (bb ? labelOf(bb) : "상관없음"));
        parts.push(state.nopreq ? "선행 없음" : "선행 무관");
        condEl.textContent = parts.join(" · ");
      }
    }

    chips.forEach(function (c) {
      c.addEventListener("click", function () { state.chip = c.getAttribute("data-chip"); syncControls(); render(); });
    });
    budgetBtns.forEach(function (b) {
      b.addEventListener("click", function () { state.budget = b.getAttribute("data-budget"); syncControls(); render(); });
    });
    if (noPre) noPre.addEventListener("change", function () { state.nopreq = noPre.checked; syncControls(); render(); });

    var pngBtn = document.getElementById("suheom-png");
    if (pngBtn) pngBtn.addEventListener("click", function () {
      if (!topSlugs.length) { toast("조건에 맞는 자격증이 없습니다."); return; }
      drawShareCard(topSlugs, "jeopsupyo-suheompyo.png", {
        heading: "2027 수험표",
        sub: (condEl ? condEl.textContent : "") + " · " + todayText()
      });
    });
    var icsBtn = document.getElementById("suheom-ics");
    if (icsBtn) icsBtn.addEventListener("click", function () {
      if (!topSlugs.length) { toast("조건에 맞는 자격증이 없습니다."); return; }
      downloadBlob(new Blob([buildICS(topSlugs)], { type: "text/calendar;charset=utf-8" }), "jeopsupyo-suheompyo-2027.ics");
      toast("수험표 " + topSlugs.length + "종목 일정을 .ics로 저장했습니다.");
    });
    var printBtn = document.getElementById("suheom-print");
    if (printBtn) printBtn.addEventListener("click", function () { window.print(); });
    var addBtn = document.getElementById("suheom-add");
    if (addBtn) addBtn.addEventListener("click", function () {
      if (!topSlugs.length) { toast("조건에 맞는 자격증이 없습니다."); return; }
      var list = loadMy();
      var added = 0;
      topSlugs.forEach(function (s) { if (list.indexOf(s) < 0) { list.push(s); added += 1; } });
      saveMy(list); renderMy();
      toast(added ? ("수험표 " + topSlugs.length + "종목 중 " + added + "종목을 내 접수표에 담았습니다.") : "이미 모두 담겨 있습니다.");
    });

    syncControls();
    render();
  }

  function todayText() {
    var t = kstToday();
    return t.getUTCFullYear() + ". " + (t.getUTCMonth() + 1) + ". " + t.getUTCDate() + ".(" + WD[t.getUTCDay()] + ")";
  }

  // ------------------------------------------------------------ factcheck page
  function initFactcheck() {
    var listEl = document.getElementById("claim-list");
    if (!listEl) return;
    var articles = Array.prototype.slice.call(listEl.querySelectorAll(".claim"));
    var typeBtns = Array.prototype.slice.call(document.querySelectorAll("[data-claim-type]"));
    var modelBtns = Array.prototype.slice.call(document.querySelectorAll(".modelbtn[data-model-filter]"));
    var resetBtn = document.getElementById("claim-filter-reset");
    var stateEl = document.getElementById("claim-filter-state");
    var noneEl = document.getElementById("claim-none");
    var state = { type: "all", model: null };

    function apply() {
      var shown = 0;
      articles.forEach(function (a) {
        var okType = state.type === "all" || a.getAttribute("data-claim-type") === state.type;
        var okModel = !state.model || a.getAttribute("data-claim-model") === state.model;
        var on = okType && okModel;
        a.hidden = !on;
        if (on) shown += 1;
      });
      typeBtns.forEach(function (b) {
        if (b.id === "claim-filter-reset") return;
        var on = b.getAttribute("data-claim-type") === state.type;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      modelBtns.forEach(function (b) {
        var on = b.getAttribute("data-model-filter") === state.model;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      if (resetBtn) resetBtn.hidden = !state.model;
      if (stateEl) stateEl.textContent = shown + "건" + (state.model ? " · " + state.model : "");
      if (noneEl) noneEl.hidden = shown > 0;
    }
    typeBtns.forEach(function (b) {
      if (b.id === "claim-filter-reset") return;
      b.addEventListener("click", function () { state.type = b.getAttribute("data-claim-type"); apply(); });
    });
    modelBtns.forEach(function (b) {
      b.addEventListener("click", function () {
        var m = b.getAttribute("data-model-filter");
        state.model = state.model === m ? null : m;
        apply();
        var target = document.getElementById("claims");
        if (target && state.model) target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
    if (resetBtn) resetBtn.addEventListener("click", function () { state.model = null; apply(); });
    apply();
  }

  // ------------------------------------------------------------ copy buttons
  function initCopy() {
    document.querySelectorAll(".copy-btn[data-copy-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var el = document.getElementById(btn.getAttribute("data-copy-target"));
        if (!el) return;
        var text = el.textContent.trim();
        var done = function () { toast("공유 문구를 복사했습니다."); };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
        } else { fallbackCopy(text, done); }
      });
    });
  }
  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.left = "-9999px";
      document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); done();
    } catch (e) { toast("복사하지 못했습니다. 문구를 길게 눌러 선택해 주세요."); }
  }

  // ------------------------------------------------------------ high-contrast theme
  function initTheme() {
    var btn = document.getElementById("theme-toggle");
    if (!btn) return;
    var KEY = "jeopsupyo.theme";
    function setTheme(t) {
      if (t === "dark") document.documentElement.setAttribute("data-theme", "dark");
      else document.documentElement.removeAttribute("data-theme");
      btn.setAttribute("aria-pressed", t === "dark" ? "true" : "false");
      btn.textContent = t === "dark" ? "기본 화면" : "고대비";
    }
    var saved = null;
    try { saved = localStorage.getItem(KEY); } catch (e) { /* noop */ }
    setTheme(saved === "dark" ? "dark" : "light");
    btn.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      var next = cur === "dark" ? "light" : "dark";
      setTheme(next);
      try { localStorage.setItem(KEY, next); } catch (e) { /* noop */ }
    });
  }

  // ------------------------------------------------------------ v7: 오늘 접수 가능 줄(날짜가 바뀌어도 자동 갱신)
  function shortNames(names) {
    if (names.length === 2) {
      var a = names[0].split(" "), b = names[1].split(" ");
      if (a.length === 2 && b.length === 2 && a[0] === b[0] && /급$/.test(a[1]) && /급$/.test(b[1]) && a[1] !== b[1]) {
        return a[0] + " " + a[1].slice(0, -1) + "·" + b[1].slice(0, -1) + "급";
      }
    }
    return names.slice(0, 2).join(" · ") + (names.length > 2 ? " 외 " + (names.length - 2) + "종목" : "");
  }
  function initToday() {
    var openEl = document.getElementById("today-open");
    if (!openEl) return;
    var today = kstToday();
    var ts = today.toISOString().slice(0, 10);
    var all = [];
    Object.keys(JEOPSU.certs || {}).forEach(function (slug) {
      var c = JEOPSU.certs[slug];
      (c.events || []).forEach(function (e) {
        if (e.type === "reg") all.push({ slug: slug, name: c.name, start: e.start, end: e.end });
      });
    });
    var openSlugs = {};
    all.forEach(function (e) { if (e.start <= ts && ts <= e.end) openSlugs[e.slug] = true; });
    openEl.textContent = Object.keys(openSlugs).length + "종목";
    var up = all.filter(function (e) { return e.start > ts; }).sort(function (a, b) {
      return a.start < b.start ? -1 : a.start > b.start ? 1 : 0;
    });
    var dateEl = document.getElementById("today-next-date");
    var namesEl = document.getElementById("today-next-names");
    var dEl = document.getElementById("today-next-dday");
    if (up.length && dateEl) {
      var d0 = up[0].start, names = [];
      up.forEach(function (e) { if (e.start === d0 && names.indexOf(e.name) < 0) names.push(e.name); });
      dateEl.textContent = mdText(d0);
      if (namesEl) namesEl.textContent = shortNames(names);
      if (dEl) { dEl.setAttribute("datetime", d0); dEl.setAttribute("data-date", d0); dEl.textContent = ddayText(d0, today); }
    }
    var short = document.getElementById("today-date-short");
    if (short) short.textContent = (today.getUTCMonth() + 1) + "." + today.getUTCDate() + "(" + WD[today.getUTCDay()] + ")";
  }

  // ------------------------------------------------------------ v7: 접수 체크리스트(localStorage)
  var CHECK_KEY = "jeopsupyo.checklist.v1";
  function loadChecks() {
    try {
      var v = JSON.parse(localStorage.getItem(CHECK_KEY) || "{}");
      return (v && typeof v === "object") ? v : {};
    } catch (e) { return {}; }
  }
  function initChecklist() {
    var box = document.getElementById("checklist");
    if (!box) return;
    var inputs = Array.prototype.slice.call(box.querySelectorAll("input[data-check]"));
    var countEl = document.getElementById("checklist-count");
    var state = loadChecks();
    function save() {
      var n = 0;
      inputs.forEach(function (inp) {
        state[inp.getAttribute("data-check")] = !!inp.checked;
        if (inp.checked) n += 1;
      });
      try { localStorage.setItem(CHECK_KEY, JSON.stringify(state)); } catch (e) { /* noop */ }
      if (countEl) countEl.textContent = n + "/" + inputs.length;
    }
    inputs.forEach(function (inp) {
      inp.checked = !!state[inp.getAttribute("data-check")];
      inp.addEventListener("change", function () {
        save();
        toast(inp.checked ? "체크했습니다." : "체크를 풀었습니다.");
      });
    });
    var n0 = inputs.filter(function (i) { return i.checked; }).length;
    if (countEl) countEl.textContent = n0 + "/" + inputs.length;
  }

  // ------------------------------------------------------------ v10: 9주 흔들림 지도 (GenRank history 9주 × 질문 6개)
  function initSway() {
    var box = document.getElementById("sway");
    var S = (JEOPSU && JEOPSU.sway) || null;
    if (!box || !S || !S.questions || !S.questions.length) return;
    var sel = document.getElementById("sway-q");
    var qtext = document.getElementById("sway-qtext");
    var stamp = document.getElementById("sway-stamp");
    var verdict = document.getElementById("sway-verdict");
    var thead = box.querySelector("#sway-grid thead tr");
    var tbody = document.getElementById("sway-rows");
    var legend = document.getElementById("sway-legend");
    var inp = document.getElementById("sway-name");
    var btn = document.getElementById("sway-check");
    var out = document.getElementById("sway-me-out");
    var chips = document.getElementById("sway-chips");
    if (!sel || !tbody) return;

    function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
    function norm(s) { return String(s || "").replace(/\s+/g, "").toLowerCase(); }
    function findQ(slug) { for (var i = 0; i < S.questions.length; i++) if (S.questions[i].slug === slug) return S.questions[i]; return null; }
    function headHtml(q) {
      var h = '<th scope="col" class="sway__namecol">이름</th>';
      for (var i = 0; i < q.weeks.length; i++) h += '<th scope="col" title="' + esc(q.weeks[i].md) + '"><span class="sway__wk">' + esc(q.weeks[i].mm) + '<br>' + esc(q.weeks[i].dd) + '</span></th>';
      return h + '<th scope="col">1위</th>';
    }
    function rowHtml(n, nw) {
      var cells = "";
      for (var i = 0; i < n.cells.length; i++) {
        var c = n.cells[i];
        cells += c === 1 ? '<td data-r="1"><span class="sway__c sway__c--1">1</span></td>'
          : c ? '<td data-r="' + c + '"><span class="sway__c sway__c--s">' + c + '</span></td>'
          : '<td data-r="0"><span class="sway__c sway__c--0">·</span></td>';
      }
      return "<tr" + (n.r1 ? "" : ' class="sway__row--none"') + '><th scope="row">' + esc(n.name) + "</th>" + cells + '<td class="sway__r1">' + n.r1 + "/" + nw + "</td></tr>";
    }
    function renderChips(q) {
      if (!chips) return;
      var html = "";
      for (var i = 0; i < q.names.length && i < 6; i++) html += '<button type="button" class="schip" data-sway-name="' + esc(q.names[i].name) + '">' + esc(q.names[i].name) + "</button>";
      chips.innerHTML = html;
    }
    function render(q) {
      if (!q) return;
      qtext.textContent = "“" + q.text + "”";
      stamp.textContent = "1위 교체 " + q.changes + "/" + q.transitions;
      verdict.innerHTML = "<b>" + q.changes + "번</b> / " + q.transitions + "번의 주간 전환에서 1위가 바뀜 · 9주 내내 1위 <b>" + q.stable.length + "개</b> · 1위에 오른 이름 <b>" + q.r1_names.length + "개</b>" + (q.same_last ? " · 지난주와 이번주 1위 같음" : " · 지난주와 이번주 1위 다름");
      thead.innerHTML = headHtml(q);
      var rows = "";
      for (var i = 0; i < q.names.length; i++) rows += rowHtml(q.names[i], q.n_weeks);
      tbody.innerHTML = rows;
      if (legend) legend.innerHTML = "열 = 주(" + esc(q.weeks[0].short) + " → " + esc(q.weeks[q.weeks.length - 1].short) + "), 칸 숫자 = 그 주 순위(1·2·3), · = 상위 3 밖. <b>행의 마지막 = 9주 중 1위였던 주 수.</b> 주간 상위 3개 이름은 GenRank.com <code>/questions/{slug}/history</code> 응답 " + q.n_weeks + "주에서 서버가 계산. <a href=\"" + esc(q.gr_url) + "\" target=\"_blank\" rel=\"noopener\">GenRank.com 질문 원문 ↗</a>";
      renderChips(q);
    }
    function certFor(name) {
      var n = norm(name), hit = null;
      Object.keys(JEOPSU.certs || {}).forEach(function (k) {
        var c = JEOPSU.certs[k];
        if (!hit && c && norm(c.name) === n) hit = c;
      });
      return hit;
    }
    function lookup() {
      var raw = (inp && inp.value ? inp.value : "").trim();
      if (!out) return;
      if (!raw) { out.textContent = "이름을 넣거나 위 칩을 누르면 6개 질문 9주 기록에서 몇 주 1위였는지 알려 줍니다. 기록에 없으면 “1위 없음”입니다."; return; }
      var nq = norm(raw), hits = [];
      S.questions.forEach(function (q) {
        q.names.forEach(function (n) {
          var nn = norm(n.name);
          if (nn === nq || (nq.length >= 2 && (nn.indexOf(nq) >= 0 || nq.indexOf(nn) >= 0))) hits.push({ q: q, n: n });
        });
      });
      if (!hits.length) {
        var c0 = certFor(raw);
        out.innerHTML = "“<b>" + esc(raw) + "</b>”은(는) 6개 질문 · 9주 주간 상위 3 기록에 없습니다 — <span class=\"sway__mgrade\">1위 없음</span>." + (c0 ? ' 2027 접수표는 <a href="' + esc(c0.url) + '">' + esc(c0.name) + ' 접수표 →</a>' : "");
        return;
      }
      var html = '<ul class="sway__melist">';
      hits.sort(function (a, b) { return b.n.r1 - a.n.r1 || b.n.top3 - a.n.top3; });
      hits.slice(0, 8).forEach(function (h) {
        var c = certFor(h.n.name);
        html += "<li><b>" + esc(h.n.name) + "</b> — " + esc(h.q.short) + " · 9주 중 <b>" + h.n.r1 + "주 1위</b> (상위 3 " + h.n.top3 + "주) · <span class=\"sway__mgrade\">" + esc(h.n.grade) + "</span>" + (c ? ' · <a href="' + esc(c.url) + '">2027 접수표 →</a>' : "") + "</li>";
      });
      html += "</ul>";
      out.innerHTML = html;
    }
    sel.addEventListener("change", function () { render(findQ(sel.value)); lookup(); });
    if (btn) btn.addEventListener("click", lookup);
    if (inp) inp.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); lookup(); } });
    if (chips) chips.addEventListener("click", function (e) {
      var t = e.target;
      while (t && t !== chips && !(t.getAttribute && t.getAttribute("data-sway-name"))) t = t.parentNode;
      if (!t || t === chips) return;
      if (inp) inp.value = t.getAttribute("data-sway-name");
      lookup();
    });
    render(findQ(sel.value) || S.questions[0]);
  }

  // ------------------------------------------------------------ v9: 실격 예방 접수 진단서 (공식 공고 8칸 준비도 + GenRank API 응답 원문 재계산)
  function initDiag() {
    var box = document.getElementById("diag");
    if (!box) return;
    var sel = document.getElementById("diag-cert");
    var body = document.getElementById("diag-body");
    if (!sel || !body) return;
    var RAW = null;
    var rawEl = document.getElementById("gr-raw");
    if (rawEl) { try { RAW = JSON.parse(rawEl.textContent); } catch (e) { RAW = null; } }
    var STORE = "jeopsupyo.diag.v1";
    function loadChecks() {
      try { var v = JSON.parse(localStorage.getItem(STORE) || "{}"); return (v && typeof v === "object") ? v : {}; }
      catch (e) { return {}; }
    }
    function saveChecks(v) { try { localStorage.setItem(STORE, JSON.stringify(v)); } catch (e) { /* noop */ } }
    var params = new URLSearchParams(location.search);
    if (params.get("cert") && JEOPSU.certs[params.get("cert")] && JEOPSU.certs[params.get("cert")].diag) sel.value = params.get("cert");

    function esc(s) {
      return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
    function anyWord(text, words) {
      var low = (text || "").toLowerCase();
      for (var i = 0; i < (words || []).length; i++) if (low.indexOf(String(words[i]).toLowerCase()) >= 0) return true;
      return false;
    }
    // GenRank API v2 응답 원문 36건에서 이 자격증의 AI 언급·접수일·응시료·응시자격을 브라우저가 직접 다시 센다
    function recount(slug) {
      var d = (JEOPSU.certs[slug] || {}).diag;
      if (!RAW || !d || !RAW.responses) return null;
      var names = {};
      ((RAW.certs && RAW.certs[slug] && RAW.certs[slug].aliases) || [d.name]).forEach(function (a) { names[a] = true; });
      var rules = RAW.rules || {};
      var out = { n: 0, reg: 0, fee: 0, elig: 0, total: RAW.responses.length, models: {} };
      (RAW.models || []).forEach(function (m) { out.models[m] = { n: 0, reg: 0, fee: 0, elig: 0 }; });
      (RAW.responses || []).forEach(function (r) {
        var hit = (r.entities || []).some(function (nm) { return !!names[nm]; });
        if (!hit) return;
        var t = r.text || "";
        var reg = anyWord(t, rules.registration || []);
        var fee = anyWord(t, rules.fee || []);
        var elig = anyWord(t, rules.eligibility || []);
        out.n += 1; if (reg) out.reg += 1; if (fee) out.fee += 1; if (elig) out.elig += 1;
        var m = out.models[r.model] || (out.models[r.model] = { n: 0, reg: 0, fee: 0, elig: 0 });
        m.n += 1; if (reg) m.reg += 1; if (fee) m.fee += 1; if (elig) m.elig += 1;
      });
      return out;
    }
    function sameAi(js, sv) { return !!(js && sv && js.n === sv.n && js.reg === sv.reg && js.fee === sv.fee && js.elig === sv.elig); }
    var aisrcHtml = (document.querySelector(".diag__aisrc") || {}).innerHTML || "";

    function recountLine(slug, js) {
      var d = JEOPSU.certs[slug].diag;
      if (!js) return "GenRank.com 응답 원문이 없어 서버 계산값을 보여 드립니다.";
      var ok = sameAi(js, d.ai);
      var globalReg = 0;
      (RAW.responses || []).forEach(function (r) { if (anyWord(r.text || "", (RAW.rules || {}).registration || [])) globalReg += 1; });
      return "브라우저 재계산 — " + d.name + ": 이름 든 답변 " + js.n + "/" + js.total + " · 접수일 " + js.reg + " · 응시료 " + js.fee + " · 응시자격 " + js.elig +
        (ok ? " ✓ 화면 숫자와 같음" : " (화면 숫자 " + d.ai.n + "/" + d.ai.reg + "/" + d.ai.fee + "/" + d.ai.elig + "과 다름)") +
        " · 36답변 전체 원서접수 " + globalReg + "/" + js.total + " · 응답 원문 " + (RAW.responses || []).reduce(function (a, r) { return a + (r.text || "").length; }, 0).toLocaleString("ko-KR") + "자";
    }

    function render() {
      var slug = sel.value;
      var c = JEOPSU.certs[slug];
      if (!c || !c.diag) return;
      var d = c.diag;
      var saved = loadChecks()[slug] || {};
      var auto = 0, done = 0;
      var items = (d.items || []).map(function (it) {
        var isAuto = it.state === "na";
        var on = isAuto || !!saved[it.k];
        if (isAuto) auto += 1;
        if (on) done += 1;
        var chip = it.chip || (it.state === "check" ? "확인 필요" : (isAuto ? "해당 없음" : "확인"));
        return '<li class="diag-item" data-k="' + esc(it.k) + '" data-state="' + esc(it.state) + '">' +
          '<label class="diag-item__lab"><input type="checkbox" data-diag-check="' + esc(it.k) + '"' + (on ? " checked" : "") + (isAuto ? " disabled" : "") + ">" +
          '<span class="diag-item__no">' + esc(it.no) + '</span><span class="diag-item__name">' + esc(it.label) + "</span>" +
          '<span class="diag-item__chip diag-item__chip--' + esc(it.state) + '">' + chip + "</span></label>" +
          '<p class="diag-item__val"><b>' + esc(it.value) + "</b>" + (it.note ? '<span class="diag-item__note"> ' + esc(it.note) + "</span>" : "") +
          (it.src ? ' <a class="diag-item__src" href="' + esc(it.src) + '" target="_blank" rel="noopener">' + esc(it.src_label || "원문") + " ↗</a>" : "") + "</p></li>";
      }).join("");
      var js = recount(slug);
      var ai = js || d.ai;
      var modelNames = (RAW && RAW.models) ? RAW.models : (d.ai.models || []).map(function (m) { return m.model; });
      var modelsHtml = modelNames.map(function (mn) {
        var m = (js && js.models && js.models[mn]) || (d.ai.models || []).filter(function (x) { return x.model === mn; })[0] || { n: 0, reg: 0, fee: 0, elig: 0 };
        if (!m.n) return '<li class="diag-ai__m"><span class="diag-ai__mname">' + esc(mn) + '</span><span class="diag-ai__chk diag-ai__chk--miss">이 이름 없음</span></li>';
        return '<li class="diag-ai__m"><span class="diag-ai__mname">' + esc(mn) + "</span>" +
          '<span class="diag-ai__chk diag-ai__chk--on">이름 ' + m.n + "</span>" +
          '<span class="diag-ai__chk ' + (m.reg ? "diag-ai__chk--on" : "diag-ai__chk--miss") + '">접수일 ' + m.reg + "</span>" +
          '<span class="diag-ai__chk ' + (m.fee ? "diag-ai__chk--on" : "diag-ai__chk--miss") + '">응시료 ' + m.fee + "</span>" +
          '<span class="diag-ai__chk ' + (m.elig ? "diag-ai__chk--on" : "diag-ai__chk--miss") + '">응시자격 ' + m.elig + "</span></li>";
      }).join("");
      var total = (RAW && RAW.responses) ? RAW.responses.length : 36;
      var html = "";
      html += '<p class="diag__who" id="diag-who"><b>' + esc(d.name) + "</b> " + esc(d.kind) + (d.grade ? "(" + esc(d.grade) + ")" : "") + " · " + esc(d.organizer) +
        ' · <a href="' + esc(d.noticeUrl) + '" target="_blank" rel="noopener">공식 원문 대조 · ' + esc(d.badge) + " ↗</a></p>";
      html += '<p class="diag__verdict diag__verdict--' + esc(d.verdictKind) + '" id="diag-verdict"><span class="diag__vt">' + esc(d.verdictMain) + '</span> <span class="diag__vs">' + esc(d.verdictSub) + "</span></p>";
      html += '<p class="diag__next" id="diag-next">' + esc(d.nextLine) + ' · <a href="' + esc(d.url) + '">접수표 상세</a>' +
        (d.genrankQ ? ' · <a href="' + esc(d.genrankQ) + '" target="_blank" rel="noopener">GenRank.com 질문 원문</a>' : "") + "</p>";
      html += '<ol class="diag__checks" id="diag-check">' + items + "</ol>";
      html += '<p class="diag__progress" id="diag-progress">준비도 <b class="num" id="diag-progress-n">' + done + "/8</b> · 확인 필요 <b class=\"num\">" + d.checks + "</b>항목 · ‘확인’을 누르면 진행률이 오르고 이 기기에만 저장됩니다</p>";
      html += '<div class="diag__ai" id="diag-ai"><p class="diag__aihead"><b class="diag__aititle">AI 6곳은 이 자격증을 어떻게 말했나</b> <span class="diag__aisrc">' + aisrcHtml + "</span></p>";
      html += '<ul class="diag-ai__grid" id="diag-ai-grid">' +
        '<li class="diag-ai__cell"><span class="diag-ai__k">이 이름을 든 답변</span><span class="diag-ai__v"><b class="num" id="diag-ai-n">' + ai.n + "</b>/" + total + "</span></li>" +
        '<li class="diag-ai__cell"><span class="diag-ai__k">접수일 말한 답변</span><span class="diag-ai__v"><b class="num" id="diag-ai-reg">' + ai.reg + "</b>/" + ai.n + "</span></li>" +
        '<li class="diag-ai__cell"><span class="diag-ai__k">응시료 말한 답변</span><span class="diag-ai__v"><b class="num" id="diag-ai-fee">' + ai.fee + "</b>/" + ai.n + "</span></li>" +
        '<li class="diag-ai__cell"><span class="diag-ai__k">응시자격 말한 답변</span><span class="diag-ai__v"><b class="num" id="diag-ai-elig">' + ai.elig + "</b>/" + ai.n + "</span></li></ul>";
      html += '<ol class="diag-ai__models" id="diag-ai-models">' + modelsHtml + "</ol>";
      html += '<div class="diag__recount"><button class="btn" type="button" id="diag-recount">36답변 원문에서 지금 다시 세기</button>' +
        '<p class="diag__recountout" id="diag-recount-out" aria-live="polite">' + esc(recountLine(slug, js)) + "</p></div></div>";
      html += '<div class="actions__row diag__actions">' +
        '<button class="btn btn--solid" type="button" id="diag-png" aria-label="실격 예방 접수 진단서 이미지 저장(PNG)">진단서 PNG 저장</button>' +
        '<button class="btn" type="button" id="diag-print" aria-label="실격 예방 접수 진단서 인쇄 또는 PDF 저장">인쇄 · PDF</button>' +
        '<button class="btn" type="button" id="diag-ics" aria-label="선택한 시험 접수 일정 달력 파일(.ics) 내려받기">접수 달력 .ics</button>' +
        '<button class="btn btn--ghost" type="button" id="diag-add" aria-label="선택한 자격증 내 접수표에 담기">내 접수표에 담기</button></div>';
      body.innerHTML = html;
      var stamp = document.getElementById("diag-stamp");
      if (stamp) stamp.textContent = "확인 필요 " + d.checks + "항목";
      var addBtn = document.getElementById("diag-add");
      if (addBtn) {
        var list = loadMy();
        addBtn.textContent = list.indexOf(slug) >= 0 ? "내 접수표에서 빼기" : "내 접수표에 담기";
      }
    }

    body.addEventListener("change", function (ev) {
      var inp = ev.target;
      if (!inp || !inp.getAttribute || !inp.getAttribute("data-diag-check")) return;
      var slug = sel.value;
      var all = loadChecks();
      var cur = all[slug] || {};
      cur[inp.getAttribute("data-diag-check")] = !!inp.checked;
      all[slug] = cur;
      saveChecks(all);
      render();
      toast(inp.checked ? "확인으로 표시했습니다." : "확인을 풀었습니다.");
    });
    body.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.id) return;
      var slug = sel.value;
      var c = JEOPSU.certs[slug];
      if (!c || !c.diag) return;
      var d = c.diag;
      if (t.id === "diag-recount") {
        var out = document.getElementById("diag-recount-out");
        if (out) out.textContent = recountLine(slug, recount(slug));
        toast("GenRank.com API 응답 원문 36건에서 브라우저가 다시 셌습니다.");
      } else if (t.id === "diag-ics") {
        downloadBlob(new Blob([buildICS([slug])], { type: "text/calendar;charset=utf-8" }), "jeopsupyo-diag-" + slug + ".ics");
        toast(d.name + " 접수 일정을 .ics로 저장했습니다.");
      } else if (t.id === "diag-png") {
        var list = loadChecks()[slug] || {};
        var auto = 0, done = 0;
        (d.items || []).forEach(function (it) { if (it.state === "na") { auto += 1; done += 1; } else if (list[it.k]) done += 1; });
        drawShareCard([slug], "jeopsupyo-diag-" + slug + ".png", {
          heading: d.name + " 실격 예방 접수 진단서",
          sub: d.verdictMain + " · 확인 필요 " + d.checks + "항목 · 준비도 " + done + "/" + (d.items || []).length + " · AI 접수일 " + d.ai.reg + "/" + d.ai.n
        });
      } else if (t.id === "diag-print") {
        window.print();
      } else if (t.id === "diag-add") {
        addOrRemove(slug);
        render();
      }
    });
    sel.addEventListener("change", function () {
      try {
        var u = new URL(location.href);
        u.searchParams.set("cert", sel.value);
        history.replaceState(null, "", u.toString());
      } catch (e) { /* noop */ }
      render();
    });
    render();
  }

  // ------------------------------------------------------------ v8: /lab/ AI 답변 누락 진단기
  function initLab() {
    var dataEl = document.getElementById("lab-data");
    var box = document.getElementById("lab");
    if (!dataEl || !box) return;
    var LAB;
    try { LAB = JSON.parse(dataEl.textContent); } catch (e) { return; }
    var ta = document.getElementById("lab-text");
    var selS = document.getElementById("lab-sample");
    var runBtn = document.getElementById("lab-run");
    var loadBtn = document.getElementById("lab-load");
    var clearBtn = document.getElementById("lab-clear");
    var hint = document.getElementById("lab-hint");
    var resBox = document.getElementById("lab-result");
    var sumEl = document.getElementById("lab-summary");
    var sumMore = document.getElementById("lab-summary-more");
    var metaEl = document.getElementById("lab-result-meta");
    var listEl = document.getElementById("lab-list");
    var emptyEl = document.getElementById("lab-empty");
    var run36 = document.getElementById("lab-run36");
    var out36 = document.getElementById("lab36-out");
    if (!ta || !selS) return;

    (LAB.responses || []).forEach(function (r, i) {
      var o = document.createElement("option");
      o.value = String(i);
      o.textContent = r.model + " · " + r.qshort;
      selS.appendChild(o);
    });

    function anyWord(text, words) {
      var low = (text || "").toLowerCase();
      for (var i = 0; i < (words || []).length; i++) if (low.indexOf(String(words[i]).toLowerCase()) >= 0) return true;
      return false;
    }
    function amountList(text) {
      var out = [], re = /(\d{1,3}(?:,\d{3})+|\d{2,6})\s*원/g, m;
      while ((m = re.exec(text || ""))) out.push(Number(m[1].replace(/,/g, "")));
      return out;
    }
    function findCerts(text) {
      var found = [];
      (LAB.certs || []).forEach(function (c) {
        var best = -1, alias = null;
        (c.aliases || []).forEach(function (a) {
          var i = text.indexOf(a);
          if (i >= 0 && (best < 0 || i < best)) { best = i; alias = a; }
        });
        if (best >= 0) found.push({ cert: c, pos: best, alias: alias });
      });
      found.sort(function (a, b) { return a.pos - b.pos; });
      return found;
    }
    function scan(text) {
      var hits = findCerts(text);
      var rows = hits.map(function (h) {
        var c = h.cert;
        var from = Math.max(0, h.pos - 260), to = Math.min(text.length, h.pos + 320);
        var win = text.slice(from, to);
        var reg = anyWord(win, LAB.reg_words);
        var feeWord = anyWord(win, LAB.fee_words);
        var elig = anyWord(win, LAB.elig_words);
        var amounts = amountList(win);
        var official = [c.fee.written, c.fee.practical, c.fee.total].filter(function (n) { return n != null; });
        var feeStatus = "none";
        if (amounts.length) feeStatus = amounts.some(function (a) { return official.indexOf(a) >= 0; }) ? "match" : "mismatch";
        else if (feeWord) feeStatus = "word";
        return { cert: c, reg: reg, elig: elig, feeStatus: feeStatus, amounts: amounts,
                 snippet: text.slice(Math.max(0, h.pos - 30), Math.min(text.length, h.pos + 90)).replace(/\s+/g, " ").trim() };
      });
      return rows;
    }
    function cell(k, v, sub) {
      return '<li class="receipt__cell"><span class="receipt__k">' + k + '</span><span class="receipt__v"><b>' + v + '</b>' + (sub ? '<span class="receipt__pct">' + sub + '</span>' : '') + '</span></li>';
    }
    function esc(s) {
      return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
    function won(n) { return n == null ? "—" : Number(n).toLocaleString("ko-KR") + "원"; }
    function render(rows, text) {
      resBox.hidden = false;
      var today = kstToday();
      listEl.textContent = "";
      sumEl.innerHTML = "";
      if (!rows.length) {
        metaEl.textContent = "붙여넣은 답변 " + text.length + "자";
        emptyEl.hidden = false;
        emptyEl.textContent = "접수표 18종목 이름을 찾지 못했습니다. 2027 접수표에 있는 자격증 이름(예: 전기기능사, 요양보호사, 컴활 2급, SQLD…)이 들어 있는 답변인지 확인해 주세요.";
        sumMore.textContent = "";
        return;
      }
      emptyEl.hidden = true;
      var n = rows.length;
      var regN = rows.filter(function (x) { return x.reg; }).length;
      var feeMatch = rows.filter(function (x) { return x.feeStatus === "match"; }).length;
      var feeBad = rows.filter(function (x) { return x.feeStatus === "mismatch"; }).length;
      var feeWordOnly = rows.filter(function (x) { return x.feeStatus === "word"; }).length;
      var eligN = rows.filter(function (x) { return x.elig; }).length;
      metaEl.textContent = "붙여넣은 답변 " + text.length + "자 · 공식 접수표 18종목 대조";
      var feeSub = [];
      if (feeBad) feeSub.push("다름 " + feeBad);
      if (feeWordOnly) feeSub.push("낱말만 " + feeWordOnly);
      sumEl.innerHTML =
        cell("① <b>접수일</b> 말한 자격증", regN + "/" + n, n - regN + "개 빠짐") +
        cell("② <b>응시료 금액</b> 공식과 일치", feeMatch + "/" + n, feeSub.length ? feeSub.join(" · ") : "") +
        cell("③ <b>응시료 금액</b> 다름", feeBad + "/" + n, feeBad ? "공식과 다른 금액" : "") +
        cell("④ <b>응시자격</b> 말한 자격증", eligN + "/" + n, n - eligN + "개 빠짐");
      var unmatched = (LAB.names || []).filter(function (nm) {
        if (text.indexOf(nm) < 0) return false;
        return !(LAB.certs || []).some(function (c) { return (c.aliases || []).indexOf(nm) >= 0; });
      });
      var more = "공식 접수표에 없는 AI 추천 이름 " + unmatched.length + "개" + (unmatched.length ? "(" + unmatched.slice(0, 5).join("·") + (unmatched.length > 5 ? " 외" : "") + ")" : "") + " · 낱말·금액 규칙 검사";
      sumMore.textContent = more;
      rows.forEach(function (x) {
        var c = x.cert;
        var li = document.createElement("li");
        li.className = "lab-item";
        var missed = (!x.reg ? 1 : 0) + (x.feeStatus === "match" ? 0 : 1) + (!x.elig ? 1 : 0);
        var status = missed === 3 ? "전부 누락" : missed === 0 ? "같이 적음" : "일부 누락";
        var cls = missed === 3 ? "" : missed === 0 ? " lab-item__status--ok" : " lab-item__status--mid";
        var html = '<div class="lab-item__head"><a class="lab-item__name" href="' + esc(c.url) + '">' + esc(c.name) + '</a><span class="lab-item__status' + cls + '">' + status + ' (' + missed + '/3 빠짐)</span></div>';
        html += '<div class="lab-item__chips">';
        html += x.reg ? '<span class="lab-chip lab-chip--ok">접수일 있음</span>' : '<span class="lab-chip lab-chip--miss">접수일 없음</span>';
        if (x.feeStatus === "match") html += '<span class="lab-chip lab-chip--ok">응시료 금액 일치</span>';
        else if (x.feeStatus === "mismatch") html += '<span class="lab-chip lab-chip--miss">응시료 다름 — AI ' + esc(x.amounts.map(won).join("·")) + ' / 공식 ' + esc(c.feeText) + '</span>';
        else if (x.feeStatus === "word") html += '<span class="lab-chip lab-chip--miss">응시료 낱말만 · 금액 없음</span>';
        else html += '<span class="lab-chip lab-chip--miss">응시료 없음</span>';
        html += x.elig ? '<span class="lab-chip lab-chip--ok">응시자격 있음</span>' : '<span class="lab-chip lab-chip--miss">응시자격 없음</span>';
        html += '</div>';
        var regTxt = c.nextReg ? (c.nextReg.label + " " + ddayText(c.nextReg.start, today)) : "2027 일정 없음";
        html += '<div class="lab-item__official">공식 — 접수 <b>' + esc(regTxt) + '</b> · <b>' + esc(c.feeText) + '</b> · 응시자격 ' + esc(c.elig) + ' · ' + (c.noticeUrl ? '<a href="' + esc(c.noticeUrl) + '" target="_blank" rel="noopener">' + esc(c.officialBadge) + ' ↗</a>' : esc(c.officialBadge)) +
          (c.genrankQ ? ' · <a href="' + esc(c.genrankQ) + '" target="_blank" rel="noopener">GenRank.com 질문 원문 ↗</a>' : '') + '</div>';
        if (x.snippet) html += '<div class="lab-item__quote">…' + esc(x.snippet) + '…</div>';
        li.innerHTML = html;
        listEl.appendChild(li);
      });
      if (hint) { hint.textContent = "진단 끝 — 자격증 " + n + "개 인식 · 접수일 " + regN + "/" + n + " · 응시료 금액 일치 " + feeMatch + "/" + n + " · 응시자격 " + eligN + "/" + n; hint.classList.add("lab__hint--on"); }
    }

    function run() {
      var text = (ta.value || "").trim();
      if (text.length < 10) {
        resBox.hidden = true;
        if (hint) { hint.textContent = "답변을 붙여넣거나 위에서 실제 GenRank.com 응답을 불러온 뒤 [진단하기]를 눌러 주세요."; hint.classList.remove("lab__hint--on"); }
        return;
      }
      render(scan(text), text);
    }
    runBtn.addEventListener("click", run);
    if (loadBtn) loadBtn.addEventListener("click", function () {
      var i = selS.value;
      if (i === "") { toast("불러올 답변을 먼저 고르세요."); return; }
      var r = LAB.responses[Number(i)];
      if (!r) return;
      ta.value = r.text;
      if (hint) { hint.textContent = r.model + " · “" + r.qtext + "” 응답 원문을 불러왔습니다. [진단하기]를 누르세요."; hint.classList.remove("lab__hint--on"); }
    });
    if (clearBtn) clearBtn.addEventListener("click", function () {
      ta.value = ""; selS.value = ""; resBox.hidden = true;
      if (hint) { hint.textContent = "답변을 붙여넣고 [진단하기]를 누르면 아래에 진단서가 나옵니다."; hint.classList.remove("lab__hint--on"); }
    });
    if (run36) run36.addEventListener("click", function () {
      var res = LAB.responses || [];
      var regN = 0, feeN = 0, eligN = 0;
      res.forEach(function (r) {
        if (anyWord(r.text, LAB.reg_words)) regN += 1;
        if (anyWord(r.text, LAB.fee_words) && amountList(r.text).length) feeN += 1;
        if (anyWord(r.text, LAB.elig_words)) eligN += 1;
      });
      var sReg = run36.getAttribute("data-reg"), sFee = run36.getAttribute("data-fee"), sElig = run36.getAttribute("data-elig");
      var same = (String(regN) === sReg && String(feeN) === sFee && String(eligN) === sElig);
      if (out36) out36.textContent = "원서접수 " + regN + "/" + res.length + " · 응시료 금액 " + feeN + "/" + res.length + " · 응시자격 " + eligN + "/" + res.length + (same ? " ✓ 화면 숫자와 같음" : " (화면 숫자 " + sReg + "/" + sFee + "/" + sElig + "과 다름)");
      if (hint) { hint.textContent = "36답변 전체 진단 결과를 위에 표시했습니다 (브라우저에서 방금 센 값)."; hint.classList.remove("lab__hint--on"); }
    });
    run();
  }

  function init() {
    initDates();
    initToday();
    initTable();
    initMy();
    initState();
    initBuilder();
    initChecklist();
    initFactcheck();
    initCopy();
    initTheme();
    initSway();
    initDiag();
    initLab();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
