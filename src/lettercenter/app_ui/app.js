"use strict";

const TOKEN = document.querySelector('meta[name="lc-token"]').content;
const $ = (id) => document.getElementById(id);
const S = { pub: null, data: null, sel: null, article: null, view: null, result: null, changing: false, lastJob: null,
            page: "newsroom", aff: null, affSel: null };

// ---------- helpers ----------

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const money = (n) => (n < 0 ? "−$" : "$") + Math.abs(n).toFixed(2);

const ICON = {
  ok: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#7BD59B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>',
  warn: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#F0B85A" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5"/><path d="M12 16h.01"/></svg>',
  todo: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#A3ABB2" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="8"/></svg>',
};
const icon = (name) => { const s = h("span"); s.innerHTML = ICON[name]; return s.firstChild; };

async function api(path, body) {
  const opts = { headers: { "X-LC-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify({ pub: S.pub, ...body });
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 4200);
}

async function run(fn) {
  try { await fn(); } catch (e) { toast(e.message); }
}

function openLink(url) { run(() => api("/api/open", { url })); }

// ---------- loading ----------

async function load() {
  const q = S.pub ? `?pub=${encodeURIComponent(S.pub)}` : "";
  const d = await api(`/api/state${q}`);
  S.data = d;
  S.pub = d.pub.slug;
  watchWriter(d.writer);
  renderTop();
  if (S.page === "affiliates") return loadAffiliates();
  if (S.page === "studio") return loadStudio();
  if (S.page === "visitors") return loadVisitors();
  if (S.page === "phone") return loadPhone();
  renderLists();
  renderWriter();
  if (!S.sel || !stillThere(S.sel)) S.sel = defaultSel();
  if (S.sel && S.sel.type === "article") {
    const fresh = await api(`/api/article?pub=${encodeURIComponent(S.pub)}&slug=${encodeURIComponent(S.sel.slug)}`).catch(() => null);
    S.article = fresh;
  }
  renderCenter();
  renderRight();
}

function stillThere(sel) {
  const d = S.data;
  if (sel.type === "article") return [...d.review, ...d.checking, ...d.held, ...d.in_progress, ...d.live].some((a) => a.slug === sel.slug);
  if (sel.type === "idea") return d.ideas.some((i) => i.id === sel.id);
  if (sel.type === "stalled") return d.in_progress.some((a) => a.status === "failed");
  return true;
}

function defaultSel() {
  const d = S.data;
  const first = d.held[0] || d.review[0] || d.checking[0];
  if (first) return { type: "article", slug: first.slug };
  const ip = d.in_progress.find((a) => a.slug);
  if (ip) return { type: "article", slug: ip.slug };
  if (d.ideas[0]) return { type: "idea", id: d.ideas[0].id };
  if (d.live[0]) return { type: "article", slug: d.live[0].slug };
  return null;
}

async function select(sel) {
  S.sel = sel;
  S.view = null;
  S.result = null;
  S.changing = false;
  S.article = null;
  if (sel.type === "article") {
    await run(async () => {
      S.article = await api(`/api/article?pub=${encodeURIComponent(S.pub)}&slug=${encodeURIComponent(sel.slug)}`);
    });
  }
  renderLists();
  renderCenter();
  renderRight();
  $("center").scrollTop = 0;
}

// writer: notice when a job finishes and jump to the new article
function watchWriter(job) {
  const prev = S.lastJob;
  S.lastJob = job;
  if (!prev || !job || prev.id !== job.id || prev.status !== "running" || job.status === "running") return;
  if (job.status === "done" && job.article_slug) {
    toast(job.kind === "revise" ? "Revision ready for your review." : "New article ready for your review.");
    S.sel = { type: "article", slug: job.article_slug };
    S.view = null;
  } else if (job.status === "failed") {
    toast("The writer stopped. See the Writer box for why.");
  }
}

function schedule() {
  const busy = S.data && ((S.data.writer && S.data.writer.status === "running") || S.data.checking.length || (S.studio && S.studio.busy));
  setTimeout(async () => { await run(load); schedule(); }, busy ? 2000 : 15000);
}

// ---------- rendering: header and left ----------

function renderTop() {
  const sel = $("pub");
  sel.replaceChildren(...S.data.pubs.map((p) => h("option", { value: p.slug, selected: p.slug === S.pub }, p.name)));
  const t = S.data.totals;
  $("t-subs").textContent = Math.round(t.subscribers).toLocaleString();
  $("t-spent").textContent = money(t.spent);
  $("t-earned").textContent = money(t.earned);
}

const isSel = (sel) => S.sel && !S.view && S.sel.type === sel.type && S.sel.slug === sel.slug && S.sel.id === sel.id;

function articleItem(a, tone) {
  const sel = { type: "article", slug: a.slug };
  return h("button", { type: "button", class: "item", "aria-current": isSel(sel) ? "true" : null, onclick: () => select(sel) },
    h("div", { class: "t" }, a.title), h("span", { class: `pill ${tone}` }, a.label));
}

function renderLists() {
  const d = S.data;
  const section = (title, items, empty) =>
    h("section", null, h("h2", null, title), items.length ? items : h("p", { class: "empty" }, empty));
  const progress = d.in_progress.map((a) => {
    if (a.status === "failed") {
      const sel = { type: "stalled" };
      return h("button", { type: "button", class: "item", "aria-current": isSel(sel) ? "true" : null, onclick: () => select(sel) },
        h("div", { class: "t" }, a.title), h("span", { class: "pill amber" }, a.label));
    }
    return articleItem(a, a.status === "blocked" ? "red" : "amber");
  });
  if (d.writer && d.writer.status === "running" && d.writer.kind === "write") {
    progress.unshift(h("div", { class: "item" }, h("div", { class: "t" }, d.writer.title), h("span", { class: "pill blue" }, "Writer is on it")));
  }
  const ideas = d.ideas.map((i) => {
    const sel = { type: "idea", id: i.id };
    return h("button", { type: "button", class: "item idea", "aria-current": isSel(sel) ? "true" : null, onclick: () => select(sel) },
      h("span", null, i.title), h("span", { class: "s" }, Math.round(i.score)));
  });
  const auto = d.autopilot.enabled;
  $("lists").replaceChildren(
    d.held.length || auto ? section("Held for you", d.held.map((a) => articleItem(a, "red")),
      "Nothing held. Articles land here only if the checker rejects them twice.") : "",
    d.checking.length ? section("Checker is reviewing", d.checking.map((a) => articleItem(a, "blue")), "") : "",
    d.review.length || !auto ? section("Needs your review", d.review.map((a) => articleItem(a, a.status === "approved" ? "green" : "blue")), "Nothing waiting.") : "",
    section("In progress", progress, "Nothing in progress."),
    section("Ideas", ideas, "No ideas yet. Use New article."),
    section("Live", d.live.map((a) => articleItem(a, a.status === "unpublished" ? "gray" : "green")), "Nothing published yet."),
  );
}

function renderWriter() {
  const w = S.data.writer;
  const next = S.data.ideas[0];
  const box = $("writer");
  box.hidden = false;
  const running = w && w.status === "running";
  const lines = [];
  if (running) {
    lines.push(h("div", { class: "line" }, w.kind === "revise" ? `Revising: ${w.title}` : `Writing: ${w.title}`));
    lines.push(h("div", { class: "line" }, w.step || "Starting"));
    lines.push(h("div", { class: "foot" }, `${w.searches} searches · ${w.pages} pages read · usually 10 to 25 minutes`));
  } else if (w && w.status === "failed") {
    lines.push(h("div", { class: "line" }, `Stopped on "${w.title}". ${w.error || ""}`));
  } else {
    lines.push(h("div", { class: "line" }, next ? `Claude Code is idle. Next up: ${next.title}.` : "Claude Code is idle. Add an idea to write."));
  }
  const ap = S.data.autopilot;
  const toggle = h("input", { type: "checkbox", checked: ap.enabled, onchange: (e) => setAutopilot(e.target.checked) });
  box.replaceChildren(
    h("div", { class: "title" },
      h("span", { class: running || S.data.checking.length ? "dot on" : "dot" }), "Autopilot",
      h("label", { class: ap.enabled ? "switch on push" : "switch push" }, toggle, ap.enabled ? "On" : "Off")),
    ap.enabled ? h("dl", { class: "kv" },
      h("dt", null, "Drafts"), h("dd", null, ap.draft_days),
      h("dt", null, "Newsletter"), h("dd", null, ap.newsletter),
      h("dt", null, "This week"), h("dd", null, `${ap.this_week} of ${ap.cap} published`))
      : h("div", { class: "line" }, "Off: nothing publishes unless you approve it."),
    ap.enabled && ap.paused_until ? h("div", { class: "line" }, `Paused until ${ap.paused_until}: Claude usage limit.`) : null,
    ap.enabled && ap.queued ? h("div", { class: "foot" }, `${ap.queued} job${ap.queued === 1 ? "" : "s"} waiting in the queue`) : null,
    ...lines,
    running ? null : h("button", { type: "button", class: "btn quiet block", disabled: !next && !(w && w.status === "failed"),
      onclick: () => (w && w.status === "failed" && w.kind === "write" ? write(w.topic_id) : write()) },
      w && w.status === "failed" && w.kind === "write" ? "Try again" : "Write next idea now"),
    h("div", { class: "foot" }, "Writer and checker use your Claude subscription"),
  );
}

function setAutopilot(on) {
  run(async () => {
    await api("/api/autopilot", { enabled: on });
    toast(on ? "Autopilot is on. Checked articles publish on their own." : "Autopilot is off. Nothing publishes without you.");
    await load();
  });
}

// ---------- rendering: center ----------

function renderCenter() {
  const c = $("center");
  if (S.view === "new") return c.replaceChildren(newArticleForm());
  const sel = S.sel;
  if (!sel) return c.replaceChildren(h("div", { class: "blank" }, "Nothing here yet. Start with New article."));
  if (sel.type === "idea") {
    const i = S.data.ideas.find((x) => x.id === sel.id);
    return c.replaceChildren(h("div", { class: "read" },
      h("div", { class: "meta" }, h("span", { class: "pill gray" }, "Idea"), h("span", null, `Score ${Math.round(i.score)}`)),
      h("h1", null, i.title),
      h("p", { class: "lede" }, i.summary || "No angle written yet. The writer will pick one."),
      writerBusy() ? h("p", { class: "lede" }, "The writer is busy. You can queue this once it finishes.")
        : h("button", { type: "button", class: "btn primary", onclick: () => write(i.id) }, "Write this article")));
  }
  if (sel.type === "stalled") {
    const w = S.data.writer;
    return c.replaceChildren(h("div", { class: "read" },
      h("div", { class: "meta" }, h("span", { class: "pill amber" }, "Writer stopped")),
      h("h1", null, w.title),
      h("p", { class: "lede" }, w.error || "The writer stopped before finishing."),
      h("button", { type: "button", class: "btn primary", disabled: writerBusy(), onclick: () => write(w.topic_id) }, "Try again")));
  }
  const a = S.article;
  if (!a) return c.replaceChildren(h("div", { class: "blank" }, "Loading…"));
  const issues = (a.factcheck.issues || []).length;
  const prose = h("div", { class: "prose" });
  prose.innerHTML = a.html; // server-rendered: raw HTML escaped, only http(s) links kept
  prose.addEventListener("click", (e) => {
    const link = e.target.closest("a");
    if (!link) return;
    e.preventDefault();
    if (link.href.startsWith("http")) openLink(link.href);
  });
  const statusPill = {
    needs_review: ["blue", "Needs your review"], approved: ["green", "Approved"], published: ["green", "Live"],
    draft: ["amber", "Writer is revising"], blocked: ["red", "Blocked by fact-check"],
    checking: ["blue", "Checker is reviewing"], held: ["red", "Failed the check twice"], unpublished: ["gray", "Unpublished"],
  }[a.status] || ["gray", a.status];
  c.replaceChildren(h("article", { class: "read" },
    h("div", { class: "meta" }, h("span", { class: `pill ${statusPill[0]}` }, statusPill[1]),
      h("span", null, `${a.words.toLocaleString()} words`), h("span", null, "·"), h("span", null, `${a.sources.length} sources`),
      issues ? h("span", null, "·") : null, issues ? h("span", null, `${issues} open issue${issues > 1 ? "s" : ""}`) : null),
    h("h1", null, a.title),
    prose,
    a.sources.length ? h("section", { class: "sources" }, h("h2", null, "Sources"),
      h("ol", null, a.sources.map((s) => h("li", null, h("a", { href: s.url, onclick: (e) => { e.preventDefault(); openLink(s.url); } }, s.title || s.url))))) : null,
  ));
}

function newArticleForm() {
  const topic = h("input", { id: "na-topic", required: true, maxlength: 200, placeholder: "e.g. Best power station for a CPAP machine" });
  const angle = h("textarea", { id: "na-angle", maxlength: 500, placeholder: "Optional: what should it focus on, who is it for?" });
  const submit = async (writeNow) => run(async () => {
    if (!topic.value.trim()) throw new Error("Give the article a topic.");
    const r = await api("/api/new-idea", { title: topic.value, angle: angle.value, write: writeNow });
    toast(writeNow ? "The writer started." : "Saved to Ideas.");
    S.view = null;
    S.sel = { type: "idea", id: r.topic_id };
    await load();
  });
  return h("div", { class: "read" },
    h("div", { class: "meta" }, h("span", { class: "pill gray" }, "New article")),
    h("h1", null, "What should the writer cover?"),
    h("div", { class: "form" },
      h("label", { for: "na-topic" }, "Topic", topic),
      h("label", { for: "na-angle" }, "Angle", angle),
      h("div", { class: "row" },
        h("button", { type: "button", class: "btn primary", disabled: writerBusy(), onclick: () => submit(true) }, "Write it now"),
        h("button", { type: "button", class: "btn quiet", onclick: () => submit(false) }, "Save as an idea"),
        h("button", { type: "button", class: "btn ghost", onclick: () => { S.view = null; renderCenter(); renderRight(); } }, "Cancel"))));
}

// ---------- rendering: right ----------

function launchSection() {
  const steps = S.data.launch;
  const left = steps.filter((s) => !s.done).length;
  return h("section", null, h("h2", null, left ? "Before you can go live" : "Ready to go live"),
    h("ul", { class: "steps" }, steps.map((s) => h("li", { class: s.done ? "done" : null }, icon(s.done ? "ok" : "todo"), s.label))));
}

function checksSection(a) {
  const issues = a.factcheck.issues || [];
  const items = [];
  if (a.factcheck.verdict === "pass" && !issues.length) items.push(h("li", null, icon("ok"), "Fact-check passed, every number traced to a source"));
  else items.push(h("li", null, icon("warn"), h("div", null, `Fact-check: ${issues.length} open issue${issues.length === 1 ? "" : "s"}`,
    issues.slice(0, 6).map((i) => h("div", { class: "issue" }, `${i.claim}: ${i.problem}`)))));
  items.push(h("li", null, icon(a.sources.length ? "ok" : "warn"), `${a.sources.length} sources cited`));
  items.push(a.affiliate_links ? h("li", null, icon("ok"), "Affiliate links will be added on publish")
    : h("li", null, icon("warn"), "No affiliate links yet. Add them on the Affiliates page once a program approves you."));
  return h("section", null, h("h2", null, "Checks"), h("ul", { class: "checks" }, items));
}

function postsSection(a) {
  if (!a.posts.length) return null;
  return h("section", null, h("h2", null, "Posts to share"),
    h("div", { class: "steps" }, a.posts.map((p) => h("div", { class: "post" },
      h("div", { class: "who" }, [p.channel, p.community].filter(Boolean).join(" · ")),
      h("p", null, p.text),
      h("button", { type: "button", class: "btn quiet", onclick: () => copy(p.text) }, "Copy")))));
}

function publishOptions() {
  return h("section", null, h("h2", null, "Publish to"),
    S.data.channels.map((c) => h("label", { class: "opt" },
      h("input", { type: "checkbox", "data-target": c.id, checked: c.on, disabled: !!c.manual }), c.label,
      c.manual ? h("small", null, "you post it") : null)));
}

function renderRight() {
  const r = $("right");
  const a = S.sel && S.sel.type === "article" && !S.view ? S.article : null;
  const scroll = h("div", { class: "scroll" });
  let actions = null;

  if (S.result) scroll.append(resultSection(S.result));
  if (a) {
    const report = checkerSection(a);
    if (report) scroll.append(report);
    scroll.append(checksSection(a));
    if (a.status === "published" || a.status === "unpublished") {
      scroll.append(h("section", null, h("h2", null, a.status === "published" ? "Live" : "Unpublished"),
        h("p", { class: "result" }, a.status === "published" ? `Published ${new Date(a.published_at).toLocaleString()}.`
          : "Taken off the site. Request changes to fix it, then publish again."),
        a.status === "published" ? h("button", { type: "button", class: "btn quiet", onclick: () => openLink("site") }, "Open your site") : null));
      const p = postsSection(a);
      if (p) scroll.append(p);
      actions = liveActions(a);
    } else {
      scroll.append(publishOptions());
      const p = postsSection(a);
      if (p) scroll.append(p);
      actions = articleActions(a);
    }
  }
  scroll.append(launchSection());
  r.replaceChildren(scroll, actions || "");
}

function checkerSection(a) {
  const c = a.check;
  if (!c && a.status !== "checking") return null;
  const parts = [h("h2", null, "Independent checker")];
  if (!c || c.status === "running") {
    parts.push(h("p", { class: "result" }, `Re-checking every claim against its source${c && c.step ? `: ${c.step}` : ""}.`));
    return h("section", null, parts);
  }
  const r = c.report || { reasons: [] };
  const verdict = c.status === "passed" ? ["ok", "Passed"] : c.status === "failed" ? ["warn", "Failed"] : ["warn", "Couldn't finish"];
  parts.push(h("p", { class: "hint" }, `A separate session that never saw the writer's notes. Attempt ${c.attempt}.`));
  const items = [h("li", null, icon(verdict[0]), h("b", null, verdict[1]))];
  if (r.claims_total !== undefined) items.push(h("li", null, icon(r.claims_found === r.claims_total ? "ok" : "warn"),
    `Sources re-opened: ${r.claims_found} of ${r.claims_total} claims found on the cited page`));
  if (r.math) items.push(h("li", null, icon(r.math.every((m) => m.ok) ? "ok" : "warn"),
    r.math.length ? `Math recomputed in code: ${r.math.filter((m) => m.ok).length} of ${r.math.length} correct` : "No calculations to recompute"));
  if (r.safety) items.push(h("li", null, icon(r.safety.ok ? "ok" : "warn"), `Safety: ${r.safety.ok ? "OK" : r.safety.notes || "problem"}`));
  if (r.fairness) items.push(h("li", null, icon(r.fairness.ok ? "ok" : "warn"), `Fairness: ${r.fairness.ok ? "OK" : r.fairness.notes || "problem"}`));
  parts.push(h("ul", { class: "checks" }, items));
  if (r.reasons && r.reasons.length) parts.push(h("div", null, r.reasons.slice(0, 8).map((x) => h("div", { class: "issue" }, x))));
  return h("section", null, parts);
}

function liveActions(a) {
  const box = h("div", { class: "actions" });
  if (S.changing) return changeBox(a, box);
  box.append(h("button", { type: "button", class: "btn quiet block", disabled: writerBusy(), onclick: () => { S.changing = true; renderRight(); } },
    a.status === "published" ? "Request changes and republish" : "Request changes"));
  if (a.status === "published") box.append(h("button", { type: "button", class: "btn danger block", onclick: () => unpublish(a) }, "Unpublish"));
  return box;
}

function changeBox(a, box) {
  const note = h("textarea", { id: "rc-note", maxlength: 2000, placeholder: "What should change? e.g. Add a section on CPAP machines." });
  box.append(h("label", { for: "rc-note", class: "sr" }, "Requested changes"), note,
    h("div", { class: "row" },
      h("button", { type: "button", class: "btn primary", disabled: writerBusy(), onclick: () => requestChanges(a, note.value) }, "Send to writer"),
      h("button", { type: "button", class: "btn quiet", onclick: () => { S.changing = false; renderRight(); } }, "Cancel")));
  return box;
}

function articleActions(a) {
  const box = h("div", { class: "actions" });
  if (a.status === "draft") {
    box.append(h("p", { class: "result" }, "The writer is revising this article. It comes back here when it's done."));
    return box;
  }
  if (a.status === "checking") {
    box.append(h("p", { class: "result" }, "The independent checker is reviewing this article."));
    return box;
  }
  if (S.changing) {
    const note = h("textarea", { id: "rc-note", maxlength: 2000, placeholder: "What should change? e.g. Add a section on CPAP machines." });
    box.append(h("label", { for: "rc-note", class: "sr" }, "Requested changes"), note,
      h("div", { class: "row" },
        h("button", { type: "button", class: "btn primary", disabled: writerBusy(), onclick: () => requestChanges(a, note.value) }, "Send to writer"),
        h("button", { type: "button", class: "btn quiet", onclick: () => { S.changing = false; renderRight(); } }, "Cancel")));
    return box;
  }
  box.append(
    h("button", { type: "button", class: "btn primary block", onclick: () => publish(a) }, "Approve and publish"),
    h("div", { class: "row" },
      a.status === "approved" ? null
        : h("button", { type: "button", class: "btn quiet", onclick: () => approve(a) }, "Approve only"),
      h("button", { type: "button", class: "btn quiet", disabled: writerBusy(), onclick: () => { S.changing = true; renderRight(); } }, "Request changes")),
    h("button", { type: "button", class: "btn ghost block", disabled: S.data.checking.length > 0, onclick: () => runCheck(a) },
      "Run the independent check"));
  for (const b of box.querySelectorAll(".row .btn")) b.classList.add("grow");
  return box;
}

function resultSection(res) {
  const parts = [h("h2", null, "Published")];
  const d = res.deploy || {};
  parts.push(h("p", { class: "result" }, d.ok ? `Your site is live at ${d.url}.` : `Site built on this computer. ${d.reason || ""}`));
  if (d.domain && !d.domain.ok) parts.push(h("p", { class: "result" }, d.domain.reason));
  if (d.domain && d.domain.ok && d.domain.status !== "active" && d.domain.status !== "already connected") {
    parts.push(h("p", { class: "result" }, "Your domain is connecting. It can take a few minutes before it opens."));
  }
  if (d.ok) parts.push(h("button", { type: "button", class: "btn quiet", onclick: () => openLink(d.url) }, "Open live site"));
  else parts.push(h("button", { type: "button", class: "btn quiet", onclick: () => openLink("site") }, "Preview your site"));
  if (res.newsletter) parts.push(h("p", { class: "result" }, res.newsletter.ok ? `Newsletter "${res.newsletter.subject}": ${res.newsletter.note}` : res.newsletter.reason));
  parts.push(h("p", { class: "result" }, "Post the Reddit and Shorts drafts below yourself; each has a Copy button."));
  return h("section", null, parts);
}

// ---------- actions ----------

const writerBusy = () => !!(S.data && S.data.writer && S.data.writer.status === "running");

function write(topicId) {
  run(async () => {
    await api("/api/write", topicId ? { topic_id: topicId } : {});
    toast("The writer started. This usually takes 10 to 25 minutes.");
    await load();
  });
}

function approve(a) {
  run(async () => {
    await api("/api/approve", { slug: a.slug });
    toast("Approved. Publish it whenever you're ready.");
    await load();
  });
}

function publish(a) {
  const targets = [...document.querySelectorAll("[data-target]")].filter((x) => x.checked && !x.disabled).map((x) => x.dataset.target);
  run(async () => {
    toast("Publishing…");
    const res = await api("/api/publish", { slug: a.slug, targets });
    S.result = res;
    await load();
    S.result = res;
    renderRight();
    toast(res.deploy && res.deploy.ok ? "Published and live." : "Published. The site was built on this computer.");
  });
}

function unpublish(a) {
  if (!confirm(`Take "${a.title}" off your site?`)) return;
  run(async () => {
    toast("Taking it down…");
    await api("/api/unpublish", { slug: a.slug });
    toast("Unpublished. The site was updated.");
    await load();
  });
}

function runCheck(a) {
  run(async () => {
    await api("/api/check", { slug: a.slug });
    toast("The independent checker started. This usually takes 5 to 15 minutes.");
    await load();
  });
}

function requestChanges(a, note) {
  run(async () => {
    await api("/api/request-changes", { slug: a.slug, note });
    S.changing = false;
    toast("Sent to the writer.");
    await load();
  });
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied."); }
  catch { toast("Couldn't copy. Select the text and press Ctrl+C."); }
}

// ---------- affiliates page ----------

const AFF_STATUS = { not_applied: ["gray", "Not applied"], applied: ["blue", "Applied"], approved: ["green", "Approved"], rejected: ["red", "Rejected"] };

async function loadAffiliates() {
  S.aff = await api(`/api/affiliates?pub=${encodeURIComponent(S.pub)}`);
  const progs = S.aff.programs;
  if (!S.affSel || (!S.affSel.new && !progs.some((p) => p.name === S.affSel.name))) {
    const best = [...progs].sort((x, y) => y.mentions.total - x.mentions.total)[0];
    S.affSel = best ? { name: best.name } : { new: true, name: "" };
  }
  renderAffiliates();
  // you've now seen them; the "New" tags clear on the next refresh (not instantly, so you can read them)
  if (S.aff.inbox_unseen) api("/api/affiliates/seen", {}).catch(() => {});
}

function affProgram() {
  if (S.affSel.new) return { name: S.affSel.name, status: "not_applied", commission: "", link: "", keywords: S.affSel.name ? [S.affSel.name] : [],
    program_url: "", notes: "", mentions: { total: 0, articles: [] }, earned: 0, isNew: true };
  return S.aff.programs.find((p) => p.name === S.affSel.name);
}

function renderAffiliates() {
  const A = S.aff;
  $("writer").hidden = true;
  const top = [...A.programs].filter((p) => p.status === "not_applied").sort((x, y) => y.mentions.total - x.mentions.total)[0];
  const progItems = A.programs.map((p) => {
    const [tone, label] = AFF_STATUS[p.status];
    const first = top && p.name === top.name && p.mentions.total > 0;
    return h("button", { type: "button", class: "item", "aria-current": !S.affSel.new && S.affSel.name === p.name ? "true" : null,
      onclick: () => { S.affSel = { name: p.name }; renderAffiliates(); } },
      h("div", { class: "between" }, h("span", { class: "t" }, p.name), h("span", { class: "k" }, `${p.mentions.total} mentions`)),
      h("span", { class: `pill ${first ? "amber" : tone}` }, first ? `${label} · apply first` : label));
  });
  const unclaimed = A.unclaimed.map((u) => h("button", { type: "button", class: "item idea",
    onclick: () => { S.affSel = { new: true, name: u.brand }; renderAffiliates(); } },
    h("span", null, u.brand), h("span", { class: "s" }, `${u.count} mentions`)));
  const OUT = { approved: ["green", "Approved"], declined: ["red", "Declined"], needs_reply: ["amber", "Needs your reply"],
    registered: ["blue", "Registered"], account: ["gray", "Account notice"], other: ["gray", "Email"] };
  const inbox = (A.inbox || []).filter((u) => u.outcome !== "account").slice(0, 6);
  const inboxItems = inbox.map((u) => {
    const [tone, label] = OUT[u.outcome] || OUT.other;
    return h("button", { type: "button", class: "item", title: u.subject, onclick: () => u.link && openLink(u.link) },
      h("div", { class: "t" }, u.program || u.network || u.sender),
      h("div", { class: "k" }, `${new Date(u.received_at).toLocaleDateString()} · ${u.subject}`.slice(0, 90)),
      h("span", { class: `pill ${tone}` }, u.seen ? label : `New · ${label}`));
  });
  $("lists").replaceChildren(
    h("section", null, h("h2", null, A.inbox_unseen ? `Inbox updates · ${A.inbox_unseen} new` : "Inbox updates"),
      inboxItems.length ? inboxItems : h("p", { class: "empty" }, "No decisions yet. Approvals and declines from CJ and the brands appear here."),
      h("button", { type: "button", class: "btn ghost block", onclick: () => run(async () => {
        S.aff = await api("/api/affiliates/check-inbox", {}); renderAffiliates(); toast("Inbox checked."); }) }, "Check inbox now")),
    h("section", null, h("h2", null, "Your programs"), progItems),
    h("section", null, h("h2", null, "Brands you write about, no program yet"),
      unclaimed.length ? unclaimed : h("p", { class: "empty" }, "None right now.")),
    h("button", { type: "button", class: "btn quiet block", onclick: () => { S.affSel = { new: true, name: "" }; renderAffiliates(); } }, "Add a program"),
  );
  renderAffCenter();
  renderAffRight();
}

function renderAffCenter() {
  const p = affProgram();
  const [tone, label] = AFF_STATUS[p.status];
  const field = (id, text, input) => h("label", { for: id }, text, input);
  const sel = h("select", { id: "af-status" }, Object.entries(AFF_STATUS).map(([k, v]) => h("option", { value: k, selected: k === p.status }, v[1])));
  const intro = p.isNew ? "Add a program you've applied to or want to track."
    : p.mentions.total ? `Your articles mention ${p.name} ${p.mentions.total} time${p.mentions.total === 1 ? "" : "s"}. Once you're approved, every article that names it earns from the readers it already gets.`
    : `None of your articles mention ${p.name} yet. Comparisons and buying guides that include it will carry your link.`;
  $("center").replaceChildren(h("div", { class: "read" },
    h("div", { class: "meta" }, h("span", { class: `pill ${tone}` }, label)),
    h("h1", null, p.isNew && !p.name ? "New program" : p.name),
    h("p", { class: "lede small" }, intro),
    p.isNew ? null : h("div", { class: "tiles" },
      h("div", { class: "tile" }, h("div", { class: "k" }, "Commission"), h("div", { class: "v" }, p.commission || "Check the terms")),
      h("div", { class: "tile" }, h("div", { class: "k" }, "Articles that mention it"), h("div", { class: "v" }, p.mentions.articles.length)),
      h("div", { class: "tile" }, h("div", { class: "k" }, "Earned so far"), h("div", { class: "v" }, money(p.earned)))),
    h("div", { class: "form wide gap-top" },
      p.isNew ? field("af-name", "Program name", h("input", { id: "af-name", value: p.name, maxlength: 80, placeholder: "e.g. Bluetti" })) : null,
      field("af-status", "Status", sel),
      field("af-commission", "Commission", h("input", { id: "af-commission", value: p.commission, maxlength: 80, placeholder: "e.g. 5%, 30-day cookie" })),
      field("af-link", "Your affiliate link", h("input", { id: "af-link", value: p.link, placeholder: `Paste the link ${p.name || "the program"} gives you after approval` })),
      field("af-keywords", "Words to link in articles", h("input", { id: "af-keywords", value: p.keywords.join(", "), placeholder: "Brand, model names, separated by commas" })),
      h("p", { class: "hint" }, "Once the status is Approved and a link is set, the first mention of each word in an article becomes your link, and the affiliate disclosure is added automatically. The site updates the next time you publish."),
      field("af-url", "Program sign-up page", h("input", { id: "af-url", value: p.program_url, placeholder: "https://..." })),
      field("af-notes", "Notes", h("textarea", { id: "af-notes", maxlength: 1000 }, p.notes))),
    p.mentions.articles.length ? h("section", { class: "gap-top" }, h("h2", { class: "sub" }, "Articles that would carry the link"),
      h("div", { class: "steps" }, p.mentions.articles.map((m) => h("div", { class: "row-link" }, h("span", null, m.title), h("span", { class: "k" }, `${m.count} mentions`))))) : null,
  ));
}

function renderAffRight() {
  const p = affProgram();
  const A = S.aff;
  const amount = h("input", { id: "cm-amount", inputmode: "decimal", placeholder: "$0.00" });
  const cnote = h("input", { id: "cm-note", maxlength: 200, placeholder: "e.g. Explorer 2000 Plus sale" });
  const signup = p.program_url || (p.name ? `https://www.google.com/search?q=${encodeURIComponent(p.name + " affiliate program")}` : "");
  const earned = A.programs.filter((x) => x.earned > 0);
  const scroll = h("div", { class: "scroll" },
    h("section", null, h("h2", null, "Apply"),
      signup ? h("button", { type: "button", class: "btn primary", onclick: () => openLink(signup) },
        p.program_url ? `Open ${p.name}'s program page` : `Find ${p.name}'s program`) : h("p", { class: "hint" }, "Name the program first."),
      h("p", { class: "result gap-sm" }, `Use ${A.site || "your site"} as your website and ${A.contact || "your contact email"} as your contact. Then set the status to Applied.`)),
    p.isNew ? "" : h("section", null, h("h2", null, "Record a commission"),
      h("div", { class: "form" }, h("label", { for: "cm-amount" }, "Amount", amount), h("label", { for: "cm-note" }, "Note", cnote),
        h("button", { type: "button", class: "btn quiet", onclick: () => recordCommission(p, amount.value, cnote.value) }, "Record"))),
    h("section", null, h("h2", null, "Earnings by program"),
      earned.length ? h("ul", { class: "steps" }, earned.map((x) => h("li", null, `${x.name}: ${money(x.earned)}`)))
        : h("p", { class: "hint" }, "Nothing earned yet. Recorded commissions show up here and in Earned."),
      h("p", { class: "hint gap-sm" }, `This month: ${money(A.earned_month)} · ${A.approved} of ${A.programs.length} programs approved`)));
  $("right").replaceChildren(scroll, h("div", { class: "actions" },
    h("button", { type: "button", class: "btn primary block", onclick: () => saveProgram(p) }, p.isNew ? "Add program" : "Save program")));
}

function saveProgram(p) {
  const v = (id) => ($(id) ? $(id).value : "");
  const program = {
    name: p.isNew ? v("af-name").trim() : p.name,
    status: v("af-status"), commission: v("af-commission"), link: v("af-link").trim(),
    keywords: v("af-keywords").split(",").map((k) => k.trim()).filter(Boolean),
    program_url: v("af-url").trim(), notes: v("af-notes"),
  };
  run(async () => {
    const saved = await api("/api/affiliates/save", { program });
    S.affSel = { name: saved.name };
    toast(saved.status === "approved" && saved.link ? "Saved. Links go live the next time you publish." : "Saved.");
    await loadAffiliates();
  });
}

function recordCommission(p, amount, note) {
  run(async () => {
    S.aff = await api("/api/affiliates/commission", { program: p.name, amount: parseFloat(String(amount).replace(/[$,]/g, "")), note });
    toast("Commission recorded.");
    await load();
  });
}

// ---------- studio page ----------

async function loadStudio() {
  const fresh = await api(`/api/studio?pub=${encodeURIComponent(S.pub)}`);
  // the background refresh must not restart a Short you're watching: redraw only when something changed
  if (S.studio && $("tab-studio").getAttribute("aria-current") === "page" && document.querySelector(".gallery, .blank")
      && JSON.stringify(fresh) === JSON.stringify(S.studio)) return;
  S.studio = fresh;
  const arts = S.studio.articles;
  if (!S.stSel || !arts.some((a) => a.slug === S.stSel.slug)) S.stSel = arts[0] ? { slug: arts[0].slug, item: null } : null;
  renderStudio();
}

function studioArticle() { return S.stSel && S.studio.articles.find((a) => a.slug === S.stSel.slug); }

function studioLabel(a) {
  if (a.run && a.run.status === "running") return ["blue", a.run.step || "Making posts"];
  if (a.run && a.run.status === "failed" && !a.items.length) return ["amber", "Couldn't make posts"];
  if (!a.items.length) return ["gray", "No posts yet"];
  const posted = a.items.filter((i) => i.status === "posted").length;
  const pins = a.items.filter((i) => i.kind === "pin").length;
  const short = a.items.some((i) => i.kind === "short");
  if (posted === a.items.length) return ["green", "All posted"];
  return [posted ? "green" : "blue", `${pins} pins${short ? " · Short" : ""} · ${posted} of ${a.items.length} posted`];
}

function renderStudio() {
  $("writer").hidden = true;
  const arts = S.studio.articles;
  $("lists").replaceChildren(h("section", null, h("h2", null, "Live articles"),
    arts.length ? arts.map((a) => {
      const [tone, label] = studioLabel(a);
      return h("button", { type: "button", class: "item", "aria-current": S.stSel && S.stSel.slug === a.slug ? "true" : null,
        onclick: () => { S.stSel = { slug: a.slug, item: null }; renderStudio(); } },
        h("div", { class: "t" }, a.title), h("span", { class: `pill ${tone}` }, label));
    }) : h("p", { class: "empty" }, "Publish an article first.")));
  const a = studioArticle();
  if (!a) {
    $("center").replaceChildren(h("div", { class: "blank" }, "Publish an article and its posts appear here."));
    $("right").replaceChildren(h("div", { class: "scroll" }));
    return;
  }
  const running = a.run && a.run.status === "running";
  const pick = (it) => { S.stSel.item = it.id; renderStudio(); };
  const sel = a.items.find((i) => i.id === S.stSel.item) || a.items[0];
  const pins = a.items.filter((i) => i.kind === "pin").map((it) => h("button", { type: "button", class: "thumb",
    "aria-current": sel && sel.id === it.id ? "true" : null, onclick: () => pick(it) },
    h("img", { src: it.url, alt: it.title || "Pin" }), `Pin ${it.idx + 1}${it.status === "posted" ? " · posted" : ""}`));
  const short = a.items.filter((i) => i.kind === "short").map((it) => h("div", { class: "thumb", "aria-current": sel && sel.id === it.id ? "true" : null },
    h("video", { src: it.url, controls: true, preload: "metadata", onplay: () => pick(it) }),
    h("button", { type: "button", class: "btn ghost", onclick: () => pick(it) }, `Short${it.status === "posted" ? " · posted" : ""}`)));
  $("center").replaceChildren(h("div", { class: "read" },
    h("div", { class: "meta" }, h("span", { class: `pill ${studioLabel(a)[0]}` }, studioLabel(a)[1])),
    h("h1", null, a.title),
    a.run && a.run.status === "failed" ? h("p", { class: "hint" }, `Last attempt: ${a.run.error || "failed"}`) : null,
    a.items.length ? h("div", { class: "gallery" }, ...pins, ...short)
      : h("p", { class: "lede small" }, running ? "Planning and rendering posts. Pins take seconds; the Short about half a minute."
        : "No posts yet. Make 3 Pinterest pins and a teaser Short from this article."),
    h("div", { class: "row gap-top" },
      h("button", { type: "button", class: "btn primary", disabled: running || S.studio.busy, onclick: () => makePosts(a) },
        a.items.length ? "Make new posts" : "Make posts"))));
  renderStudioRight(sel);
}

function renderStudioRight(it) {
  if (!it) { $("right").replaceChildren(h("div", { class: "scroll" }, h("p", { class: "hint" }, "Posts appear here once made."))); return; }
  const field = (label, text) => text ? h("section", null, h("h2", null, label),
    h("div", { class: "copy-row" }, h("div", { class: "text" }, text), h("button", { type: "button", class: "btn quiet", onclick: () => copy(text) }, "Copy"))) : null;
  const isPin = it.kind === "pin";
  const upload = isPin ? "https://www.pinterest.com/pin-builder/" : "https://www.youtube.com/upload";
  $("right").replaceChildren(
    h("div", { class: "scroll" },
      h("section", null, h("h2", null, isPin ? `Pinterest pin ${it.idx + 1}` : "YouTube Short"),
        h("p", { class: "hint" }, isPin ? "Upload the image, paste the title, description and link." : "Upload the video as a Short and paste the title and description. Shorts links aren't clickable, so the domain is on screen and in your channel.")),
      field("Title", it.title), field("Description", it.description), field("Link", it.link),
      it.tags && it.tags.length ? field("Tags", it.tags.join(", ")) : null),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn primary block", onclick: () => openLink(upload) }, isPin ? "Open Pinterest" : "Open YouTube upload"),
      h("div", { class: "row" },
        h("button", { type: "button", class: "btn quiet grow", onclick: () => run(() => api("/api/studio/reveal", { id: it.id })) }, "Show file"),
        h("button", { type: "button", class: "btn quiet grow", onclick: () => markPosted(it) }, it.status === "posted" ? "Mark not posted" : "Mark posted"))));
}

function makePosts(a) {
  run(async () => {
    await api("/api/studio/make", { slug: a.slug });
    toast("The Studio started. Posts are ready in about a minute.");
    await loadStudio();
  });
}

function markPosted(it) {
  run(async () => {
    S.studio = await api("/api/studio/posted", { id: it.id, posted: it.status !== "posted" });
    toast(it.status === "posted" ? "Marked not posted." : "Marked posted.");
    renderStudio();
  });
}

// ---------- visitors (top bar + view) ----------

async function refreshVisits(fresh) {
  try {
    const v = await api(`/api/visitors?pub=${encodeURIComponent(S.pub || "")}${fresh ? "&fresh=1" : ""}`);
    S.visits = v;
    $("v-now").textContent = v.ok ? v.live.visits : "–";
    $("v-now").classList.toggle("live", !!(v.ok && v.live.visits));
    $("v-today").textContent = v.ok ? v.today.visits.toLocaleString() : "–";
    $("v-week").textContent = v.ok ? v.week.visits.toLocaleString() : "–";
    $("visits").title = v.ok ? `Updated ${v.as_of}. Cloudflare reports a few minutes behind.` : v.reason;
  } catch { /* keep the last numbers */ }
}

function sized(el, prop, value) { el.style[prop] = value; return el; }  // CSSOM, allowed by the page's security policy

function rankList(rows, key, label) {
  const max = Math.max(1, ...rows.map((r) => r[key]));
  return rows.length ? h("ul", { class: "rank" }, rows.map((r) => h("li", null,
    h("span", { class: "lbl", title: r[label] }, r[label]), h("span", { class: "num" }, r[key].toLocaleString()),
    h("span", { class: "meter" }, sized(h("i"), "width", `${Math.round((r[key] / max) * 100)}%`)))))
    : h("p", { class: "hint" }, "No data yet.");
}

async function loadVisitors(fresh = false) {
  await refreshVisits(fresh);
  renderVisitors();
}

function renderVisitors() {
  const v = S.visits || { ok: false, reason: "Loading…" };
  $("writer").hidden = true;
  const stat = (k, n, sub) => h("div", null, h("div", { class: "k" }, k), h("div", { class: "v" }, n), sub ? h("div", { class: "k" }, sub) : null);
  $("lists").replaceChildren(h("section", null, h("h2", null, "Visitors"),
    v.ok ? h("div", { class: "steps" },
      stat("Right now (last 30 min)", v.live.visits, `${v.live.views} page views`),
      stat("Today", v.today.visits, `${v.today.views} page views`),
      stat("Last 7 days", v.week.visits, `${v.week.views} page views`))
      : h("p", { class: "hint" }, v.reason)),
    h("p", { class: "hint" }, "From Cloudflare Web Analytics: no cookies, a few minutes behind. Counts include your own visits and some automated scanners."));
  if (!v.ok) {
    $("center").replaceChildren(h("div", { class: "blank" }, v.reason));
    $("right").replaceChildren(h("div", { class: "scroll" }));
    return;
  }
  const max = Math.max(1, ...v.daily.map((d) => d.visits));
  const today = v.daily[v.daily.length - 1].date;
  const chart = h("div", { class: "chart", role: "img", "aria-label": "Visits per day for the last 14 days" },
    v.daily.map((d) => h("div", { class: d.date === today ? "bar today" : "bar", title: `${d.date}: ${d.visits} visits` },
      h("span", { class: "n" }, d.visits || ""),
      sized(h("span", { class: d.visits ? "fill" : "fill zero" }), "height", `${Math.max(2, Math.round((d.visits / max) * 130))}px`),
      h("span", { class: "d" }, d.label))));
  const named = { "/": "Home page", "/about/": "About", "/contact/": "Contact", "/privacy/": "Privacy", ...(v.titles || {}) };
  const pages = v.pages.map((p) => ({ ...p, label: named[p.path] || p.path }));
  $("center").replaceChildren(h("div", { class: "read" },
    h("div", { class: "meta" }, h("span", { class: "pill gray" }, `Updated ${v.as_of}`),
      h("button", { type: "button", class: "btn ghost", onclick: () => run(() => loadVisitors(true)) }, "Refresh")),
    h("h1", null, "Visitors"),
    h("div", { class: "bigstats" },
      h("div", { class: "tile" }, h("div", { class: "k" }, "Right now"), h("div", { class: "v" }, v.live.visits)),
      h("div", { class: "tile" }, h("div", { class: "k" }, "Today"), h("div", { class: "v" }, v.today.visits)),
      h("div", { class: "tile" }, h("div", { class: "k" }, "Last 7 days"), h("div", { class: "v" }, v.week.visits))),
    h("h2", { class: "sub" }, "Visits per day, last 14 days"), chart,
    h("section", { class: "gap-top" }, h("h2", { class: "sub" }, "Top pages, last 7 days"), rankList(pages, "views", "label"))));
  $("right").replaceChildren(h("div", { class: "scroll" },
    h("section", null, h("h2", null, "Where visitors come from"), rankList(v.sources, "visits", "name"),
      h("p", { class: "hint gap-sm" }, "Pinterest and YouTube show up here once people click through from your posts.")),
    h("section", null, h("h2", null, "Countries"), rankList(v.countries, "views", "name")),
    h("section", null, h("h2", null, "Devices"), rankList(v.devices.map((d) => ({ ...d, name: d.name[0].toUpperCase() + d.name.slice(1) })), "views", "name"))));
}

// ---------- phone hub (pairing) ----------

async function loadPhone() {
  S.hub = await api("/api/hub");
  renderPhone();
}

function renderPhone() {
  const hub = S.hub, code = S.phoneCode;
  $("writer").hidden = true;
  $("lists").replaceChildren(h("section", null, h("h2", null, "Phone hub"),
    h("ul", { class: "steps" },
      h("li", { class: hub.address ? "done" : null }, icon(hub.address ? "ok" : "warn"), hub.address ? "Tailscale is connected" : "Tailscale isn't connected on this PC"),
      h("li", { class: hub.running ? "done" : null }, icon(hub.running ? "ok" : "warn"), hub.running ? "The hub is running" : "The hub isn't running (run scripts\install_hub.ps1)"))),
    h("p", { class: "hint" }, "The hub is Letter Center for your phone. It only works on your own Tailscale devices, and each phone is paired once."));
  $("center").replaceChildren(h("div", { class: "read" },
    h("h1", null, "Pair a phone"),
    h("p", { class: "lede small" }, "On your phone (with Tailscale on), open this address in Safari, tap Share, then Add to Home Screen. Open Letter Center from the Home Screen and enter the code."),
    h("div", { class: "bigstats one" },
      h("div", { class: "tile" }, h("div", { class: "k" }, "Address"), h("div", { class: "v" }, hub.address || "Set up Tailscale first"))),
    code ? h("div", { class: "bigstats one" },
      h("div", { class: "tile" }, h("div", { class: "k" }, `Pairing code, good for ${code.minutes} minutes and one phone`), h("div", { class: "v code" }, code.code)))
      : null,
    h("div", { class: "row gap-top" },
      h("button", { type: "button", class: "btn primary", onclick: () => run(async () => { S.phoneCode = await api("/api/hub/pair-code", {}); S.hub = S.phoneCode; renderPhone(); }) },
        code ? "Make a new code" : "Show a pairing code"),
      hub.address ? h("button", { type: "button", class: "btn quiet", onclick: () => copy(hub.address) }, "Copy address") : null)));
  $("right").replaceChildren(h("div", { class: "scroll" },
    h("section", null, h("h2", null, "Paired phones"),
      hub.devices.length ? h("div", null, hub.devices.map((d) => h("div", { class: "copy-row" },
        h("div", { class: "text" }, d.name, h("div", { class: "hint" }, `Paired ${d.created_at.slice(0, 10)}`, d.last_seen ? ` · last used ${d.last_seen.slice(0, 16).replace("T", " ")} UTC` : "")),
        h("button", { type: "button", class: "btn quiet", onclick: () => {
          if (confirm(`Unpair ${d.name}? It will need a new code to connect again.`))
            run(async () => { S.hub = await api("/api/hub/unpair", { id: d.id }); renderPhone(); toast("Unpaired."); });
        } }, "Unpair"))))
        : h("p", { class: "hint" }, "No phones yet."))));
}

function setPage(page) {
  S.page = page;
  S.view = null;
  S.changing = false;
  $("tab-newsroom").setAttribute("aria-current", page === "newsroom" ? "page" : "false");
  $("tab-affiliates").setAttribute("aria-current", page === "affiliates" ? "page" : "false");
  $("tab-studio").setAttribute("aria-current", page === "studio" ? "page" : "false");
  $("visits").setAttribute("aria-current", page === "visitors" ? "page" : "false");
  $("tab-phone").setAttribute("aria-current", page === "phone" ? "page" : "false");
  $("writer").hidden = page !== "newsroom";
  run(load);
}

// ---------- start ----------

$("tab-newsroom").addEventListener("click", () => setPage("newsroom"));
$("tab-affiliates").addEventListener("click", () => setPage("affiliates"));
$("tab-studio").addEventListener("click", () => setPage("studio"));
$("visits").addEventListener("click", () => setPage("visitors"));
$("tab-phone").addEventListener("click", () => { S.phoneCode = null; setPage("phone"); });

$("pub").addEventListener("change", (e) => { S.pub = e.target.value; S.sel = null; run(load); });
$("new-article").addEventListener("click", async () => {
  if (S.page !== "newsroom") { S.page = "newsroom"; setPage("newsroom"); await load(); }
  S.view = "new"; S.result = null; renderLists(); renderCenter(); renderRight(); $("na-topic").focus();
});
$("open-site").addEventListener("click", () => openLink("site"));
for (const p of ["affiliates", "studio", "visitors"]) if (location.hash === `#${p}`) { S.page = p; $("tab-newsroom").setAttribute("aria-current", "false"); const el = $(`tab-${p}`) || $("visits"); el.setAttribute("aria-current", "page"); }
run(load).then(schedule);
refreshVisits(false);
setInterval(() => refreshVisits(false), 60000);
