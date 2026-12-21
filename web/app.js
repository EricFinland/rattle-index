(function () {
  "use strict";

  const KINDS = {
    crate: "Crate",
    "proof-lib": "Proof lib",
    binding: "Binding",
    tool: "Tool",
    editor: "Editor",
    app: "App",
    fork: "Fork",
    "learning-resource": "Learning",
  };

  const ECOS = {
    rattle: "Rattle",
    antt: "AnTT",
    both: "Rattle + AnTT",
  };

  const TIERS = {
    "end-to-end": "End-to-end",
    "with-axioms": "With axioms",
    partial: "Partial",
    "memory-safe": "Memory-safe",
    unproved: "Unproved",
    "antt-proved": "AnTT proved",
    "antt-with-axioms": "AnTT + axioms",
    "not-applicable": "N/A",
  };

  const esc = (s) =>
    String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s || "").toLowerCase().replace(/[-_./]+/g, " ");

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".copy");
    if (!b || !navigator.clipboard) return;
    const prev = b.innerHTML;
    navigator.clipboard.writeText(b.dataset.copy).then(() => {
      b.classList.add("done");
      b.textContent = "Copied";
      setTimeout(() => {
        b.classList.remove("done");
        b.innerHTML = prev;
      }, 1400);
    }, () => {});
  });

  function wireTableFilter(tableId, searchId, selects) {
    const table = document.getElementById(tableId);
    const input = document.getElementById(searchId);
    if (!table || !input) return;
    const rows = Array.from(table.querySelectorAll("tbody tr"));
    const countEl = document.getElementById(tableId + "-count");
    const apply = () => {
      const words = norm(input.value).split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const tr of rows) {
        const d = tr.dataset;
        const txt = norm(d.text);
        let ok = words.every((w) => txt.includes(w));
        for (const [selId, attr] of selects) {
          const el = document.getElementById(selId);
          if (ok && el && el.value) ok = d[attr] === el.value;
        }
        tr.hidden = !ok;
        if (ok) shown++;
      }
      if (countEl) countEl.textContent = shown === rows.length ? `${rows.length} entries` : `${shown} of ${rows.length}`;
    };
    input.addEventListener("input", apply);
    for (const [selId] of selects) {
      const el = document.getElementById(selId);
      if (el) el.addEventListener("change", apply);
    }
  }

  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "/" || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const t = ev.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    const box = document.querySelector('input[type="search"]');
    if (!box) return;
    ev.preventDefault();
    box.focus();
    box.select();
  });

  const filtersBtn = document.getElementById("filters-toggle");
  if (filtersBtn) {
    filtersBtn.addEventListener("click", () => {
      const open = document.getElementById("facets").classList.toggle("open");
      filtersBtn.setAttribute("aria-expanded", String(open));
    });
  }

  wireTableFilter("verif-table", "vq", [["ve", "eco"], ["vt", "tier"], ["vk", "kind"]]);
  wireTableFilter("compat-table", "cq", [["ce", "eco"], ["cs", "st"], ["ck", "kind"]]);
  wireTableFilter("authors-table", "aq", []);

  const list = document.getElementById("cards");
  const q = document.getElementById("q");
  if (!list || !q) return;

  const per = +list.dataset.perPage || 24;
  const sortSel = document.getElementById("sort");
  const hasBuild = document.getElementById("has-build");
  const pureOnly = document.getElementById("pure");
  const taggedOnly = document.getElementById("tagged");
  const licensedOnly = document.getElementById("licensed");
  const resetBtn = document.getElementById("reset");
  const count = document.getElementById("count");
  const empty = document.getElementById("empty");
  const pager = document.getElementById("pager");

  let page = 1;
  let data = null;

  const radio = (name) => (document.querySelector(`input[name="${name}"]:checked`) || {}).value || "";
  const setRadio = (name, v) => {
    const el =
      document.querySelector(`input[name="${name}"][value="${CSS.escape(v)}"]`) ||
      document.querySelector(`input[name="${name}"][value=""]`);
    if (el) el.checked = true;
  };

  function within1(a, b) {
    const la = a.length, lb = b.length;
    if (Math.abs(la - lb) > 1) return false;
    let i = 0, j = 0, edits = 0;
    while (i < la && j < lb) {
      if (a[i] === b[j]) { i++; j++; continue; }
      if (++edits > 1) return false;
      if (la === lb) {
        if (i + 1 < la && a[i] === b[j + 1] && a[i + 1] === b[j]) { i += 2; j += 2; }
        else { i++; j++; }
      } else if (la > lb) { i++; }
      else { j++; }
    }
    return edits + (la - i) + (lb - j) <= 1;
  }

  function score(x, words) {
    if (!words.length) return 1;
    let s = 0;
    for (const w of words) {
      if (x._name === w || x.id === w) { s += 20; continue; }
      if (x._name.startsWith(w)) { s += 12; continue; }
      if (x._name.includes(w) || x._tags.includes(w)) { s += 8; continue; }
      if (x._text.includes(w)) { s += 2; continue; }
      if (w.length >= 4 && x._toks.some((t) => within1(w, t))) { s += 3; continue; }
      return 0;
    }
    return s;
  }

  const TIER_RANK = {
    "end-to-end": 6, "antt-proved": 5, "with-axioms": 4, "antt-with-axioms": 4,
    "memory-safe": 3, partial: 2, unproved: 1, "not-applicable": 0,
  };

  const ECO_ICON = { rattle: "rattle", antt: "antt", both: "rattle-antt" };
  const CI_LABELS = { partial: "partly proved", "proof-fail": "proofs fail" };
  const CI_ICON = { proved: "pass", axioms: "axioms", partial: "partial", code: "code", "proof-fail": "fail", fail: "fail", timeout: "timeout", untested: "untested" };
  const icon = (n, duo) => `<svg class="i" aria-hidden="true"><use href="assets/icons.svg#${duo ? "d" : "i"}-${esc(n)}"/></svg>`;

  function renderCard(x) {
    const tierBadge = x.tr && x.tr !== "not-applicable"
      ? `<span class="badge tier-${esc(x.tr)}" title="Static verification tier">${icon(x.tr)}${esc(TIERS[x.tr] || x.tr)}</span>`
      : "";
    const ciBadge = x.cs && x.cs !== "skip"
      ? `<span class="badge st-${esc(x.cs)}" title="CI result on Linux x86-64">${icon(CI_ICON[x.cs] || "skip")}CI ${esc(CI_LABELS[x.cs] || x.cs)}</span>`
      : "";
    const tags = x.t.slice(0, 4).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
    const side = [];
    if (x.r) side.push(`<span class="fact stars" title="GitHub stars">${icon("star")}${x.s}</span>`);
    if (!x.av) side.push(`<span class="fact flag">${icon("warn")}unavailable</span>`);
    if (x.ar) side.push(`<span class="fact flag soft">${icon("archived")}archived</span>`);
    if (x.up) side.push(`<span class="fact" title="Last commit ${esc(x.up)}">${esc(x.ag)}</span>`);
    if (x.tg) side.push(`<span class="fact mono" title="Latest tag">${esc(x.tg)}</span>`);
    if (x.lc === "none") side.push(`<span class="fact flag">${icon("warn")}no license</span>`);
    else if (x.lc) side.push(`<span class="fact" title="License">${esc(x.lc)}</span>`);
    if (x.sn) side.push(`<button type="button" class="copy" data-copy="${esc(x.sn)}">${icon("copy")}Copy</button>`);

    return `<article class="row">
      <div class="tile">${icon(x.c, true)}</div>
      <div class="row-main">
        <h3 class="row-title"><a href="e/${esc(x.id)}/">${esc(x.n)}</a><span class="row-owner">${esc(x.o || "")}</span></h3>
        <p class="row-desc">${esc(x.d)}</p>
        <div class="row-meta"><span class="badge eco">${icon(ECO_ICON[x.ec] || "rattle")}${esc(ECOS[x.ec] || x.ec)}</span><span class="badge plain">${esc(KINDS[x.k] || x.k)}</span>${tierBadge}${ciBadge}<span class="tags">${tags}</span></div>
      </div>
      <div class="row-side">${side.join("")}</div>
    </article>`;
  }

  function render() {
    if (!data) return;
    const words = norm(q.value).split(/\s+/).filter(Boolean);
    const eco = radio("eco");
    const tier = radio("tier");
    const kind = radio("kind");
    const cat = radio("cat");
    const sortBy = sortSel ? sortSel.value : "stars";

    const scored = [];
    for (const x of data.entries) {
      if (eco && x.ec !== eco) continue;
      if (tier && x.tr !== tier) continue;
      if (kind && x.k !== kind) continue;
      if (cat && x.c !== cat) continue;
      if (hasBuild && hasBuild.checked && !x.sn) continue;
      if (pureOnly && pureOnly.checked && x.fs) continue;
      if (taggedOnly && taggedOnly.checked && !x.tg) continue;
      if (licensedOnly && licensedOnly.checked && (!x.lc || x.lc === "none")) continue;
      const sc = score(x, words);
      if (sc === 0) continue;
      scored.push([sc, x]);
    }

    scored.sort((a, b) => {
      if (words.length && b[0] !== a[0]) return b[0] - a[0];
      if (sortBy === "updated") return (b[1].up || "").localeCompare(a[1].up || "");
      if (sortBy === "name") return a[1].n.localeCompare(b[1].n);
      if (sortBy === "tier") return (TIER_RANK[b[1].tr] || 0) - (TIER_RANK[a[1].tr] || 0) || (b[1].s - a[1].s);
      return (b[1].s - a[1].s) || a[1].n.localeCompare(b[1].n);
    });

    const total = scored.length;
    const pages = Math.max(1, Math.ceil(total / per));
    if (page > pages) page = pages;
    const slice = scored.slice((page - 1) * per, page * per);

    count.innerHTML = total === data.entries.length
      ? `<strong>${total}</strong> entries`
      : `<strong>${total}</strong> of ${data.entries.length} entries`;
    list.innerHTML = slice.map(([, x]) => renderCard(x)).join("");
    empty.hidden = total > 0;

    if (pages <= 1) {
      pager.innerHTML = "";
    } else {
      const btns = [];
      btns.push(`<button type="button" data-p="${page - 1}" ${page <= 1 ? "disabled" : ""}>Prev</button>`);
      for (let i = 1; i <= pages; i++) {
        btns.push(`<button type="button" data-p="${i}" class="${i === page ? "active" : ""}">${i}</button>`);
      }
      btns.push(`<button type="button" data-p="${page + 1}" ${page >= pages ? "disabled" : ""}>Next</button>`);
      pager.innerHTML = btns.join("");
    }
  }

  function reset() {
    q.value = "";
    setRadio("eco", "");
    setRadio("tier", "");
    setRadio("kind", "");
    setRadio("cat", "");
    if (hasBuild) hasBuild.checked = false;
    if (pureOnly) pureOnly.checked = false;
    if (taggedOnly) taggedOnly.checked = false;
    if (licensedOnly) licensedOnly.checked = false;
    if (sortSel) sortSel.value = "stars";
    page = 1;
    render();
  }

  pager.addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-p]");
    if (!btn || btn.disabled) return;
    page = +btn.dataset.p;
    render();
    const cat = document.getElementById("catalog");
    if (cat) cat.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  [q, sortSel, hasBuild, pureOnly, taggedOnly, licensedOnly].forEach((el) => {
    if (!el) return;
    el.addEventListener(el === q ? "input" : "change", () => { page = 1; render(); });
  });
  document.querySelectorAll('input[name="eco"], input[name="tier"], input[name="kind"], input[name="cat"]').forEach((el) => {
    el.addEventListener("change", () => { page = 1; render(); });
  });
  if (resetBtn) resetBtn.addEventListener("click", reset);

  fetch("search.json")
    .then((r) => r.json())
    .then((doc) => {
      for (const x of doc.entries) {
        x._name = norm(x.n);
        x._tags = x.t.map(norm).join(" ");
        x._text = norm(`${x.n} ${x.id} ${x.o || ""} ${x.d} ${x.t.join(" ")} ${x.c} ${x.ec} ${x.tr || ""}`);
        x._toks = x._text.split(/\s+/).filter((w) => w.length >= 4);
      }
      data = doc;
      render();
    })
    .catch(() => {});
})();
