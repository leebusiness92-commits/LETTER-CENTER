"use strict";

// Letter Center Hub: the phone version. Same API as the desktop app; each phone signs in with its own paired key.

const $ = (id) => document.getElementById(id);
const S = { key: null, device: null, pub: null, tab: "today", data: null, visits: null, studio: null, aff: null,
            offline: false, savedAt: null, article: null, openSlug: null, files: new Map(), lastJson: "" };

// ---------- small helpers ----------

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

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } },
};

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 3800);
}

class Offline extends Error {}
class Unpaired extends Error {}

async function api(path, body) {
  const opts = { headers: { "X-LC-Token": S.key || "" }, cache: "no-store" };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify({ pub: S.pub, ...body });
  }
  let res;
  try { res = await fetch(path, opts); } catch { throw new Offline("Your PC is offline, so this can't be done right now."); }
  if (res.status >= 502) throw new Offline("Letter Center isn't running on the PC right now.");  // Tailscale is up, the hub isn't
  if (res.status === 403 && !path.startsWith("/hub/")) {
    const d = await res.json().catch(() => ({}));
    if (d.error === "Not allowed.") throw new Unpaired("This phone isn't paired.");
    throw new Error(d.error || "Not allowed.");
  }
  const data = await res.json().catch(() => ({ error: "The PC sent an unexpected answer." }));
  if (!res.ok || data.error) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

async function act(fn, done) {
  if (S.offline) { toast("Your PC is offline, so this can't be done right now."); return; }
  try {
    const r = await fn();
    if (done) toast(typeof done === "function" ? done(r) : done);
    await refresh(true);
  } catch (e) {
    if (e instanceof Unpaired) return lock();
    toast(e.message);
  }
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied."); }
  catch { toast("Couldn't copy. Press and hold the text to copy it."); }
}

const q = () => `pub=${encodeURIComponent(S.pub || "")}`;
const when = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? iso.slice(0, 16) : d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
};
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// ---------- loading ----------

async function refresh(force = false) {
  try {
    const [data, visits, studio, aff] = await Promise.all([
      api(`/api/state?${q()}`), api(`/api/visitors?${q()}`), api(`/api/studio?${q()}`), api(`/api/affiliates?${q()}`)]);
    Object.assign(S, { data, visits, studio, aff, offline: false, savedAt: new Date().toISOString() });
    S.pub = data.pub.slug;
    store.set("lc-hub-cache", JSON.stringify({ data, visits, studio, aff, savedAt: S.savedAt }));
  } catch (e) {
    if (e instanceof Unpaired) return lock();
    if (!(e instanceof Offline)) { toast(e.message); return; }
    S.offline = true;
    if (!S.data) {
      try { Object.assign(S, JSON.parse(store.get("lc-hub-cache") || "null") || {}); } catch { /* no cache */ }
    }
  }
  const json = JSON.stringify([S.data, S.visits, S.studio, S.aff, S.offline]);
  const typing = document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
  if (!force && (json === S.lastJson || typing)) return;
  S.lastJson = json;
  if (S.openSlug && force) return openArticle(S.openSlug, true);
  if (!S.openSlug) render();
}

// ---------- shell ----------

function setConn() {
  const c = $("conn");
  if (S.offline) { c.className = "chip off"; c.textContent = "PC offline"; }
  else { c.className = "chip on"; c.textContent = "Live"; }
  $("pubname").textContent = S.data ? S.data.pub.name : "";
}

function badges() {
  const set = (id, n) => { const b = $(id); b.hidden = !n; b.textContent = n > 9 ? "9+" : String(n || ""); };
  set("b-today", needs().length);
  set("b-post", unposted().length);
  set("b-articles", S.data ? S.data.review.length + S.data.held.length : 0);
  set("b-affiliates", S.aff ? S.aff.inbox_unseen : 0);
}

function setTab(tab) {
  S.tab = tab;
  S.openSlug = null;
  S.article = null;
  for (const b of document.querySelectorAll("#tabs button")) b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false");
  render();
  window.scrollTo(0, 0);
}

function render() {
  setConn();
  if (!S.data) {
    $("main").replaceChildren(h("p", { class: "hint" }, S.offline ? "Your PC is offline and nothing is saved on this phone yet." : "Loading…"));
    return;
  }
  badges();
  const screens = { today: renderToday, post: renderPost, articles: renderArticles, affiliates: renderAffiliates };
  const kids = [];
  if (S.offline) kids.push(h("div", { class: "banner" }, `Your PC is offline. Showing what it said at ${when(S.savedAt)}. Changes need the PC on.`));
  kids.push(...screens[S.tab]());
  $("main").replaceChildren(...kids);
  if (S.tab === "affiliates" && S.aff && S.aff.inbox_unseen && !S.offline) api("/api/affiliates/seen", {}).catch(() => {});
}

const sec = (title, ...kids) => h("section", { class: "sec" }, h("h2", null, title), ...kids);
const rowBtn = (title, detail, onclick, pill) => h("button", { type: "button", class: "row-btn", onclick },
  h("div", { class: "grow" }, h("div", { class: "t" }, title), detail ? h("div", { class: "d" }, detail) : null),
  pill || null, h("span", { class: "chev", "aria-hidden": "true" }, "›"));

// ---------- Today ----------

function unposted() {
  if (!S.studio) return [];
  return S.studio.articles.flatMap((a) => a.items.filter((i) => i.status !== "posted").map((i) => ({ ...i, article: a.title })));
}

function needs() {
  if (!S.data) return [];
  const d = S.data, out = [];
  for (const a of d.held) out.push({ t: a.title, d: "Failed the checker twice. Read it and decide.", go: () => openArticle(a.slug), tone: "red", p: "Held" });
  for (const a of d.review) out.push({ t: a.title, d: a.label, go: () => openArticle(a.slug), tone: "blue", p: "Ready" });
  for (const a of d.in_progress.filter((x) => x.status === "failed"))
    out.push({ t: a.title, d: "The writer stopped. Try again from Articles.", go: () => setTab("articles"), tone: "amber", p: "Stopped" });
  if (d.autopilot.paused_until) out.push({ t: "Claude is paused", d: `Usage limit. Work resumes ${d.autopilot.paused_until}.`, go: null, tone: "amber", p: "Paused" });
  if (S.aff && S.aff.inbox_unseen) out.push({ t: plural(S.aff.inbox_unseen, "affiliate update"), d: "Approvals, declines or replies", go: () => setTab("affiliates"), tone: "green", p: "New" });
  const posts = unposted().length;
  if (posts) out.push({ t: plural(posts, "post") + " ready to upload", d: "Pinterest pins and YouTube Shorts", go: () => setTab("post"), tone: "blue", p: "Post" });
  return out;
}

const EVENT = { published: "Published", check_passed: "Passed the checker", check_failed: "Failed a check", rewriting: "Rewriting",
  checking: "Checking", held: "Held for you", drafting: "Drafting", newsletter: "Newsletter sent", queued_work: "Queued",
  retried: "Retried", writer_failed: "Writer stopped", switched_on: "Autopilot on", switched_off: "Autopilot off",
  polished: "Polished", polishing: "Polishing", round_start: "New round", revision_failed: "Revision failed",
  revision_rejected: "Revision rejected", installed: "Installed", affiliate_update: "Affiliate email" };

function renderToday() {
  const d = S.data, v = S.visits, ap = d.autopilot;
  const tile = (k, n, live) => h("div", { class: "tile" }, h("div", { class: "k" }, k), h("div", { class: live && n ? "v live" : "v" }, n));
  const visitors = v && v.ok
    ? h("div", { class: "tiles" }, tile("Now", v.live.visits, true), tile("Today", v.today.visits), tile("7 days", v.week.visits))
    : h("p", { class: "hint" }, v ? v.reason : "No visitor data yet.");
  const list = needs();
  const writer = d.writer && d.writer.status === "running"
    ? h("div", { class: "card" }, h("div", null, h("span", { class: "pill blue" }, "Writing")), h("div", null, d.writer.title || "New article"),
      h("div", { class: "hint" }, d.writer.step || "Working…"))
    : null;
  const toggle = h("button", { type: "button", class: "toggle", role: "switch", "aria-checked": String(ap.enabled), "aria-label": "Autopilot",
    onclick: () => {
      const on = !ap.enabled;
      if (confirm(on ? "Turn the autopilot on? It will write, check and publish on its schedule." : "Turn the autopilot off? Nothing will be written or published on its own."))
        act(() => api("/api/autopilot", { enabled: on }), on ? "Autopilot on." : "Autopilot off.");
    } });
  return [
    sec("Visitors", visitors),
    sec("Needs you", list.length ? list.map((n) => n.go ? rowBtn(n.t, n.d, n.go, h("span", { class: `pill ${n.tone}` }, n.p))
      : h("div", { class: "card" }, h("div", null, h("span", { class: `pill ${n.tone}` }, n.p)), h("div", null, n.t), h("div", { class: "hint" }, n.d)))
      : h("p", { class: "hint" }, "Nothing needs you right now.")),
    writer ? sec("Working on it", writer) : null,
    sec("Autopilot", h("div", { class: "card" },
      h("div", { class: "switch" }, h("div", null, h("div", { class: "t" }, ap.enabled ? "On" : "Off"),
        h("div", { class: "hint small" }, `${ap.this_week} of ${ap.cap} published this week`)), toggle),
      h("div", { class: "hint small" }, `Drafts ${ap.draft_days} · Newsletter ${ap.newsletter}${ap.queued ? ` · ${ap.queued} queued` : ""}`),
      ap.recent.length ? h("ul", { class: "events" }, ap.recent.slice(0, 4).map((r) =>
        h("li", null, h("b", null, EVENT[r.action] || r.action), ` · ${when(r.at)}`, r.slug ? h("div", { class: "clip" }, titleOf(r.slug)) : null))) : null)),
    sec("Totals", h("div", { class: "tiles" },
      tile("Subscribers", d.totals.subscribers), tile("Earned", `$${d.totals.earned.toFixed(2)}`), tile("Live", d.live.filter((a) => a.status === "published").length))),
  ].filter(Boolean);
}

function titleOf(slug) {
  const all = [...S.data.live, ...S.data.review, ...S.data.held, ...S.data.checking, ...S.data.in_progress];
  const a = all.find((x) => x.slug === slug);
  return a ? a.title : slug;
}

// ---------- Post ----------

function fileFor(it) {
  if (!S.files.has(it.id)) {
    const name = it.kind === "pin" ? `pin-${it.idx + 1}.png` : "short.mp4";
    const type = it.kind === "pin" ? "image/png" : "video/mp4";
    S.files.set(it.id, fetch(it.url).then((r) => { if (!r.ok) throw new Error("Couldn't get the file."); return r.blob(); })
      .then((b) => new File([b], name, { type })).catch((e) => { S.files.delete(it.id); throw e; }));
  }
  return S.files.get(it.id);
}

async function share(it, btn) {
  if (S.offline) return toast("Your PC is offline, so the file can't be fetched.");
  const pending = fileFor(it);
  let file = null;
  const ready = await Promise.race([pending.then((f) => f, () => null), new Promise((r) => setTimeout(() => r(undefined), 50))]);
  if (ready === undefined) {
    // iPhone only opens the share sheet straight from a tap, so fetch first and ask for a second tap.
    btn.disabled = true;
    btn.textContent = "Getting the file…";
    try { await pending; btn.textContent = "Ready: tap to share"; } catch (e) { btn.textContent = "Share to app"; toast(e.message); }
    btn.disabled = false;
    return;
  }
  file = ready;
  if (!file) return toast("Couldn't get the file.");
  if (!(navigator.canShare && navigator.canShare({ files: [file] }))) {
    window.open(it.url, "_blank");
    return toast("Sharing files isn't supported here. Press and hold the image or video to save it.");
  }
  try {
    await navigator.share({ files: [file], title: it.title || undefined });
    btn.textContent = "Share to app";
  } catch (e) { if (e.name !== "AbortError") toast(e.message); }
}

function postCard(it) {
  const isPin = it.kind === "pin";
  const field = (k, text) => text ? h("div", { class: "field" }, h("div", { class: "sec-head" }, h("span", { class: "k" }, k),
    h("button", { type: "button", class: "btn small", onclick: () => copy(text) }, "Copy")), h("div", { class: "text" }, text)) : null;
  const shareBtn = h("button", { type: "button", class: "btn primary" }, "Share to app");
  shareBtn.addEventListener("click", () => share(it, shareBtn));
  if (it.status !== "posted" && !S.offline) fileFor(it).catch(() => {});
  return h("div", { class: "card" },
    h("div", { class: "sec-head" }, h("b", null, isPin ? `Pinterest pin ${it.idx + 1}` : "YouTube Short"),
      h("span", { class: `pill ${it.status === "posted" ? "green" : "blue"}` }, it.status === "posted" ? "Posted" : "To post")),
    isPin ? h("img", { class: "media pin", src: it.url, alt: it.title || "Pin", loading: "lazy" })
      : h("video", { class: "media short", src: `${it.url}#t=0.1`, controls: true, playsinline: true, preload: "metadata" }),
    it.title ? h("div", { class: "t" }, it.title) : null,
    h("details", null, h("summary", { class: "hint" }, "Copy text"),
      h("div", { class: "sec" }, field("Title", it.title), field("Description", it.description), field("Link", it.link),
        it.tags && it.tags.length ? field("Tags", it.tags.join(", ")) : null)),
    h("div", { class: "btns" }, shareBtn,
      h("button", { type: "button", class: "btn", onclick: () => act(() => api("/api/studio/posted", { id: it.id, posted: it.status !== "posted" }),
        it.status === "posted" ? "Marked not posted." : "Marked posted. Nice.") }, it.status === "posted" ? "Mark not posted" : "Mark posted")));
}

function renderPost() {
  if (!S.studio) return [h("p", { class: "hint" }, "Loading…")];
  const arts = [...S.studio.articles].sort((a, b) =>
    b.items.filter((i) => i.status !== "posted").length - a.items.filter((i) => i.status !== "posted").length);
  if (!arts.length) return [h("p", { class: "hint" }, "Posts appear here once an article is published.")];
  const out = [h("details", { class: "card" }, h("summary", null, h("b", null, "How to post")),
    h("ol", { class: "steps" },
      h("li", null, "Open Copy text and copy the title and description."),
      h("li", null, "Tap Share to app and pick Pinterest or YouTube."),
      h("li", null, "Paste them in. Pins also get the link, Shorts get the tags."),
      h("li", null, "Come back and tap Mark posted.")),
    h("p", { class: "hint small" }, "One pin a day and two or three Shorts a week bring readers to the site."))];
  for (const a of arts) {
    const todo = a.items.filter((i) => i.status !== "posted");
    const done = a.items.filter((i) => i.status === "posted");
    const making = S.studio.busy && a.run && a.run.status === "running";
    out.push(h("section", { class: "sec" },
      h("h2", null, a.title),
      making ? h("p", { class: "hint" }, `The Studio is making posts${a.run.step ? `: ${a.run.step}` : ""}.`) : null,
      !a.items.length && !making ? h("button", { type: "button", class: "btn block", disabled: S.studio.busy,
        onclick: () => act(() => api("/api/studio/make", { slug: a.slug }), "The Studio started. Posts are ready in about a minute.") }, "Make posts") : null,
      todo.map(postCard),
      done.length ? h("details", null, h("summary", { class: "hint" }, `${plural(done.length, "post")} already posted`), h("div", { class: "sec" }, done.map(postCard))) : null));
  }
  return out;
}

// ---------- Articles ----------

function renderArticles() {
  const d = S.data;
  const item = (a) => rowBtn(a.title, a.label, () => openArticle(a.slug));
  const topic = h("input", { type: "text", placeholder: "Topic, e.g. Best power station for a CPAP", maxlength: "200", "aria-label": "Topic" });
  const angle = h("input", { type: "text", placeholder: "Angle (optional)", maxlength: "500", "aria-label": "Angle" });
  const writerBusy = d.writer && d.writer.status === "running";
  return [
    sec("New article", h("div", { class: "card" }, topic, angle,
      h("button", { type: "button", class: "btn primary", disabled: writerBusy, onclick: () => {
        if (!topic.value.trim()) return toast("Give the article a topic.");
        act(() => api("/api/new-idea", { title: topic.value, angle: angle.value, write: true }), "The writer started. It goes to the checker when done.");
      } }, writerBusy ? "The writer is busy" : "Write it"),
      h("p", { class: "hint small" }, "Uses your Claude subscription. The checker reviews it before anything is published."))),
    d.held.length || d.review.length ? sec("Needs you", d.held.map(item), d.review.map(item)) : null,
    d.checking.length || d.in_progress.length || writerBusy ? sec("Working on it",
      writerBusy ? h("div", { class: "card" }, h("b", null, d.writer.title || "New article"), h("span", { class: "hint" }, d.writer.step || "Writing…")) : null,
      d.checking.map(item),
      d.in_progress.map((a) => a.status === "failed"
        ? h("div", { class: "card" }, h("b", null, a.title), h("span", { class: "hint" }, "The writer stopped."),
          h("button", { type: "button", class: "btn", disabled: writerBusy, onclick: () => act(() => api("/api/write", { topic_id: a.topic_id }), "Trying again.") }, "Try again"))
        : item(a))) : null,
    h("section", { class: "sec" }, h("div", { class: "sec-head" }, h("h2", null, "Live"),
      h("button", { type: "button", class: "btn small", onclick: () => {
        if (confirm("Email this week's newsletter to your subscribers now?"))
          act(() => api("/api/newsletter", {}), (r) => r.ok ? `Sent: ${r.subject}` : r.reason);
      } }, "Send newsletter")),
      d.live.length ? d.live.map(item) : h("p", { class: "hint" }, "Nothing published yet.")),
    d.ideas.length ? sec("Ideas", d.ideas.slice(0, 8).map((i) => h("div", { class: "card" }, h("b", null, i.title),
      i.summary ? h("span", { class: "hint" }, i.summary) : null,
      h("button", { type: "button", class: "btn", disabled: writerBusy, onclick: () => act(() => api("/api/write", { topic_id: i.id }), "The writer started.") }, "Write this")))) : null,
  ].filter(Boolean);
}

const STATUS = { published: ["green", "Live"], unpublished: ["gray", "Unpublished"], held: ["red", "Held"], needs_review: ["blue", "Ready for you"],
  approved: ["blue", "Approved"], checking: ["amber", "Checking"], draft: ["amber", "Being revised"], blocked: ["red", "Blocked"] };

async function openArticle(slug, quiet = false) {
  S.openSlug = slug;
  if (!quiet) { $("main").replaceChildren(h("p", { class: "hint" }, "Opening…")); window.scrollTo(0, 0); }
  try {
    S.article = await api(`/api/article?${q()}&slug=${encodeURIComponent(slug)}`);
  } catch (e) {
    if (e instanceof Unpaired) return lock();
    toast(e.message);
    S.openSlug = null;
    return render();
  }
  renderArticle();
}

function renderArticle() {
  const a = S.article, c = a.check, r = (c && c.report) || {};
  setConn();
  const [tone, label] = STATUS[a.status] || ["gray", a.status];
  const note = h("textarea", { placeholder: "What should change? e.g. Add the Jackery 1000 v2 and cite its spec page.", maxlength: "2000", "aria-label": "Changes" });
  const email = h("input", { type: "checkbox", id: "also-email" });
  const canPublish = ["needs_review", "approved", "held"].includes(a.status);
  const live = a.status === "published";
  const checker = c ? h("div", { class: "card" },
    h("div", { class: "sec-head" }, h("b", null, "Independent checker"),
      h("span", { class: `pill ${c.status === "passed" ? "green" : c.status === "running" ? "amber" : "red"}` },
        c.status === "passed" ? "Passed" : c.status === "running" ? "Checking" : c.status === "failed" ? "Failed" : "Couldn't finish")),
    c.status === "running" ? h("span", { class: "hint" }, c.step || "Re-checking every claim.") : null,
    r.claims_total !== undefined ? h("div", { class: r.claims_found === r.claims_total ? "ok-line" : "hint" }, `${r.claims_found} of ${r.claims_total} claims found on the cited pages`) : null,
    (r.reasons || []).slice(0, 6).map((x) => h("div", { class: "issue" }, x))) : null;
  $("main").replaceChildren(
    ...(S.offline ? [h("div", { class: "banner" }, "Your PC is offline. Changes need the PC on.")] : []),
    h("button", { type: "button", class: "back", onclick: () => { S.openSlug = null; S.article = null; render(); } }, "‹ Back"),
    h("div", null, h("span", { class: `pill ${tone}` }, label), " ", h("span", { class: "hint small" }, `${a.words.toLocaleString()} words`)),
    h("h1", { class: "art-title" }, a.title),
    live && S.data.pub.domain ? h("a", { href: `https://${S.data.pub.domain}/${a.slug}/`, target: "_blank", rel: "noopener" }, "Open on the site") : null,
    checker,
    h("section", { class: "sec" }, h("h2", null, "Actions"),
      canPublish ? h("div", { class: "card" },
        a.status === "held" ? h("div", { class: "issue" }, "This failed the checker. Publishing it skips the check.") : null,
        h("label", { class: "check", for: "also-email" }, email, "Also email subscribers now"),
        h("button", { type: "button", class: "btn primary", onclick: () => {
          if (confirm(`Publish "${a.title}" to the site${email.checked ? " and email it" : ""}?`))
            act(() => api("/api/publish", { slug: a.slug, targets: email.checked ? ["site", "newsletter"] : ["site"] }), "Published.");
        } }, "Publish")) : null,
      h("div", { class: "card" }, note,
        h("button", { type: "button", class: "btn", onclick: () => {
          if (!note.value.trim()) return toast("Say what should change.");
          act(() => api("/api/request-changes", { slug: a.slug, note: note.value }), live ? "The writer is on it. The live version stays up until the fix passes." : "The writer is on it.");
        } }, "Request changes")),
      h("div", { class: "btns" },
        a.status !== "checking" ? h("button", { type: "button", class: "btn", onclick: () => act(() => api("/api/check", { slug: a.slug }), "The checker started.") }, "Re-check") : null,
        live ? h("button", { type: "button", class: "btn", onclick: () => act(() => api("/api/studio/make", { slug: a.slug }), "The Studio started.") }, "Make new posts") : null,
        live ? h("button", { type: "button", class: "btn danger", onclick: () => {
          if (confirm(`Take "${a.title}" off the site?`)) act(() => api("/api/unpublish", { slug: a.slug }), "Unpublished.");
        } }, "Unpublish") : null)),
    h("section", { class: "sec" }, h("h2", null, "Article"), (() => { const b = h("div", { class: "body" }); b.innerHTML = a.html; return b; })()));
}

// ---------- Affiliates ----------

const OUTCOME = { approved: ["green", "Approved"], declined: ["red", "Declined"], needs_reply: ["amber", "Needs a reply"],
  registered: ["blue", "Registered"], account: ["gray", "Account"], other: ["gray", "Other"] };
const AFF = { not_applied: ["gray", "Not applied"], applied: ["blue", "Applied"], approved: ["green", "Approved"], rejected: ["red", "Rejected"] };

function programCard(p) {
  const status = h("select", { "aria-label": `${p.name} status` },
    Object.entries(AFF).map(([k, [, label]]) => h("option", { value: k, selected: p.status === k }, label)));
  const link = h("input", { type: "url", value: p.link || "", placeholder: "https://… your affiliate link", "aria-label": `${p.name} affiliate link` });
  const [tone, label] = AFF[p.status] || ["gray", p.status];
  return h("details", { class: "card" },
    h("summary", { class: "sec-head" }, h("b", null, p.name), h("span", { class: `pill ${tone}` }, label)),
    h("div", { class: "hint small" }, [p.commission, p.mentions ? `${plural(p.mentions.total, "mention")} in articles` : "", p.earned ? `$${p.earned.toFixed(2)} earned` : ""].filter(Boolean).join(" · ")),
    h("label", { class: "lbl" }, "Status", status),
    h("label", { class: "lbl" }, "Affiliate link (brand names in articles link here once Approved)", link),
    h("button", { type: "button", class: "btn primary", onclick: () => act(() => api("/api/affiliates/save", { program: { ...p, status: status.value, link: link.value.trim() } }), `${p.name} saved.`) }, "Save"),
    p.program_url ? h("a", { href: p.program_url, target: "_blank", rel: "noopener", class: "small" }, "Program page") : null);
}

function renderAffiliates() {
  const f = S.aff;
  if (!f) return [h("p", { class: "hint" }, "Loading…")];
  return [
    h("div", { class: "tiles" },
      h("div", { class: "tile" }, h("div", { class: "k" }, "Approved"), h("div", { class: "v" }, f.approved)),
      h("div", { class: "tile" }, h("div", { class: "k" }, "This month"), h("div", { class: "v" }, `$${f.earned_month.toFixed(2)}`)),
      h("div", { class: "tile" }, h("div", { class: "k" }, "Programs"), h("div", { class: "v" }, f.programs.length))),
    h("section", { class: "sec" }, h("div", { class: "sec-head" }, h("h2", null, "Inbox updates"),
      h("button", { type: "button", class: "btn small", onclick: () => act(() => api("/api/affiliates/check-inbox", {}), "Checked.") }, "Check now")),
      f.inbox.length ? f.inbox.slice(0, 15).map((u) => {
        const [tone, label] = OUTCOME[u.outcome] || OUTCOME.other;
        return h("div", { class: "card" },
          h("div", { class: "sec-head" }, h("b", null, u.program || u.network || "Affiliate email"), h("span", { class: `pill ${tone}` }, label)),
          h("div", null, u.subject), h("div", { class: "hint small" }, when(u.received_at)),
          u.link ? h("a", { href: u.link, target: "_blank", rel: "noopener", class: "small" }, "Open in Gmail") : null);
      }) : h("p", { class: "hint" }, "No affiliate emails yet. The cloud check looks every 2 hours.")),
    sec("Programs", f.programs.map(programCard)),
  ];
}

// ---------- pairing and settings ----------

function lock() {
  S.key = null;
  store.set("lc-hub-key", null);
  document.body.classList.add("locked");
  $("conn").className = "chip";
  $("conn").textContent = "Not paired";
  const code = h("input", { class: "code-in", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6", placeholder: "000000", "aria-label": "Pairing code" });
  const name = h("input", { type: "text", value: "iPhone", maxlength: "60", "aria-label": "Name for this phone" });
  const go = async () => {
    try {
      const r = await api("/hub/pair", { code: code.value.trim(), name: name.value.trim() });
      S.key = r.token;
      store.set("lc-hub-key", r.token);
      document.body.classList.remove("locked");
      toast("Paired. Welcome to Letter Center.");
      await start();
    } catch (e) { toast(e.message); }
  };
  $("main").replaceChildren(h("div", { class: "pair" },
    h("h1", null, "Pair this phone"),
    h("p", { class: "hint" }, "On the PC, open Letter Center, click Phone, then Show a pairing code. Enter it here."),
    code, h("label", { class: "lbl" }, "Name for this phone", name),
    h("button", { type: "button", class: "btn primary block", onclick: go }, "Pair"),
    h("p", { class: "hint small" }, "Add this page to your Home Screen first (Share, then Add to Home Screen) and pair from there, so the Home Screen app stays signed in.")));
}

function settings() {
  if (!S.key) return;
  const pubs = (S.device && S.device.pubs) || [];
  $("main").replaceChildren(
    h("button", { type: "button", class: "back", onclick: () => render() }, "‹ Back"),
    h("h1", { class: "art-title" }, "Settings"),
    pubs.length > 1 ? h("label", { class: "lbl" }, "Publication",
      h("select", { onchange: (e) => { S.pub = e.target.value; store.set("lc-hub-pub", S.pub); S.data = null; refresh(true); } },
        pubs.map((p) => h("option", { value: p.slug, selected: p.slug === S.pub }, p.name)))) : null,
    h("div", { class: "card" }, h("b", null, S.device ? S.device.name : "This phone"),
      h("span", { class: "hint" }, "Paired with Letter Center on your PC, reached privately through Tailscale."),
      h("button", { type: "button", class: "btn danger", onclick: () => {
        if (confirm("Unpair this phone? You'll need a new code from the PC to connect again."))
          api("/api/hub/forget", {}).catch(() => {}).finally(lock);
      } }, "Unpair this phone")),
    h("p", { class: "hint small" }, S.savedAt ? `Last update from the PC: ${when(S.savedAt)}` : ""));
}

async function start() {
  try {
    S.device = await api("/api/hub/me");
    S.pub = store.get("lc-hub-pub") || (S.device.pubs[0] && S.device.pubs[0].slug);
  } catch (e) {
    if (e instanceof Unpaired) return lock();
    S.offline = true;
  }
  await refresh(true);
}

// ---------- start ----------

for (const b of document.querySelectorAll("#tabs button")) b.addEventListener("click", () => setTab(b.dataset.tab));
$("settings").addEventListener("click", settings);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S.key) refresh(); });
setInterval(() => { if (!document.hidden && S.key) refresh(); }, 30000);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

S.key = store.get("lc-hub-key");
if (S.key) {
  try { Object.assign(S, JSON.parse(store.get("lc-hub-cache") || "null") || {}); } catch { /* no cache */ }
  render();
  start();
} else {
  lock();
}
