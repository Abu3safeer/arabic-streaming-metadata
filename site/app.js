(function () {
  "use strict";
  var app = document.getElementById("app");
  var feed = null, PNAME = {}, byKey = {};
  var PAGE = 60;

  // ---- last visit (localStorage) ----
  var LS_LAST = "asm_last_visit", LS_PREV = "asm_prev_visit";
  var prevVisit = null;
  try {
    var now = Date.now();
    var last = +localStorage.getItem(LS_LAST) || 0;
    var prev = +localStorage.getItem(LS_PREV) || 0;
    // A reload within 30 minutes keeps the same "previous visit" so the highlights don't vanish.
    if (!last) { prevVisit = null; localStorage.setItem(LS_PREV, "0"); }
    else if (now - last > 30 * 60 * 1000) { prevVisit = last; localStorage.setItem(LS_PREV, String(last)); }
    else { prevVisit = prev || null; }
    localStorage.setItem(LS_LAST, String(now));
  } catch (e) { prevVisit = null; }

  // ---- helpers ----
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function ts(s) { var t = s ? Date.parse(s) : NaN; return isNaN(t) ? 0 : t; }
  var fmtD = new Intl.DateTimeFormat("ar-SA-u-ca-gregory-nu-latn", { timeZone: "Asia/Riyadh", day: "numeric", month: "short", year: "numeric" });
  var fmtDT = new Intl.DateTimeFormat("ar-SA-u-ca-gregory-nu-latn", { timeZone: "Asia/Riyadh", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  function fdate(s) { var t = ts(s); return t ? fmtD.format(t) : ""; }
  function fdt(s) { var t = ts(s); return t ? fmtDT.format(t) + " (الرياض)" : "—"; }
  function loc(v) { if (v && typeof v === "object") return v.ar || v.en || ""; return v || ""; }
  function typeAr(t) { return t === "movie" ? "فيلم" : t === "series" ? "مسلسل" : ""; }
  function key(t) { return t.p + "/" + t.id; }
  function href(t) { return "#/t/" + encodeURIComponent(t.p) + "/" + encodeURIComponent(t.id); }
  function norm(s) {
    return String(s || "").toLowerCase().replace(/[\u064B-\u0652\u0640]/g, "")
      .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").trim();
  }
  function isNew(t) { return ts(t.added) >= ts(t.updated) - 1000 || Math.abs(ts(t.updated) - ts(t.added)) < 6 * 3600 * 1000; }
  function sinceVisit(t) { return prevVisit && Math.max(ts(t.added), ts(t.updated)) > prevVisit; }
  function safeUrl(u) { return /^https?:\/\//i.test(u || "") ? u : ""; }

  function img(src, alt) {
    src = safeUrl(src);
    if (!src) return '<div class="ph">' + esc(alt) + "</div>";
    return '<img loading="lazy" decoding="async" referrerpolicy="no-referrer" src="' + esc(src) + '" alt="' + esc(alt) + '">';
  }

  function card(t) {
    var fresh = sinceVisit(t);
    var b = [];
    if (fresh) b.push('<span class="badge fresh">جديد منذ زيارتك</span>');
    b.push(isNew(t) ? '<span class="badge new">جديد</span>' : '<span class="badge upd">محدّث</span>');
    var m = [typeAr(t.type), t.year || ""].filter(Boolean).join(" · ");
    return '<a class="card' + (fresh ? " fresh" : "") + '" href="' + href(t) + '">' +
      '<div class="poster">' + img(t.poster, t.t) + '<div class="badges">' + b.join("") + "</div>" +
      '<div class="pcode"><span class="badge">' + esc(PNAME[t.p] || t.p) + "</span></div></div>" +
      '<div class="info"><div class="t">' + esc(t.t) + '</div><div class="m">' + esc(m) + (m ? " · " : "") +
      esc(fdate(t.updated || t.added)) + "</div></div></a>";
  }

  function platformChips(sel, base, counts) {
    var h = '<button class="chip' + (!sel ? " on" : "") + '" data-p="">الكل</button>';
    feed.platforms.filter(function (p) { return p.count > 0; }).forEach(function (p) {
      h += '<button class="chip' + (sel === p.code ? " on" : "") + '" data-p="' + esc(p.code) + '">' + esc(p.name) +
        (counts ? "<small>" + p.count + "</small>" : "") + "</button>";
    });
    return '<div class="chips" data-base="' + esc(base) + '">' + h + "</div>";
  }
  function typeChips(sel) {
    return '<div class="chips types">' + [["", "الكل"], ["movie", "أفلام"], ["series", "مسلسلات"]].map(function (x) {
      return '<button class="chip' + (sel === x[0] ? " on" : "") + '" data-t="' + x[0] + '">' + x[1] + "</button>";
    }).join("") + "</div>";
  }
  function posterChips(onlyNoPoster) {
    var count = feed.titles.filter(function (t) { return !t.poster; }).length;
    return '<div class="chips posters"><button class="chip' + (onlyNoPoster ? " on" : "") +
      '" data-np="1">بدون بوستر<small>' + count + "</small></button></div>";
  }

  // ---- routing ----
  function parseHash() {
    var h = location.hash.replace(/^#/, "") || "/";
    var qi = h.indexOf("?");
    var path = qi >= 0 ? h.slice(0, qi) : h;
    var q = new URLSearchParams(qi >= 0 ? h.slice(qi + 1) : "");
    var parts = path.split("/").filter(Boolean).map(decodeURIComponent);
    return { parts: parts, q: q };
  }
  function setNav(name) {
    document.querySelectorAll(".nav a").forEach(function (a) { a.classList.toggle("active", a.dataset.nav === name); });
  }

  function renderList(kind, r) {
    var p = r.q.get("p") || "", ty = r.q.get("type") || "", s = r.q.get("q") || "";
    var n = +r.q.get("n") || PAGE;
    var onlyFresh = r.q.get("fresh") === "1";
    var onlyNoPoster = r.q.get("noposter") === "1";
    var list = feed.titles.filter(function (t) {
      if (p && t.p !== p) return false;
      if (ty && t.type !== ty) return false;
      if (onlyFresh && !sinceVisit(t)) return false;
      if (onlyNoPoster && t.poster) return false;
      if (s) { var ns = norm(s); if (norm(t.t).indexOf(ns) < 0 && norm(t.te).indexOf(ns) < 0) return false; }
      return true;
    });
    if (kind === "browse") {
      var sort = r.q.get("sort") || "recent";
      if (sort === "title") list = list.slice().sort(function (a, b) { return a.t.localeCompare(b.t, "ar"); });
      else if (sort === "year") list = list.slice().sort(function (a, b) { return (b.year || 0) - (a.year || 0); });
    }
    var base = kind === "browse" ? "#/browse" : "#/";
    function link(over) {
      var q = new URLSearchParams(r.q.toString());
      Object.keys(over).forEach(function (k) { if (over[k]) q.set(k, over[k]); else q.delete(k); });
      q.delete("n");
      var qs = q.toString();
      return base + (qs ? "?" + qs : "");
    }
    var h = "";
    var title = kind === "browse" ? "تصفح" : "الجديد";
    if (s) title = "نتائج البحث: " + s;
    h += '<div class="toolbar"><h1>' + esc(title) + '</h1><span class="muted">' + list.length + " عمل</span></div>";
    if (kind === "home" && prevVisit) {
      var freshCount = feed.titles.filter(sinceVisit).length;
      h += '<div class="banner"><b>' + (freshCount ? freshCount + " عمل أُضيف أو تحدّث منذ زيارتك الأخيرة" : "لا جديد منذ زيارتك الأخيرة") + "</b>" +
        '<span class="muted">آخر زيارة: ' + esc(fdt(new Date(prevVisit).toISOString())) + "</span>" +
        (freshCount ? (onlyFresh ? '<a class="btn" href="' + link({ fresh: "" }) + '">عرض الكل</a>' : '<a class="btn" href="' + link({ fresh: "1" }) + '">اعرضها فقط</a>') : "") +
        "</div>";
    }
    h += platformChips(p, base, true) + typeChips(ty) + posterChips(onlyNoPoster);
    if (kind === "browse") {
      var sort2 = r.q.get("sort") || "recent";
      h += '<div class="chips sorts">' + [["recent", "الأحدث"], ["title", "أبجدي"], ["year", "سنة الإنتاج"]].map(function (x) {
        return '<button class="chip' + (sort2 === x[0] ? " on" : "") + '" data-s="' + x[0] + '">' + x[1] + "</button>";
      }).join("") + "</div>";
    }
    h += list.length ? '<div class="grid">' + list.slice(0, n).map(card).join("") + "</div>" : '<p class="muted">لا توجد نتائج.</p>';
    if (list.length > n) h += '<a class="btn more" href="' + (function () { var q = new URLSearchParams(r.q.toString()); q.set("n", n + PAGE); return base + "?" + q.toString(); })() + '">عرض المزيد (' + (list.length - n) + ")</a>";
    app.innerHTML = h;
    app.querySelectorAll(".chips[data-base] .chip").forEach(function (b) {
      b.onclick = function () { location.hash = link({ p: b.dataset.p }); };
    });
    app.querySelectorAll(".types .chip").forEach(function (b) {
      b.onclick = function () { location.hash = link({ type: b.dataset.t }); };
    });
    app.querySelectorAll(".posters .chip").forEach(function (b) {
      b.onclick = function () { location.hash = link({ noposter: onlyNoPoster ? "" : "1" }); };
    });
    app.querySelectorAll(".sorts .chip").forEach(function (b) {
      b.onclick = function () { location.hash = link({ sort: b.dataset.s === "recent" ? "" : b.dataset.s }); };
    });
    setNav(kind);
  }

  function personList(arr) {
    return (arr || []).map(function (c) {
      if (typeof c === "string") return c;
      var x = c.name || "";
      if (c.character) x += " (" + c.character + ")";
      if (c.job) x += " – " + c.job;
      return x;
    }).filter(Boolean);
  }

  function renderDetail(p, id) {
    setNav("");
    var t = byKey[p + "/" + id];
    var file = t ? t.file : id + ".json";
    app.innerHTML = '<p class="muted">جارٍ التحميل…</p>';
    fetch("data/" + encodeURIComponent(p) + "/" + encodeURIComponent(file), { cache: "no-cache" })
      .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
      .then(function (d) { drawDetail(p, id, d, t); })
      .catch(function () { app.innerHTML = '<a class="back" href="#/">→ رجوع</a><p>تعذّر تحميل هذا العمل.</p>'; });
  }

  function drawDetail(p, id, d, t) {
    var title = loc(d.title) || id;
    document.title = title + " – أحدث محتوى المنصات";
    var bd = safeUrl(d.backdrop) || safeUrl(d.poster);
    var type = (t && t.type) || d.type;
    var seasons = d.seasons || [];
    var h = '<a class="back" href="#/" id="backLink">→ رجوع</a>';
    h += '<section class="hero">' + (bd ? '<div class="bd" style="background-image:url(\'' + esc(bd).replace(/'/g, "%27") + '\')"></div>' : "") +
      '<div class="in"><div class="po">' + (safeUrl(d.poster) ? '<img referrerpolicy="no-referrer" src="' + esc(d.poster) + '" alt="' + esc(title) + '">' : '<div class="poster"><div class="ph">' + esc(title) + "</div></div>") + "</div><div>" +
      "<h1>" + esc(title) + "</h1>";
    if (d.title && d.title.en && d.title.en !== title) h += '<div class="muted" dir="auto">' + esc(d.title.en) + "</div>";
    h += '<div class="meta"><span class="tag">' + esc(PNAME[p] || p) + "</span>" +
      (typeAr(type) ? '<span class="tag">' + typeAr(type) + "</span>" : "") +
      (d.year ? '<span class="tag">' + esc(d.year) + "</span>" : "") +
      (d.seasons_count || seasons.length ? '<span class="tag">' + (d.seasons_count || seasons.length) + " موسم</span>" : "") +
      (d.episodes_count ? '<span class="tag">' + d.episodes_count + " حلقة</span>" : "") +
      (d.genres || []).map(function (g) { return '<span class="tag">' + esc(g) + "</span>"; }).join("") + "</div>";
    if (t) h += '<div class="meta muted"><span>أُضيف: ' + esc(fdt(t.added)) + "</span><span>آخر تحديث: " + esc(fdt(t.updated)) + "</span></div>";
    var desc = loc(d.description);
    h += desc ? '<p class="desc" dir="auto">' + esc(desc) + "</p>" : '<p class="muted">لا يوجد وصف.</p>';
    if (d.description && d.description.en && d.description.ar && d.description.en !== d.description.ar)
      h += '<p class="desc muted" dir="auto">' + esc(d.description.en) + "</p>";
    if (safeUrl(d.url)) h += '<p><a class="btn primary" href="' + esc(d.url) + '" target="_blank" rel="noopener">فتح في ' + esc(PNAME[p] || p) + " ↗</a></p>";
    h += "</div></div></section>";

    var cast = personList(d.cast), crew = personList(d.crew);
    if (cast.length) h += "<h2>الممثلون</h2><div class=\"people\">" + cast.map(function (c) { return '<span class="tag">' + esc(c) + "</span>"; }).join("") + "</div>";
    if (crew.length) h += "<h2>طاقم العمل</h2><div class=\"people\">" + crew.map(function (c) { return '<span class="tag">' + esc(c) + "</span>"; }).join("") + "</div>";

    if (seasons.length) {
      h += "<h2>المواسم والحلقات</h2>";
      if (seasons.length > 1) h += '<div class="seasons-tabs">' + seasons.map(function (s, i) {
        return '<button class="chip' + (i === 0 ? " on" : "") + '" data-i="' + i + '">الموسم ' + esc(s.number != null ? s.number : i + 1) +
          (s.title && !/^season/i.test(s.title) ? "" : "") + " <small>" + (s.episodes || []).length + "</small></button>";
      }).join("") + "</div>";
      h += '<div id="seasonBox"></div>';
    } else if (type === "series") {
      h += '<p class="muted">لا تتوفر بيانات الحلقات لهذا العمل.</p>';
    }
    app.innerHTML = h;
    if (seasons.length) {
      var box = document.getElementById("seasonBox");
      var show = function (i) {
        var s = seasons[i], eps = s.episodes || [];
        var x = s.title ? '<p class="muted">' + esc(s.title) + "</p>" : "";
        if (!eps.length) x += '<p class="muted">لا تتوفر حلقات لهذا الموسم.</p>';
        x += '<div class="eps">' + eps.map(function (e) {
          var meta = [];
          if (e.duration_sec) meta.push(Math.round(e.duration_sec / 60) + " د");
          if (e.air_date) meta.push(e.air_date);
          var inner = '<div class="th">' + img(e.thumbnail, "") + '</div><div class="b"><div class="et" dir="auto">' +
            (e.number != null ? esc(e.number) + ". " : "") + esc(e.title || "حلقة " + (e.number || "")) + "</div>" +
            (meta.length ? '<div class="em">' + (e.air_date ? "<span>" + esc(e.air_date) + "</span>" : "") +
              (e.air_date && e.duration_sec ? "<span>·</span>" : "") +
              (e.duration_sec ? "<span>" + Math.round(e.duration_sec / 60) + " د</span>" : "") + "</div>" : "") +
            (e.description ? '<div class="ed" dir="auto">' + esc(e.description) + '</div><button type="button" class="edx" aria-expanded="false">المزيد</button>' : "") + "</div>";
          return '<div class="ep">' + inner + "</div>";
        }).join("") + "</div>";
        box.innerHTML = x;
        box.querySelectorAll(".ep").forEach(function (el) {
          var ed = el.querySelector(".ed"), btn = el.querySelector(".edx");
          if (ed && ed.scrollHeight > ed.clientHeight + 2) el.classList.add("clampable");
          el.onclick = function () {
            if (!el.classList.contains("clampable")) return;
            var open = el.classList.toggle("open");
            if (btn) { btn.textContent = open ? "أقل" : "المزيد"; btn.setAttribute("aria-expanded", open ? "true" : "false"); }
          };
        });
      };
      show(0);
      app.querySelectorAll(".seasons-tabs .chip").forEach(function (b) {
        b.onclick = function () {
          app.querySelectorAll(".seasons-tabs .chip").forEach(function (c) { c.classList.remove("on"); });
          b.classList.add("on"); show(+b.dataset.i);
        };
      });
    }
  }

  function renderStatus() {
    setNav("status");
    var label = { ok: "تعمل", error: "خطأ", empty: "بدون بيانات", not_scraped: "غير مدعومة حاليًا" };
    var rows = feed.status.slice().sort(function (a, b) {
      var o = { ok: 0, empty: 1, error: 2, not_scraped: 3 };
      return o[a.state] - o[b.state] || b.titles - a.titles;
    });
    var h = "<h1>حالة المنصات</h1><div class=\"tablewrap\"><table><thead><tr><th>المنصة</th><th>الحالة</th><th>أعمال محفوظة</th><th>في الكتالوج</th><th>جُلب</th><th>تغيّر</th><th>آخر تشغيل</th><th>ملاحظة</th></tr></thead><tbody>";
    rows.forEach(function (s) {
      h += "<tr><td>" + esc(s.name) + ' <span class="muted">' + esc(s.code) + '</span></td><td><span class="dot s-' + esc(s.state) + '"></span>' + label[s.state] +
        "</td><td>" + (s.titles || 0) + "</td><td>" + (s.catalog != null ? s.catalog : "—") + "</td><td>" + (s.fetched != null ? s.fetched : "—") +
        "</td><td>" + (s.changed != null ? s.changed : "—") + "</td><td>" + esc(s.finished_at ? fdt(s.finished_at) : "—") +
        '</td><td class="muted" dir="auto">' + esc(s.state === "ok" ? "" : (s.error || (s.state === "empty" ? "لم تُحفظ أعمال" : ""))) + "</td></tr>";
    });
    h += "</tbody></table></div>";
    app.innerHTML = h;
  }

  function route() {
    if (!feed) return;
    var r = parseHash();
    var q = document.getElementById("q");
    if (document.activeElement !== q) q.value = r.q.get("q") || "";
    window.scrollTo(0, 0);
    document.title = "أحدث محتوى المنصات";
    if (r.parts[0] === "t" && r.parts.length >= 3) return renderDetail(r.parts[1], r.parts.slice(2).join("/"));
    if (r.parts[0] === "status") return renderStatus();
    if (r.parts[0] === "browse") return renderList("browse", r);
    return renderList("home", r);
  }

  // search box
  var qEl = document.getElementById("q"), timer;
  document.getElementById("searchForm").onsubmit = function (e) { e.preventDefault(); };
  qEl.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      var r = parseHash();
      var base = r.parts[0] === "home" || !r.parts.length ? "#/" : "#/browse";
      var q = new URLSearchParams(r.parts[0] === "t" || r.parts[0] === "status" ? "" : r.q.toString());
      if (qEl.value.trim()) q.set("q", qEl.value.trim()); else q.delete("q");
      q.delete("n");
      var qs = q.toString();
      location.hash = base + (qs ? "?" + qs : "");
    }, 200);
  });

  fetch("feed.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (f) {
    feed = f;
    f.platforms.forEach(function (p) { PNAME[p.code] = p.name; });
    f.titles.forEach(function (t) { byKey[key(t)] = t; });
    document.getElementById("foot").textContent = "آخر تحديث للبيانات: " + fdt(f.generated) + " · " + f.titles.length + " عمل";
    route();
  }).catch(function () { app.innerHTML = '<p>تعذّر تحميل البيانات.</p>'; });
  window.addEventListener("hashchange", route);
})();
