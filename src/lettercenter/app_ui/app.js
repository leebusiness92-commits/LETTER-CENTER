"use strict";

const TOKEN = document.querySelector('meta[name="lc-token"]').content;
const $ = (id) => document.getElementById(id);
const S = { pub: null, data: null, sel: null, article: null, view: null, result: null, changing: false, lastJob: null };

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
  if (sel.type === "article") return [...d.review, ...d.in_progress, ...d.live].some((a) => a.slug === sel.slug);
  if (sel.type === "idea") return d.ideas.some((i) => i.id === sel.id);
  if (sel.type === "stalled") return d.in_progress.some((a) => a.status === "failed");
  return true;
}

function defaultSel() {
  const d = S.data;
  if (d.review[0]) return { type: "article", slug: d.review[0].slug };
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
  const busy = S.data && S.data.writer && S.data.writer.status === "running";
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
  $("lists").replaceChildren(
    section("Needs your review", d.review.map((a) => articleItem(a, a.status === "approved" ? "green" : "blue")), "Nothing waiting."),
    section("In progress", progress, "Nothing in progress."),
    section("Ideas", ideas, "No ideas yet. Use New article."),
    section("Live", d.live.map((a) => articleItem(a, "green")), "Nothing published yet."),
  );
}

function renderWriter() {
  const w = S.data.writer;
  const next = S.data.ideas[0];
  const box = $("writer");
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
  box.replaceChildren(
    h("div", { class: "title" }, h("span", { class: running ? "dot on" : "dot" }), "Writer"),
    ...lines,
    running ? null : h("button", { type: "button", class: "btn quiet block", disabled: !next && !(w && w.status === "failed"),
      onclick: () => (w && w.status === "failed" && w.kind === "write" ? write(w.topic_id) : write()) },
      w && w.status === "failed" && w.kind === "write" ? "Try again" : "Write next idea"),
    h("div", { class: "foot" }, "Uses your Claude subscription"),
  );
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
    : h("li", null, icon("warn"), "No affiliate links yet. Add them once Anker or EcoFlow approves you."));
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
    scroll.append(checksSection(a));
    if (a.status === "published") {
      scroll.append(h("section", null, h("h2", null, "Live"),
        h("p", { class: "result" }, `Published ${new Date(a.published_at).toLocaleString()}.`),
        h("button", { type: "button", class: "btn quiet", onclick: () => openLink("site") }, "Open your site")));
      const p = postsSection(a);
      if (p) scroll.append(p);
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

function articleActions(a) {
  const box = h("div", { class: "actions" });
  if (a.status === "draft") {
    box.append(h("p", { class: "result" }, "The writer is revising this article. It comes back here when it's done."));
    return box;
  }
  if (S.changing) {
    const note = h("textarea", { id: "rc-note", maxlength: 2000, placeholder: "What should change? e.g. Add a section on CPAP machines." });
    box.append(h("label", { for: "rc-note", class: "sr" }, "Requested changes"), note,
      h("div", { class: "row" },
        h("button", { type: "button", class: "btn primary", style: null, disabled: writerBusy(), onclick: () => requestChanges(a, note.value) }, "Send to writer"),
        h("button", { type: "button", class: "btn quiet", onclick: () => { S.changing = false; renderRight(); } }, "Cancel")));
    return box;
  }
  box.append(
    h("button", { type: "button", class: "btn primary block", onclick: () => publish(a) }, "Approve and publish"),
    h("div", { class: "row" },
      a.status === "approved" ? null
        : h("button", { type: "button", class: "btn quiet", style: null, onclick: () => approve(a) }, "Approve only"),
      h("button", { type: "button", class: "btn quiet", disabled: writerBusy(), onclick: () => { S.changing = true; renderRight(); } }, "Request changes")));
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
  if (res.newsletter) parts.push(h("p", { class: "result" }, res.newsletter.ok ? `Newsletter issue "${res.newsletter.subject}" saved. ${res.newsletter.note}` : res.newsletter.reason));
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

// ---------- start ----------

$("pub").addEventListener("change", (e) => { S.pub = e.target.value; S.sel = null; run(load); });
$("new-article").addEventListener("click", () => { S.view = "new"; S.result = null; renderLists(); renderCenter(); renderRight(); $("na-topic").focus(); });
$("open-site").addEventListener("click", () => openLink("site"));
run(load).then(schedule);
