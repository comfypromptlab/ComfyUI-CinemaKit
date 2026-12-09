// CinemaKit Take Compare — the review screen inside the node.
// GPL-3.0. Written for CinemaKit; see THIRD_PARTY_NOTICES.md for prior art.
//
// Every take arrives as a numbered run of preview frames, so "in sync" is
// exact: all takes show the frame for the same moment, always. There is no
// <video> element and nothing to drift.

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE = "CinemaKitTakeCompare";
const STUDIO_URL = "https://comfypromptlab.tech/"; // opened only when the user presses the button

// The free ComfyPromptLab account that unlocks Sounds, the mixer and Export.
// This is the only place CinemaKit talks to the internet, and only when the
// user presses a button in the sign-in box. The key is a publishable key:
// it is meant to be public and grants nothing by itself.
const ACCOUNT = {
  url: "https://bbsuopvijcpopppesixo.supabase.co",
  key: "sb_publishable_sV09nGcZngbT4zn7oEjwmA_rEvioHLx",
  store: "cinemakit.account",
  privacy: "https://comfypromptlab.com/privacy",
  terms: "https://comfypromptlab.com/terms",
};
function account() {
  try {
    const a = JSON.parse(localStorage.getItem(ACCOUNT.store) || "null");
    return a && typeof a.email === "string" && a.email ? a : null;
  } catch {
    return null;
  }
}
async function accountCall(path, body, token, method = "POST") {
  const headers = { apikey: ACCOUNT.key, "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  let r;
  try {
    r = await fetch(`${ACCOUNT.url}/auth/v1/${path}`, { method, headers, body: JSON.stringify(body || {}), credentials: "omit", cache: "no-store" });
  } catch {
    throw new Error("Could not reach ComfyPromptLab. Check your internet connection and try again.");
  }
  let d = {};
  try {
    d = await r.json();
  } catch {}
  if (!r.ok) throw new Error(String(d.msg || d.error_description || d.message || d.error || `The sign-in service answered ${r.status}.`).slice(0, 200));
  return d;
}
// After a successful sign-in: note the consent on the account, end the
// session at the service, and keep only the email on this computer. No
// token is stored, because CinemaKit has no further use for one.
async function accountKeep(session, email, news) {
  const token = session?.access_token;
  if (token) {
    const data = { cinemakit: true };
    if (news) Object.assign(data, { marketing_opt_in: true, marketing_opt_in_at: new Date().toISOString(), marketing_opt_in_source: "cinemakit" });
    try {
      await accountCall("user", { data }, token, "PUT");
    } catch {}
    try {
      await accountCall("logout?scope=local", {}, token);
    } catch {}
  }
  localStorage.setItem(ACCOUNT.store, JSON.stringify({ email: String(session?.user?.email || email), since: new Date().toISOString() }));
}
const TAKE_COLORS = ["#f08c2a", "#4895ef", "#46c078", "#c77dff"];
const OK = "#46c078";
const WARN = "#f0a030";
const BAD = "#e5484d";
const ACCENT = "#f08c2a";
const WIDE = 1000; // px: at this width the full review layout appears
const MODES = [
  ["grid", "Grid", "G"],
  ["row", "Side by side", "S"],
  ["wipe", "Wipe", "W"],
  ["diff", "Differences", "D"],
  ["solo", "Solo", "O"],
];
const KINDS = {
  black: "Black frames",
  duplicate: "Duplicate frames",
  frozen: "Frozen frames",
  flicker: "Exposure flicker",
  blur: "Blur",
  fade: "Fade",
  timestamp: "Timestamps",
  audio: "Audio",
  "scene-change": "Scene change",
};
const REPORT = ["black", "duplicate", "frozen", "flicker", "blur", "timestamp"];

const SPEAKER =
  '<svg viewBox="0 0 16 16"><path d="M2 6h3l4-3v10l-4-3H2z"/><path d="M11 5.2a4 4 0 0 1 0 5.6M12.6 3.4a6.4 6.4 0 0 1 0 9.2" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
const SPEAKER_OFF =
  '<svg viewBox="0 0 16 16"><path d="M2 6h3l4-3v10l-4-3H2z"/><path d="M11.2 6l3.4 4M14.6 6l-3.4 4" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
const CHANNELS = {
  rgb: null,
  red: "1 0 0 0 0  1 0 0 0 0  1 0 0 0 0  0 0 0 1 0",
  green: "0 1 0 0 0  0 1 0 0 0  0 1 0 0 0  0 0 0 1 0",
  blue: "0 0 1 0 0  0 0 1 0 0  0 0 1 0 0  0 0 0 1 0",
  luma: ".2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  0 0 0 1 0",
};
let LOOKS = 0; // every look gets a new filter id, so a canvas never reuses a stale one

const CSS = `
.ck { --bg:#0e0e10; --panel:#17171a; --raise:#1f1f23; --line:#2b2b31;
  --ink:#f0efe9; --dim:#9a9a92; --accent:${ACCENT};
  display:flex; flex-direction:column; width:100%; height:100%; min-height:0;
  background:var(--bg); color:var(--ink); border-radius:10px; gap:8px;
  padding:8px; font:12px/1.35 system-ui,"Segoe UI",sans-serif; overflow:hidden;
  outline:none; box-sizing:border-box; user-select:none; }
.ck:fullscreen { border-radius:0; padding:12px; gap:10px; }
.ck.ck-max { position:fixed !important; inset:0 !important; z-index:100000;
  width:100vw !important; height:100vh !important; transform:none !important;
  border-radius:0; padding:12px; gap:10px; }
.ck * { box-sizing:border-box; }
.ck-head { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.ck-brand { display:flex; align-items:center; gap:8px; margin-right:6px; }
.ck-logo { width:26px; height:26px; flex:none; }
.ck-name { font-size:15px; font-weight:700; letter-spacing:.2px; }
.ck-name span { color:var(--accent); }
.ck-sub { color:var(--dim); font-size:10.5px; margin-top:-2px; }
.ck-seg { display:flex; background:var(--panel); border:1px solid var(--line);
  border-radius:8px; padding:2px; gap:2px; }
.ck-btn { background:transparent; color:var(--dim); border:1px solid transparent;
  border-radius:6px; padding:4px 10px; font:inherit; cursor:pointer;
  white-space:nowrap; }
.ck-btn:hover { color:var(--ink); }
.ck-btn.on { color:#1a1206; background:var(--accent); font-weight:600; }
.ck-btn.line { border-color:var(--line); }
.ck-btn.line:hover { border-color:#4a4a52; }
.ck-btn.icon { min-width:32px; text-align:center; padding:4px 6px; }
.ck-btn svg { width:14px; height:14px; display:block; margin:auto; fill:currentColor; }
.ck-gap { flex:1; }
.ck-bottom .ck-title { cursor:pointer; }
.ck-chev { color:var(--dim); margin-left:auto; font-size:10px; }
.ck.ck-fold .ck-bottom .ck-body { display:none; }
.ck-read { color:var(--dim); font-variant-numeric:tabular-nums; white-space:nowrap; }
.ck-read b { color:var(--ink); font-weight:600; }
.ck-read i { font-style:normal; color:var(--accent); margin-left:8px; }
.ck-look { display:none; align-items:center; gap:10px; flex-wrap:wrap;
  background:var(--panel); border:1px solid var(--line); border-radius:8px;
  padding:6px 10px; color:var(--dim); }
.ck-look.on { display:flex; }
.ck-look, .ck-sounds { flex-shrink:0; }
.ck-sounds { display:none; flex-direction:column; gap:6px; background:var(--panel);
  border:1px solid var(--line); border-radius:8px; padding:6px 10px; color:var(--dim); }
.ck-sounds.on { display:flex; }
.ck-sounds .bar { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.ck-sounds input[type=search], .ck-sounds select { background:var(--bg); color:var(--ink);
  border:1px solid var(--line); border-radius:6px; padding:3px 7px; font:inherit; }
.ck:not(.ck-max) { position:relative; }
.ck-ask { position:absolute; inset:0; z-index:50; display:flex; align-items:center; justify-content:center;
  background:rgba(0,0,0,0.55); }
.ck-ask > div { background:var(--panel); border:1px solid var(--accent); border-radius:12px; max-height:calc(100% - 24px); overflow:auto; box-sizing:border-box;
  padding:18px 20px; max-width:440px; color:var(--ink); box-shadow:0 12px 40px rgba(0,0,0,0.6); }
.ck-ask h4 { margin:0 0 8px; font-size:15px; }
.ck-ask p { margin:0 0 10px; color:var(--dim); line-height:1.45; }
.ck-ask ul { margin:0 0 12px; padding-left:18px; color:var(--ink); line-height:1.5; }
.ck-ask .row { display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap; }
.ck-ask label { display:block; margin:0 0 8px; color:var(--dim); font-size:12px; }
.ck-ask input[type=email], .ck-ask input[type=password], .ck-ask input[type=text] { display:block; width:100%; box-sizing:border-box;
  margin-top:3px; padding:7px 9px; background:var(--bg); color:var(--ink); border:1px solid var(--line); border-radius:6px; font:inherit; }
.ck-ask label.tick { display:flex; gap:8px; align-items:flex-start; color:var(--ink); line-height:1.35; }
.ck-ask .fine { font-size:11px; color:var(--dim); margin:10px 0 0; }
.ck-ask .fine a { color:var(--accent); cursor:pointer; text-decoration:underline; }
.ck-ask .err { color:#ff8a7a; min-height:1.2em; margin:0 0 8px; }
.ck-mixer { display:none; gap:28px; flex-wrap:wrap; align-items:flex-start; padding:8px 4px 4px;
  border-top:1px solid var(--line); }
.ck-mixer.on { display:flex; }
.ck-strip { display:flex; flex-direction:column; gap:3px; min-width:128px; }
.ck-strip b { color:var(--ink); font-weight:600; text-transform:capitalize; }
.ck-strip .lv { display:flex; align-items:center; gap:6px; }
.ck-strip .lv span { min-width:36px; color:var(--ink); font-variant-numeric:tabular-nums; }
.ck-strip label { display:flex; align-items:center; gap:5px; cursor:pointer; }
.ck-chips { display:flex; gap:6px; flex-wrap:wrap; }
.ck-chips button { background:var(--bg); color:var(--ink); border:1px solid var(--line);
  border-radius:7px; padding:3px 10px; font:inherit; cursor:pointer; text-transform:capitalize; }
.ck-chips button.on { background:var(--accent); border-color:var(--accent); color:#16161a; font-weight:600; }
.ck-sound-list { display:flex; flex-direction:column; max-height:188px; overflow:auto; }
.ck-sound { display:grid; grid-template-columns:30px minmax(120px,1.2fr) minmax(80px,1fr) 44px 28px;
  align-items:center; gap:10px; padding:5px 4px; border-bottom:1px solid var(--line);
  color:var(--ink); cursor:grab; user-select:none; }
.ck-sound:hover { background:rgba(255,255,255,0.04); }
.ck-sound button { width:26px; height:26px; border-radius:50%; background:var(--bg);
  border:1px solid var(--line); color:var(--accent); cursor:pointer; font:inherit; padding:0; line-height:1; }
.ck-sound button:hover { border-color:var(--accent); }
.ck-sound .who b { display:block; font-weight:600; }
.ck-sound .who span { color:var(--dim); font-size:11px; text-transform:capitalize; }
.ck-sound svg { width:100%; height:26px; }
.ck-sound small { color:var(--dim); font-variant-numeric:tabular-nums; text-align:right; }
.ck-look label { display:flex; align-items:center; gap:6px; white-space:nowrap; }
.ck-look output { color:var(--ink); min-width:44px; font-variant-numeric:tabular-nums; }
.ck input[type=range] { accent-color:var(--accent); height:14px; cursor:pointer; }
.ck-vol { width:70px; }
.ck-panel { background:var(--panel); border:1px solid var(--line);
  border-radius:9px; display:flex; flex-direction:column; min-width:0; min-height:0; }
.ck-title { padding:7px 10px 6px; font-weight:600; display:flex; gap:8px;
  align-items:baseline; white-space:nowrap; overflow:hidden; }
.ck-title small { color:var(--dim); font-weight:400; font-size:11px;
  overflow:hidden; text-overflow:ellipsis; }
.ck-top { display:flex; gap:8px; flex:1; min-height:140px; }
.ck-top .ck-panel { flex:1; }
.ck-main { display:none; }
.ck.wide .ck-main { display:flex; flex:1.25; }
.ck-view { position:relative; flex:1; min-height:80px; margin:0 6px 6px;
  border-radius:6px; overflow:hidden; background:#000; }
.ck-view canvas { position:absolute; inset:0; width:100%; height:100%; display:block; }
.ck-empty { position:absolute; inset:0; display:flex; align-items:center;
  justify-content:center; text-align:center; color:var(--dim); padding:20px; }
.ck-trans { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
.ck-tl { flex:none; }
.ck-time { position:relative; margin:0 6px 6px; cursor:pointer; }
.ck-time canvas { width:100%; height:100%; display:block; }
.ck-note { min-height:18px; padding:0 4px; color:var(--dim); white-space:nowrap;
  overflow:hidden; text-overflow:ellipsis; }
.ck-note b { color:var(--ink); font-weight:600; }
.ck-bottom { display:flex; gap:8px; flex:none; }
.ck-bottom .ck-panel { flex:1; }
.ck-meta, .ck-report { display:none; }
.ck.wide .ck-meta, .ck.wide .ck-report { display:flex; }
.ck-body { padding:0 10px 9px; display:flex; flex-direction:column; gap:5px; min-height:0; }
.ck-prompt { background:var(--raise); border-radius:6px; padding:6px 8px;
  color:var(--ink); max-height:52px; overflow:auto; white-space:normal;
  user-select:text; }
.ck-kv { display:grid; grid-template-columns:auto 1fr auto 1fr; gap:3px 10px; }
.ck-kv span:nth-child(odd) { color:var(--dim); }
.ck-kv span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.ck-flag { border-radius:6px; padding:5px 8px; font-weight:600; display:flex;
  gap:6px; align-items:center; }
.ck-flag.ok { background:rgba(70,192,120,.12); color:${OK}; }
.ck-flag.warn { background:rgba(240,160,48,.12); color:${WARN}; }
.ck-flag.off { background:var(--raise); color:var(--dim); font-weight:400; }
.ck-checks { display:grid; grid-template-columns:1fr 1fr; gap:3px 14px; }
.ck-check { display:flex; gap:6px; align-items:center; white-space:nowrap; }
.ck-check i { font-style:normal; width:12px; text-align:center; }
.ck-check em { font-style:normal; color:var(--dim); margin-left:auto; }
.ck-table { width:100%; border-collapse:collapse; }
.ck-table th { text-align:left; color:var(--dim); font-weight:400; padding:2px 6px; }
.ck-table td { padding:4px 6px; white-space:nowrap; }
.ck-table tr.row { cursor:pointer; }
.ck-table tr.row:hover td { background:var(--raise); }
.ck-table tr.focus td { background:rgba(240,140,42,.16); }
.ck-table tr.focus td:first-child { border-radius:6px 0 0 6px; }
.ck-table tr.focus td:last-child { border-radius:0 6px 6px 0; }
.ck-table .num { font-variant-numeric:tabular-nums; }
.ck-table .issues { max-width:190px; overflow:hidden; text-overflow:ellipsis; }
.ck-dot { display:inline-block; width:9px; height:9px; border-radius:3px;
  margin-right:6px; vertical-align:baseline; }
.ck-star { background:none; border:0; color:#56565e; font-size:15px;
  line-height:1; cursor:pointer; padding:0 2px; }
.ck-star:hover, .ck-star.on { color:var(--accent); }
`;

const LOGO = `<svg class="ck-logo" viewBox="0 0 32 32" aria-hidden="true">
<rect x="3" y="12" width="26" height="17" rx="3" fill="${ACCENT}"/>
<rect x="6" y="16" width="20" height="10" rx="1.5" fill="#1a1206"/>
<path d="M3 11 L27 4 L28.5 8.5 L4.5 15.5 Z" fill="#f4f1ea"/>
<path d="M8 9.6 l3.2 3.4 M14 7.8 l3.2 3.4 M20 6.1 l3.2 3.4" stroke="#1a1206" stroke-width="2.2"/>
<path d="M14 18.5 v5 l4.6 -2.5 Z" fill="${ACCENT}"/></svg>`;

const svg = (d) => `<svg viewBox="0 0 16 16" aria-hidden="true">${d}</svg>`;
const ICON = {
  first: svg('<path d="M3 3h2v10H3zM13 3v10L6 8z"/>'),
  back: svg('<path d="M11 3v10L4 8z"/>'),
  play: svg('<path d="M4 2.5v11l9-5.5z"/>'),
  pause: svg('<path d="M4 3h3v10H4zM9 3h3v10H9z"/>'),
  next: svg('<path d="M5 3v10l7-5z"/>'),
  last: svg('<path d="M11 3h2v10h-2zM3 3v10l7-5z"/>'),
  loop: svg(
    '<path d="M3 8a5 5 0 0 1 8.6-3.4M13 8a5 5 0 0 1-8.6 3.4" fill="none" stroke="currentColor" stroke-width="1.6"/>' +
      '<path d="M12.4 1.6v3.8H8.6zM3.6 14.4v-3.8h3.8z"/>'
  ),
};

function injectCss() {
  if (document.getElementById("ck-style")) return;
  const s = document.createElement("style");
  s.id = "ck-style";
  s.textContent = CSS;
  document.head.appendChild(s);
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function esc(text) {
  return String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function timecode(seconds, places = 2) {
  const s = Math.max(seconds, 0);
  const m = Math.floor(s / 60);
  return `${m}:${(s - m * 60).toFixed(places).padStart(places + 3, "0")}`;
}

function pad2(n) {
  return String(n).padStart(2, "0");
}

class Take {
  constructor(data) {
    Object.assign(this, data);
    this.images = new Array(this.count).fill(null);
    this.step = this.stride / (this.fps || 24); // seconds per preview frame
    this.color = TAKE_COLORS[(this.take - 1) % TAKE_COLORS.length];
    this.cuts = this.cuts || [];
    this.wave = this.wave || [];
    this.findings = this.findings || [];
    // findings that cover the whole clip are remarks, not places on a timeline
    this.spots = this.findings.filter((f) => f.end_frame - f.start_frame < this.frames - 1);
    this.warnings = this.findings.filter((f) => f.level === "warning");
  }
  url(i) {
    const name = `${this.prefix}${String(i).padStart(5, "0")}.${this.ext}`;
    return api.apiURL(
      `/view?filename=${encodeURIComponent(name)}` +
        `&subfolder=${encodeURIComponent(this.subfolder)}&type=${this.type}`
    );
  }
  get soundUrl() {
    if (!this.sound) return "";
    return api.apiURL(
      `/view?filename=${encodeURIComponent(this.sound)}` +
        `&subfolder=${encodeURIComponent(this.subfolder)}&type=${this.type}`
    );
  }
  get hasFull() {
    // worth asking for only when the take is larger than its preview frames
    return !!this.full && this.preview && this.width > this.preview[0];
  }
  fullUrl(i) {
    return api.apiURL(`/cinemakit/frame?take=${encodeURIComponent(this.prefix)}&frame=${i}`);
  }
  indexAt(seconds) {
    return Math.min(this.count - 1, Math.max(0, Math.round(seconds / this.step)));
  }
  get length() {
    return this.count * this.step;
  }
  get label() {
    return `Take ${pad2(this.take)}`;
  }
  get facts() {
    return `${this.width} × ${this.height}, ${Number(this.fps.toFixed(2))} FPS, ${this.duration.toFixed(2)}s`;
  }
  summary() {
    // the one line that goes on the take's badge
    if (!this.inspected) return { text: "Not inspected", color: "#9a9a92", ok: null };
    if (!this.warnings.length) return { text: "No issues", color: OK, ok: true };
    const counts = {};
    for (const f of this.warnings) counts[f.kind] = (counts[f.kind] || 0) + 1;
    const [kind, n] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    const more = Object.keys(counts).length - 1;
    return {
      text: `${KINDS[kind] || kind} (${n})${more ? ` +${more}` : ""}`,
      color: WARN,
      ok: false,
    };
  }
}

class Player {
  constructor(node) {
    this.node = node;
    this.takes = [];
    this.mode = "grid";
    this.pair = [0, 1]; // the two takes used by wipe and differences
    this.focus = 0;
    this.selected = 1;
    this.frame = 0; // position on the reference take
    this.playing = false;
    this.loop = true;
    this.speed = 1;
    this.wipe = 0.5;
    this.fill = true; // takes fill their block (cropped) instead of fitting inside it
    this.zoom = 1; // timeline magnification
    this.view0 = 0; // the second at the timeline's left edge
    this.rects = [];
    this.stars = [];
    this.marks = [];
    this.pending = [];
    this.loading = 0;
    this.wide = false;
    this.dirty = true;
    this.exposure = 0; // stops; view only
    this.gamma = 1; // view only
    this.channel = "rgb";
    this.look = ""; // canvas filter for the pictures, "" when neutral
    this.muted = false;
    this.volume = 1;
    this.audio = new Audio();
    this.audio.preload = "auto";
    this.heard = null; // the take whose sound is loaded
    this.added = null; // sound the user connected to the node
    this.marking = false; // drawing an area on the main picture
    this.region = null; // { take, frame, shapes: [[[x, y], ...]] } in fractions of the picture
    this.useAdded = true; // hear it instead of the takes' own sound
    this.build();
    this.observer = new ResizeObserver(() => this.resize());
    for (const box of [this.root, this.cmpView, this.mainView, this.time]) this.observer.observe(box);
    this.raf = requestAnimationFrame((t) => this.tick(t));
  }

  // ---------------------------------------------------------------- DOM
  build() {
    injectCss();
    const root = (this.root = el("div", "ck"));
    root.tabIndex = 0;

    const head = el("div", "ck-head");
    const brand = el("div", "ck-brand");
    brand.innerHTML =
      LOGO + `<div><div class="ck-name">Cinema<span>Kit</span></div><div class="ck-sub">Take Compare</div></div>`;
    const seg = el("div", "ck-seg");
    this.modeButtons = {};
    for (const [id, label, key] of MODES) {
      const b = el("button", "ck-btn", label);
      b.title = `${label} (${key})`;
      b.onclick = () => this.setMode(id);
      this.modeButtons[id] = b;
      seg.appendChild(b);
    }
    this.fillButton = el("button", "ck-btn line", "Fill");
    this.fillButton.onclick = () => {
      this.fill = !this.fill;
      this.sync();
    };
    this.pairLabel = el("span", "ck-read");
    this.pairButton = el("button", "ck-btn line", "Next pair");
    this.pairButton.title = "Choose which two takes are compared (P)";
    this.pairButton.onclick = () => this.nextPair();
    const full = (this.fullButton = el("button", "ck-btn line", "Full screen"));
    full.title = "Open the full review screen (F)";
    full.onclick = () => this.fullscreen();
    this.markButton = el("button", "ck-btn line", "Mark area");
    this.markButton.onclick = () => this.toggleMark();
    this.clearMarkButton = el("button", "ck-btn line", "Clear marks");
    this.clearMarkButton.onclick = () => {
      this.region = null;
      this.saveRegion();
    };
    this.markNote = el("span", "ck-read");
    this.lookButton = el("button", "ck-btn line", "Color");
    this.lookButton.title = "Exposure, gamma and single channels, for looking only (C)";
    this.lookButton.onclick = () => this.toggleLook();
    this.accountButton = el("button", "ck-btn line", "Sign in");
    this.accountButton.onclick = () => (account() ? this.showAccount() : this.askSignIn());
    this.exportButton = el("button", "ck-btn line", "Export video");
    this.exportButton.title = "Save the starred take as a video file, with your color and sound as they are now";
    this.exportButton.onclick = () => this.askExport();
    this.enhanceButton = el("button", "ck-btn line", "Enhance");
    this.enhanceButton.title = "Upscale and sharpen a take: part of ComfyPromptLab Studio, coming soon";
    this.enhanceButton.onclick = () =>
      this.bubble(
        "Upscale and enhance: coming soon",
        [
          "Upscaling a take to a higher resolution, with detail and sharpness, is part of ComfyPromptLab Studio, the paid app from the makers of CinemaKit. It is not released yet.",
          "Everything in CinemaKit stays free: comparing takes, the quality checks, color, sounds, the mixer and export.",
        ],
        [],
        [
          ["Close", "", null],
          ["See Studio (opens your browser)", "on", () => window.open(STUDIO_URL, "_blank", "noopener,noreferrer")],
        ]
      );
    this.soundsButton = el("button", "ck-btn line", "Sounds");
    this.soundsButton.title = "A library of sound effects to place on the timeline (S)";
    this.soundsButton.onclick = () => this.toggleSounds();
    head.append(brand, seg, this.fillButton, this.pairLabel, this.pairButton, el("div", "ck-gap"), this.markNote, this.clearMarkButton, this.markButton, this.soundsButton, this.lookButton, this.enhanceButton, this.exportButton, this.accountButton, full);
    this.showSignedIn();
    this.buildSounds();

    // view-only colour controls: they change what you see, never the takes
    const look = (this.lookRow = el("div", "ck-look"));
    this.filterHost = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    this.filterHost.setAttribute("width", "0");
    this.filterHost.setAttribute("height", "0");
    this.filterHost.style.position = "absolute";
    const slider = (label, min, max, step, value, show, set) => {
      const wrap = el("label");
      const input = el("input");
      input.type = "range";
      Object.assign(input, { min, max, step, value });
      const out = el("output");
      const update = () => {
        set(Number(input.value));
        out.textContent = show(Number(input.value));
        this.setLook();
      };
      input.oninput = update;
      input.ondblclick = () => {
        input.value = value;
        update();
      };
      out.textContent = show(value);
      wrap.append(label, input, out);
      look.appendChild(wrap);
      return { input, out, show, value };
    };
    this.exposureSlider = slider("Exposure", -4, 4, 0.1, 0,
      (v) => `${v > 0 ? "+" : ""}${v.toFixed(1)} st`, (v) => (this.exposure = v));
    this.gammaSlider = slider("Gamma", 0.4, 2.5, 0.05, 1, (v) => v.toFixed(2), (v) => (this.gamma = v));
    const chans = el("div", "ck-seg");
    this.channelButtons = {};
    for (const [id, label] of [["rgb", "RGB"], ["red", "R"], ["green", "G"], ["blue", "B"], ["luma", "Luma"]]) {
      const b = el("button", "ck-btn", label);
      b.title = id === "rgb" ? "All channels" : `Show the ${id} channel as grey`;
      b.onclick = () => {
        this.channel = id;
        this.setLook();
      };
      this.channelButtons[id] = b;
      chans.appendChild(b);
    }
    const reset = el("button", "ck-btn line", "Reset");
    reset.onclick = () => this.resetLook();
    this.saveButton = el("button", "ck-btn line", "Save to output");
    this.saveButton.onclick = () => this.saveLook();
    this.lookNote = el("span", "");
    look.append(chans, reset, this.saveButton, this.lookNote, this.filterHost);

    const top = el("div", "ck-top");
    const main = (this.mainPanel = el("section", "ck-panel ck-main"));
    this.mainTitle = el("div", "ck-title");
    this.mainView = el("div", "ck-view");
    this.mainCanvas = el("canvas");
    this.mainView.appendChild(this.mainCanvas);
    main.append(this.mainTitle, this.mainView);

    const cmp = el("section", "ck-panel");
    const cmpTitle = el("div", "ck-title");
    cmpTitle.innerHTML = `Take Comparison <small>(Synchronized)</small>`;
    this.cmpView = el("div", "ck-view");
    this.canvas = el("canvas");
    this.empty = el(
      "div",
      "ck-empty",
      "Connect two to four takes and run the workflow. They will play here in frame sync."
    );
    this.cmpView.append(this.canvas, this.empty);
    cmp.append(cmpTitle, this.cmpView);
    top.append(main, cmp);

    const trans = el("div", "ck-trans");
    const icon = (text, title, fn) => {
      const b = el("button", "ck-btn line icon");
      b.innerHTML = text;
      b.title = title;
      b.onclick = fn;
      trans.appendChild(b);
      return b;
    };
    icon(ICON.first, "First frame (Home)", () => this.seek(0));
    icon(ICON.back, "Back one frame (Left)", () => this.stepBy(-1));
    this.playButton = icon(ICON.play, "Play or pause (Space)", () => this.toggle());
    icon(ICON.next, "Forward one frame (Right)", () => this.stepBy(1));
    icon(ICON.last, "Last frame (End)", () => this.seek(this.lastFrame));
    this.loopButton = icon(ICON.loop, "Loop playback (L)", () => {
      this.loop = !this.loop;
      this.sync();
    });
    this.speedButton = icon("1x", "Playback speed", () => {
      const steps = [1, 0.5, 0.25];
      this.speed = steps[(steps.indexOf(this.speed) + 1) % steps.length];
      this.sync();
    });
    this.soundButton = icon(SPEAKER, "Sound on or off (M)", () => this.toggleSound());
    this.addedButton = el("button", "ck-btn line", "");
    this.addedButton.onclick = () => {
      this.useAdded = !this.useAdded;
      if (this.playing) this.soundPlay();
      this.sync();
    };
    this.outButton = el("button", "ck-btn line", "");
    this.outButton.onclick = () => {
      const w = this.widget("audio_to_output");
      if (w) {
        w.value = !w.value;
        w.callback?.(w.value);
      }
      this.node.graph?.setDirtyCanvas?.(true, true);
      this.sync();
    };
    const nudge = (text, by, title) => {
      const b = el("button", "ck-btn line icon", text);
      b.title = title;
      b.onclick = (e) => this.setOffset(this.offset + by * (e.shiftKey ? 10 : 1) * this.frameTime);
      return b;
    };
    this.earlierButton = nudge("−", -1, "Your audio one frame earlier (Shift: ten frames) [,]");
    this.offsetLabel = el("span", "ck-read");
    this.offsetLabel.title = "Double-click to put your audio back at the start of the take";
    this.offsetLabel.ondblclick = () => this.setOffset(0);
    this.laterButton = nudge("+", 1, "Your audio one frame later (Shift: ten frames) [.]");
    this.lineButton = el("button", "ck-btn line", "Line up");
    this.lineButton.onclick = () => this.lineUp();
    trans.append(this.addedButton, this.earlierButton, this.offsetLabel, this.laterButton, this.lineButton, this.outButton);
    this.volumeSlider = el("input", "ck-vol");
    this.volumeSlider.type = "range";
    Object.assign(this.volumeSlider, { min: 0, max: 1, step: 0.05, value: 1, title: "Volume" });
    this.volumeSlider.oninput = () => {
      this.volume = Number(this.volumeSlider.value);
      this.muted = this.volume === 0;
      this.sync();
    };
    trans.appendChild(this.volumeSlider);
    this.note = el("div", "ck-note");
    this.note.style.flex = "1";
    this.readout = el("span", "ck-read");
    trans.append(this.note, this.readout);

    const tl = el("section", "ck-panel ck-tl");
    this.tlTitle = el("div", "ck-title");
    this.time = el("div", "ck-time");
    this.timeCanvas = el("canvas");
    this.time.appendChild(this.timeCanvas);
    tl.append(this.tlTitle, this.time);

    const bottom = el("div", "ck-bottom");
    const panel = (cls, title) => {
      const p = el("section", `ck-panel ${cls}`);
      const t = el("div", "ck-title");
      const body = el("div", "ck-body");
      t.title = "Show or hide these panels";
      t.onclick = () => {
        root.classList.toggle("ck-fold");
        this.sync();
        this.resize();
      };
      p.append(t, body);
      bottom.appendChild(p);
      return [t, body, title];
    };
    this.metaPanel = panel("ck-meta", "Take Metadata");
    this.reportPanel = panel("ck-report", "Quality Report");
    this.overPanel = panel("ck-over", "Takes Overview");

    root.append(head, this.lookRow, this.soundsRow, top, trans, tl, bottom);

    root.addEventListener("keydown", (e) => this.key(e));
    for (const type of ["pointerdown", "wheel", "dblclick", "contextmenu"]) {
      root.addEventListener(type, (e) => e.stopPropagation());
    }
    this.cmpView.addEventListener("pointerdown", (e) => this.viewDown(e));
    this.mainView.addEventListener("pointerdown", (e) => this.markDown(e));
    this.time.addEventListener("pointerdown", (e) => this.scrubDown(e));
    this.time.addEventListener("pointermove", (e) => this.hover(e));
    this.time.addEventListener("pointerleave", () => this.describe());
    this.time.addEventListener("wheel", (e) => this.wheel(e), { passive: false });
    for (const target of [this.time, this.mainView]) {
      target.addEventListener("dragover", (e) => {
        if (!this.dragSound) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      });
      target.addEventListener("drop", (e) => {
        if (!this.dragSound) return;
        e.preventDefault();
        e.stopPropagation();
        this.place(this.dragSound, target === this.time ? this.timeAt(e) : this.seconds);
        this.dragSound = null;
      });
    }
    this.time.addEventListener("dblclick", () => {
      this.zoom = 1;
      this.view0 = 0;
      this.sync();
    });
    document.addEventListener(
      "fullscreenchange",
      (this.onFull = () => this.fullLabel())
    );
    this.sync();
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.audio.pause();
    this.audio.removeAttribute("src");
    clearTimeout(this.sharpTimer);
    if (this.root.classList.contains("ck-max")) this.root.remove();
    this.observer.disconnect();
    document.removeEventListener("fullscreenchange", this.onFull);
    this.pending.length = 0;
    for (const t of this.takes) t.images.fill(null);
    this.takes = [];
    this.dead = true;
  }

  // --------------------------------------------------------------- data
  load(list, selected) {
    this.pending.length = 0;
    this.takes = (list || []).filter((t) => t && t.count > 0).map((t) => new Take(t));
    const added = (list || []).map((t) => t && t.added).find(Boolean);
    this.added = added
      ? {
          ...added,
          label: "your audio",
          length: added.duration,
          soundUrl: api.apiURL(
            `/view?filename=${encodeURIComponent(added.sound)}&subfolder=cinemakit&type=temp`
          ),
        }
      : null;
    this.empty.style.display = this.takes.length ? "none" : "flex";
    this.frame = 0;
    this.zoom = 1;
    this.view0 = 0;
    this.heatMap = null;
    this.audio.pause();
    this.audio.removeAttribute("src");
    this.heard = null;
    this.pair = [0, Math.min(1, this.takes.length - 1)];
    if (selected) this.selected = selected;
    const starred = this.takes.findIndex((t) => t.take === this.selected);
    this.focus = Math.max(0, starred);
    if (this.takes.length < 2) this.mode = "solo";
    else if (this.mode === "solo") this.mode = "grid";
    this.queueAround();
    this.resize();
    this.sync();
    this.sharpen();
  }

  get ref() {
    // the take with the finest time steps drives the frame counter
    let best = this.takes[0];
    for (const t of this.takes) if (t.step < best.step) best = t;
    return best;
  }
  get lastFrame() {
    if (!this.takes.length) return 0;
    return Math.max(0, Math.round(this.span / this.ref.step) - 1);
  }
  get span() {
    return this.takes.length ? Math.max(...this.takes.map((t) => t.length)) : 1;
  }
  get seconds() {
    return this.takes.length ? this.frame * this.ref.step : 0;
  }
  get current() {
    return this.takes[Math.min(this.focus, this.takes.length - 1)];
  }

  queueAround() {
    // load what is on screen first, then outward from it
    const order = [];
    for (const t of this.takes) {
      const at = t.indexAt(this.seconds);
      for (let d = 0; d < t.count; d++) {
        if (at + d < t.count) order.push([t, at + d, d]);
        if (d && at - d >= 0) order.push([t, at - d, d + 0.5]);
      }
    }
    order.sort((a, b) => a[2] - b[2]);
    this.pending = order.filter(([t, i]) => !t.images[i]);
    this.pump();
  }
  pump() {
    while (this.loading < 8 && this.pending.length) {
      const [t, i] = this.pending.shift();
      if (t.images[i]) continue;
      const img = new Image();
      t.images[i] = img;
      this.loading++;
      const done = () => {
        this.loading--;
        this.dirty = true;
        if (!this.dead) this.pump();
      };
      img.onload = done;
      img.onerror = done;
      img.src = t.url(i);
    }
  }
  ready(t, i) {
    const img = t.images[i];
    return img && img.complete && img.naturalWidth > 0 ? img : null;
  }
  nearest(t, i, reach = 12) {
    // while a frame is still loading, hold the closest one already here
    for (let d = 0; d < reach; d++) {
      const a = i - d >= 0 && this.ready(t, i - d);
      if (a) return a;
      const b = i + d < t.count && this.ready(t, i + d);
      if (b) return b;
    }
    return null;
  }
  frameOf(i) {
    const t = this.takes[i];
    if (!t) return null;
    const at = t.indexAt(this.seconds);
    if (!this.playing && t.sharp && t.sharp.index === at) return t.sharp.img;
    return this.nearest(t, at);
  }

  // ------------------------------------------------- full-size stills
  sharpen() {
    // once the picture has rested for a moment, fetch that frame at the
    // take's own size; playback and scrubbing stay on the light frames
    clearTimeout(this.sharpTimer);
    if (this.playing || this.dead) return;
    this.sharpTimer = setTimeout(() => {
      if (this.playing || this.dead) return;
      for (const t of this.takes) {
        if (!t.hasFull) continue;
        const index = t.indexAt(this.seconds);
        if ((t.sharp && t.sharp.index === index) || t.sharpWant === index) continue;
        t.sharpWant = index;
        const img = new Image();
        img.onload = () => {
          if (t.sharpWant !== index) return; // moved on meanwhile
          t.sharp = { index, img };
          this.readTime();
          this.dirty = true;
        };
        img.onerror = () => {
          if (t.sharpWant === index) t.sharpWant = null;
          t.full = false; // the server has forgotten this take: stop asking
        };
        img.src = t.fullUrl(index);
      }
    }, 220);
  }

  // -------------------------------------------------------------- look
  paint(g, img, ...where) {
    if (this.look) g.filter = this.look;
    g.drawImage(img, ...where);
    if (this.look) g.filter = "none";
  }
  setLook() {
    const neutral = this.exposure === 0 && this.gamma === 1 && this.channel === "rgb";
    this.filterHost.replaceChildren();
    if (neutral) this.look = "";
    else {
      const NS = "http://www.w3.org/2000/svg";
      const id = `ck-look-${++LOOKS}`;
      const f = document.createElementNS(NS, "filter");
      f.setAttribute("id", id);
      f.setAttribute("color-interpolation-filters", "sRGB");
      const transfer = (attrs) => {
        const t = document.createElementNS(NS, "feComponentTransfer");
        for (const c of ["R", "G", "B"]) {
          const fn = document.createElementNS(NS, `feFunc${c}`);
          for (const [k, v] of Object.entries(attrs)) fn.setAttribute(k, v);
          t.appendChild(fn);
        }
        f.appendChild(t);
      };
      if (CHANNELS[this.channel]) {
        const m = document.createElementNS(NS, "feColorMatrix");
        m.setAttribute("type", "matrix");
        m.setAttribute("values", CHANNELS[this.channel]);
        f.appendChild(m);
      }
      // exposure first (clipped at white), then gamma: the order a monitor
      // control would apply them in
      if (this.exposure !== 0) transfer({ type: "linear", slope: String(2 ** this.exposure) });
      if (this.gamma !== 1) transfer({ type: "gamma", exponent: String(1 / this.gamma) });
      this.filterHost.appendChild(f);
      this.look = `url(#${id})`;
    }
    this.heatMap = null;
    // kept with the workflow, so the view comes back as you left it
    if (this.node.properties) {
      this.node.properties.cinemakit_view = neutral
        ? undefined
        : { exposure: this.exposure, gamma: this.gamma, channel: this.channel };
    }
    this.sync();
  }
  recallLook() {
    const v = this.node.properties?.cinemakit_view;
    if (!v) return;
    this.exposure = Math.min(4, Math.max(-4, Number(v.exposure) || 0));
    this.gamma = Math.min(2.5, Math.max(0.4, Number(v.gamma) || 1));
    this.channel = v.channel in CHANNELS ? v.channel : "rgb";
    for (const [s, value] of [[this.exposureSlider, this.exposure], [this.gammaSlider, this.gamma]]) {
      s.input.value = value;
      s.out.textContent = s.show(value);
    }
    this.lookRow.classList.add("on");
    this.setLook();
    this.resize();
  }
  ended(g, t, rect, dpr) {
    // a shorter take holds its last frame while the others play on: say so
    if (this.takes.length < 2 || this.seconds < t.length - 1e-6) return;
    const [x, y, w, h] = rect;
    g.fillStyle = "rgba(0,0,0,0.55)";
    g.fillRect(x, y, w, h);
    g.font = `600 ${12 * dpr}px system-ui, sans-serif`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillStyle = "rgba(255,255,255,0.92)";
    g.fillText(`${t.label} ended at ${timecode(t.length)}`, x + w / 2, y + h / 2, w - 16 * dpr);
    g.textAlign = "left";
    g.textBaseline = "alphabetic";
  }
  widget(name) {
    return this.node.widgets?.find((x) => x.name === name);
  }
  get savedLook() {
    return [Number(this.widget("output_exposure")?.value ?? 0), Number(this.widget("output_gamma")?.value ?? 1)];
  }
  saveLook() {
    // write exposure and gamma to the node, so the next run grades the output
    for (const [name, value] of [["output_exposure", this.exposure], ["output_gamma", this.gamma]]) {
      const w = this.widget(name);
      if (w) {
        w.value = Math.round(value * 100) / 100;
        w.callback?.(w.value);
      }
    }
    this.node.graph?.setDirtyCanvas?.(true, true);
    this.sync();
  }
  resetLook() {
    this.exposure = 0;
    this.gamma = 1;
    this.channel = "rgb";
    for (const s of [this.exposureSlider, this.gammaSlider]) {
      s.input.value = s.value;
      s.out.textContent = s.show(s.value);
    }
    this.setLook();
  }
  toggleLook() {
    this.lookRow.classList.toggle("on");
    this.resize();
    this.sync();
  }

  // ------------------------------------------------------------- sound
  // ------------------------------------------------------------ export
  bubble(title, lines, list, buttons) {
    this.ask?.remove();
    const ask = (this.ask = el("div", "ck-ask"));
    const box = el("div");
    box.append(el("h4", "", title), ...lines.map((t) => el("p", "", t)));
    if (list.length) {
      const ul = el("ul");
      ul.append(...list.map((t) => el("li", "", t)));
      box.append(ul);
    }
    const row = el("div", "row");
    for (const [label, cls, act] of buttons) {
      const b = el("button", `ck-btn line ${cls}`, label);
      b.onclick = () => {
        ask.remove();
        act?.();
      };
      row.append(b);
    }
    box.append(row);
    ask.append(box);
    ask.addEventListener("pointerdown", (e) => e.stopPropagation());
    this.root.append(ask);
  }
  // ------------------------------------------------------------ account
  showSignedIn() {
    const a = account();
    this.accountButton.textContent = a ? "Account" : "Sign in";
    this.accountButton.title = a ? `Signed in as ${a.email}` : "A free ComfyPromptLab account unlocks Sounds, the mixer and Export video";
  }
  showAccount() {
    const a = account();
    this.bubble("Your ComfyPromptLab account", [`Signed in as ${a.email}. Sounds, the mixer and Export video are unlocked on this computer.`], [], [
      ["Close", "", null],
      [
        "Sign out",
        "",
        () => {
          localStorage.removeItem(ACCOUNT.store);
          for (const n of app.graph?._nodes || []) n.ckPlayer?.showSignedIn?.();
        },
      ],
    ]);
  }
  // Run `then` if signed in; otherwise ask, and run it after a sign-in.
  unlocked(then) {
    if (account()) return true;
    this.askSignIn(then);
    return false;
  }
  askSignIn(then) {
    this.pause();
    this.ask?.remove();
    const ask = (this.ask = el("div", "ck-ask"));
    const box = el("div");
    const err = el("p", "err");
    const field = (label, type, auto) => {
      const l = el("label", "", label);
      const i = el("input");
      i.type = type;
      i.autocomplete = auto;
      l.append(i);
      return [l, i];
    };
    const [mailL, mail] = field("Email", "email", "email");
    const [passL, pass] = field("Password", "password", "current-password");
    const [codeL, code] = field("The code from the email", "text", "one-time-code");
    codeL.style.display = "none";
    const tickL = el("label", "tick");
    const tick = el("input");
    tick.type = "checkbox";
    tickL.append(tick, el("span", "", "Email me ComfyPromptLab news and offers. Optional; you can unsubscribe at any time."));
    const row = el("div", "row");
    const button = (label, cls, act) => {
      const b = el("button", `ck-btn line ${cls}`, label);
      b.onclick = async () => {
        err.textContent = "";
        for (const x of row.children) x.disabled = true;
        try {
          await act();
        } catch (e) {
          err.textContent = e.message || String(e);
        }
        for (const x of row.children) x.disabled = false;
      };
      return b;
    };
    const need = (password) => {
      const email = mail.value.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new Error("Enter your email address.");
      if (password && pass.value.length < 8) throw new Error("The password needs at least 8 characters.");
      return email;
    };
    const done = async (session, email) => {
      await accountKeep(session, email, tick.checked);
      ask.remove();
      for (const n of app.graph?._nodes || []) n.ckPlayer?.showSignedIn?.();
      then?.();
    };
    const meta = () => ({ source: "cinemakit", ...(tick.checked ? { marketing_opt_in: true, marketing_opt_in_at: new Date().toISOString(), marketing_opt_in_source: "cinemakit" } : {}) });
    let waiting = false; // a code has been emailed
    const signIn = button("Sign in", "on", async () => {
      // After "Create free account" the password stays on screen: a code confirms the new address, and
      // an empty code box means the address was confirmed by the email's link, so the password signs in.
      if (waiting && !(waiting === "new" && !code.value.trim())) {
        const email = need(false);
        const token = code.value.trim();
        if (!/^\d{6,8}$/.test(token)) throw new Error("Enter the code from the email.");
        let session;
        try {
          session = await accountCall("verify", { type: "email", email, token });
        } catch (e) {
          if (waiting !== "new") throw e;
          session = await accountCall("verify", { type: "signup", email, token }); // older account services
        }
        return done(session, email);
      }
      const email = need(true);
      await done(await accountCall("token?grant_type=password", { email, password: pass.value }), email);
    });
    const create = button("Create free account", "", async () => {
      const email = need(true);
      const d = await accountCall("signup", { email, password: pass.value, data: meta() });
      if (d.access_token) return done(d, email);
      waiting = "new";
      codeL.style.display = "";
      create.style.display = "none";
      byCode.textContent = "Send the code again";
      err.style.color = "var(--ink)";
      err.textContent = "Almost there. We emailed you a code: type it here and press Sign in. If the email has a link instead, open it, then press Sign in.";
      code.focus();
    });
    const byCode = button("Email me a code instead", "", async () => {
      const email = need(false);
      await accountCall("otp", { email, create_user: true, data: meta() });
      waiting = "code";
      passL.style.display = "none";
      codeL.style.display = "";
      create.style.display = "none";
      byCode.textContent = "Send the code again";
      err.style.color = "var(--ink)";
      err.textContent = "We sent a sign-in email. Type the code from it here. If the email has only a link, use a password instead.";
      code.focus();
    });
    const cancel = button("Not now", "", async () => ask.remove());
    row.append(cancel, byCode, create, signIn);
    const fine = el("p", "fine");
    const link = (text, url) => {
      const a = el("a", "", text);
      a.onclick = () => window.open(url, "_blank", "noopener,noreferrer");
      return a;
    };
    fine.append("Your email goes to ComfyPromptLab, and nothing else leaves your computer: no video, no workflow, no usage data. ", link("Privacy", ACCOUNT.privacy), " · ", link("Terms", ACCOUNT.terms));
    box.append(
      el("h4", "", "Sign in to use sounds and export"),
      el("p", "", "Comparing takes, the quality checks and color are free with no account. Sounds, the mixer and Export video need a free ComfyPromptLab account. You sign in once on this computer."),
      mailL,
      passL,
      codeL,
      tickL,
      err,
      row,
      fine
    );
    ask.append(box);
    for (const type of ["pointerdown", "keydown", "keyup", "wheel"]) ask.addEventListener(type, (e) => e.stopPropagation());
    this.root.append(ask);
    mail.focus();
  }

  askExport() {
    if (!this.takes.length) return;
    if (!this.unlocked(() => this.askExport())) return;
    this.pause();
    const pick = this.takes.find((t) => t.take === this.selected) || this.takes[0];
    const added = !!this.widget("audio_to_output")?.value && this.added;
    const settings = [
      `Take: ${pick.label}, the starred one`,
      this.exposure === 0 && this.gamma === 1 ? "Color: unchanged" : `Color: exposure ${this.exposure > 0 ? "+" : ""}${this.exposure.toFixed(2)}, gamma ${this.gamma.toFixed(2)}`,
      added ? "Sound: your connected audio in place of the take's own" : `Sound: the take's own audio at ${Math.round(this.mix.take * 100)}%`,
      this.cues.length ? `Placed sounds: ${this.cues.length}, at the mixer levels shown${Object.values(this.mix.tracks).some((t) => t.duck) ? ", with ducking" : ""}` : "Placed sounds: none",
    ];
    if (this.channel !== "rgb") settings.push("The single-channel view is for looking only and is not exported");
    this.bubble(
      "Do you like your audio and color settings?",
      ["This will export exactly as you have it right now. If you don't like something, click Reset to clear it. The original take is not changed."],
      settings,
      [
        ["Cancel", "", null],
        ["Reset color and sounds", "", () => this.resetAll()],
        ["Export", "on", () => this.exportNow()],
      ]
    );
  }
  setWidget(name, value) {
    const w = this.widget(name);
    if (!w) return;
    w.value = value;
    w.callback?.(value);
  }
  exportNow() {
    this.saveLook(); // the color as it looks now goes out
    if (this.cues.length) this.setWidget("sounds_to_output", true);
    this.setWidget("export", String(Date.now()));
    this.exportButton.textContent = "Exporting...";
    this.exportButton.disabled = true;
    app.queuePrompt(0);
  }
  exportFailed(why) {
    if (!this.exportButton.disabled) return; // no export of ours was running
    this.setWidget("export", "");
    this.exportButton.textContent = "Export video";
    this.exportButton.disabled = false;
    this.bubble("The export did not finish", ["No video file was written, and your take is unchanged.", why || "The run stopped before the file was saved."], [], [["OK", "on", null]]);
  }
  exported(where) {
    this.setWidget("export", ""); // one file per press
    this.exportButton.textContent = "Export video";
    this.exportButton.disabled = false;
    this.bubble("Exported", ["Your video is saved in ComfyUI's output folder:"], [`output/${where}`], [["OK", "on", null]]);
  }
  resetAll() {
    this.resetLook();
    this.saveLook();
    this.stopCues();
    this.cues = [];
    this.pickedCue = -1;
    this.mix = { take: 1, duck: 0.6, tracks: {} };
    this.setWidget("sounds_to_output", false);
    this.saveMix();
    this.saveCues();
  }

  // ------------------------------------------------------------ sounds
  buildSounds() {
    this.cues = []; // sounds placed on the timeline: {id, at, gain, name, seconds}
    this.cueSound = new WeakMap();
    this.cueBoxes = [];
    this.pickedCue = -1;
    this.cueLevel = 0.5; // new sounds come in at half level, under the take's own sound
    this.library = null;
    this.dragSound = null;
    this.previewing = new Audio();
    const row = (this.soundsRow = el("div", "ck-sounds"));
    const bar = el("div", "bar");
    this.findSound = el("input");
    this.findSound.type = "search";
    this.findSound.placeholder = "Find a sound";
    this.findSound.oninput = () => this.listSounds();
    this.groupSound = el("div", "ck-chips");
    this.group = "";
    this.cueLabel = el("span", "", "");
    this.cueVolume = el("input");
    Object.assign(this.cueVolume, { type: "range", min: 0, max: 1, step: 0.01, title: "How loud this sound is" });
    this.cueVolume.oninput = () => {
      const c = this.cues[this.pickedCue];
      if (!c) return;
      c.gain = this.cueLevel = Number(this.cueVolume.value); // the next sound placed starts here too
      this.saveCues();
    };
    this.cueVolumeLabel = el("span", "", "Volume");
    this.cueVolumeOut = el("span", "", "");
    this.cueRemove = el("button", "ck-btn line", "Remove");
    this.cueRemove.title = "Take this sound off the timeline (Delete)";
    this.cueRemove.onclick = () => this.removeCue(this.pickedCue);
    this.cuesClear = el("button", "ck-btn line", "Clear sounds");
    this.cuesClear.onclick = () => {
      this.stopCues();
      this.cues = [];
      this.pickedCue = -1;
      this.saveCues();
    };
    this.mix = { take: 1, duck: 0.6, tracks: {} };
    this.ducked = 0;
    this.mixerButton = el("button", "ck-btn line", "Mixer");
    this.mixerButton.title = "A level for the take's own audio and for each group of placed sounds, and ducking";
    this.mixerButton.onclick = () => {
      (this.node.properties ||= {}).cinemakit_mixer_open = this.mixer.classList.toggle("on");
      this.listMixer();
      this.resize();
      this.sync();
    };
    this.mixer = el("div", "ck-mixer");
    this.cuesOut = el("button", "ck-btn line", "");
    this.cuesOut.onclick = () => {
      const w = this.widget("sounds_to_output");
      if (w) {
        w.value = !w.value;
        w.callback?.(w.value);
      }
      this.node.graph?.setDirtyCanvas?.(true, true);
      this.sync();
    };
    bar.append(this.groupSound, this.findSound, el("div", "ck-gap"), this.cueLabel, this.cueVolumeLabel, this.cueVolume, this.cueVolumeOut, this.cueRemove, this.mixerButton, this.cuesClear, this.cuesOut);
    this.soundList = el("div", "ck-sound-list");
    this.soundNote = el("div", "", "");
    row.append(bar, this.soundList, this.soundNote, this.mixer);
  }
  toggleSounds() {
    if (!this.soundsRow.classList.contains("on") && !this.unlocked(() => this.toggleSounds())) return;
    const on = this.soundsRow.classList.toggle("on");
    (this.node.properties ||= {}).cinemakit_sounds_open = on; // stays open across a reload
    if (on) this.loadSounds();
    else this.previewing.pause();
    this.resize();
    this.sync();
  }
  async loadSounds() {
    try {
      const r = await fetch(api.apiURL("/cinemakit/sounds"), { cache: "no-store" });
      this.library = (await r.json()).sounds || [];
    } catch (e) {
      this.library = [];
    }
    const groups = [...new Set(this.library.map((x) => this.groupOf(x)))];
    if (!groups.includes(this.group)) this.group = "";
    this.groupSound.replaceChildren(
      ...["", ...groups].map((name) => {
        const b = el("button", name === this.group ? "on" : "", name || "All");
        b.onclick = () => {
          this.group = name;
          for (const x of this.groupSound.children) x.classList.toggle("on", x === b);
          this.listSounds();
        };
        return b;
      })
    );
    this.listSounds();
  }
  groupOf(x) {
    return x.where === "yours" ? (x.group === "other" ? "yours" : `yours: ${x.group}`) : x.group;
  }
  soundUrl(id) {
    return api.apiURL(`/cinemakit/sound?id=${encodeURIComponent(id)}`);
  }
  listSounds() {
    const find = this.findSound.value.trim().toLowerCase();
    const group = this.group;
    const shown = (this.library || []).filter(
      (x) => (!group || this.groupOf(x) === group) && (!find || `${x.group} ${x.name}`.toLowerCase().includes(find))
    );
    this.soundList.replaceChildren(
      ...shown.map((x) => {
        const item = el("div", "ck-sound");
        item.draggable = true;
        item.title = "Drag onto the timeline, or press + to place it where the playhead is";
        const hear = el("button", "", "\u25B6");
        hear.title = "Hear it";
        hear.onclick = () => {
          const url = this.soundUrl(x.id);
          const same = this.previewing.dataset.id === x.id && !this.previewing.paused;
          this.previewing.pause();
          if (same) return;
          this.previewing.dataset.id = x.id;
          this.previewing.src = url;
          this.previewing.volume = this.volume;
          this.previewing.play().catch(() => {});
        };
        const add = el("button", "", "+");
        add.title = "Place at the playhead";
        add.onclick = () => this.place(x, this.seconds);
        const who = el("div", "who");
        who.append(el("b", "", x.name), el("span", "", `${x.group} · ${x.where === "yours" ? "your sound" : "CC0"}`));
        const n = (x.wave || []).length;
        const bars = (x.wave || []).map((v, k) => `<rect x="${k * 5}" y="${13 - Math.max(v * 12, 1)}" width="3" height="${Math.max(v * 24, 2)}" rx="1"/>`).join("");
        const wave = el("div");
        wave.innerHTML = `<svg viewBox="0 0 ${Math.max(n * 5, 1)} 26" preserveAspectRatio="none" fill="${ACCENT}">${bars}</svg>`;
        const mins = Math.floor(x.seconds / 60);
        item.append(hear, who, wave, el("small", "", `${mins}:${String(Math.round(x.seconds - mins * 60)).padStart(2, "0")}`.replace(/^0:0(\d)$/, x.seconds < 9.95 ? `${x.seconds.toFixed(1)}s` : "0:0$1")), add);
        item.addEventListener("dragstart", (e) => {
          this.dragSound = x;
          e.dataTransfer.effectAllowed = "copy";
          e.dataTransfer.setData("text/plain", x.name);
        });
        item.addEventListener("dragend", () => (this.dragSound = null));
        return item;
      })
    );
    this.soundNote.textContent = !this.library
      ? "Loading sounds..."
      : this.library.length
        ? "Drag a sound onto the timeline, or press + to place it at the playhead. Click a placed sound to set its volume, drag it to move it, or drag its right edge to shorten it. Your own sounds: put them in ComfyUI's input/cinemakit_sounds folder."
        : "No sounds found. Put .wav, .flac, .mp3 or .ogg files in ComfyUI's input/cinemakit_sounds folder, then reopen this panel.";
  }
  trackOf(id) {
    const parts = String(id).split("/");
    return parts.length > 2 ? parts[1] : "other";
  }
  track(name) {
    return (this.mix.tracks[name] ||= { level: 1, duck: false });
  }
  listMixer() {
    // one strip for the take's own audio, one for each group of placed sounds
    const strip = (name, level, set, duck) => {
      const box = el("div", "ck-strip");
      const lv = el("div", "lv");
      const fader = el("input");
      Object.assign(fader, { type: "range", min: 0, max: 1, step: 0.01, value: level });
      const out = el("span", "", `${Math.round(level * 100)}%`);
      fader.oninput = () => {
        set(Number(fader.value));
        out.textContent = `${Math.round(fader.value * 100)}%`;
        this.saveMix();
      };
      lv.append(fader, out);
      box.append(el("b", "", name), lv);
      if (duck) {
        const label = el("label");
        const tick = el("input");
        tick.type = "checkbox";
        tick.checked = duck.duck;
        tick.onchange = () => {
          duck.duck = tick.checked;
          this.saveMix();
        };
        label.title = "Turn this track down while the take's own audio is loud, and bring it back after";
        label.append(tick, el("span", "", "Duck under the take"));
        box.append(label);
      }
      return box;
    };
    const names = [...new Set(this.cues.map((c) => this.trackOf(c.id)))];
    const amount = strip("Ducking amount", this.mix.duck, (v) => (this.mix.duck = v));
    amount.title = "How far a ducked track is turned down";
    this.mixer.replaceChildren(
      strip("Original audio", this.mix.take, (v) => (this.mix.take = v)),
      ...names.map((n) => strip(n, this.track(n).level, (v) => (this.track(n).level = v), this.track(n))),
      amount
    );
  }
  saveMix() {
    const w = this.widget("sound_mix");
    const plain = this.mix.take === 1 && !Object.values(this.mix.tracks).some((t) => t.level !== 1 || t.duck);
    if (w) {
      w.value = plain ? "" : JSON.stringify(this.mix);
      w.callback?.(w.value);
    }
    this.node.graph?.setDirtyCanvas?.(true, true);
    this.sync();
  }
  recallMix() {
    this.mix = { take: 1, duck: 0.6, tracks: {} };
    try {
      const v = JSON.parse(this.widget("sound_mix")?.value || "null");
      if (v && typeof v === "object") {
        this.mix.take = Math.min(1, Math.max(0, Number(v.take ?? 1)));
        this.mix.duck = Math.min(1, Math.max(0, Number(v.duck ?? 0.6)));
        for (const [n, t] of Object.entries(v.tracks || {})) this.mix.tracks[n] = { level: Math.min(1, Math.max(0, Number(t.level ?? 1))), duck: !!t.duck };
      }
    } catch (e) {}
    this.listMixer();
    this.sync();
  }
  laneCues() {
    // sounds that overlap in time each get their own line in the Sounds row
    const ends = [];
    for (const c of [...this.cues].sort((a, b) => a.at - b.at)) {
      let lane = ends.findIndex((end) => end <= c.at);
      if (lane < 0) lane = ends.length;
      ends[lane] = c.at + c.length;
      c.lane = lane;
    }
    return Math.max(ends.length, 1);
  }
  timeAt(e) {
    const r = this.time.getBoundingClientRect();
    const share = Math.min(1, Math.max(0, (e.clientX - r.left - this.gutter) / (r.width - this.gutter - 10)));
    return this.view0 + (share * this.span) / this.zoom;
  }
  place(sound, at) {
    this.cues.push({ id: sound.id, at: Math.max(0, Math.round(at * 1000) / 1000), gain: this.cueLevel, name: sound.name, seconds: sound.seconds, length: sound.seconds });
    this.pickedCue = this.cues.length - 1;
    this.saveCues();
  }
  removeCue(i) {
    if (!this.cues[i]) return;
    this.cueSound.get(this.cues[i])?.pause();
    this.cues.splice(i, 1);
    this.pickedCue = -1;
    this.saveCues();
  }
  saveCues() {
    const w = this.widget("sound_cues");
    if (w) {
      w.value = this.cues.length ? JSON.stringify(this.cues.map(({ lane, ...c }) => c)) : "";
      w.callback?.(w.value);
    }
    this.node.graph?.setDirtyCanvas?.(true, true);
    if (this.node.properties?.cinemakit_mixer_open === undefined) this.mixer.classList.toggle("on", this.cues.length > 0);
    this.listMixer();
    this.resize();
    this.sync();
  }
  recallCues() {
    try {
      const v = JSON.parse(this.widget("sound_cues")?.value || "[]");
      this.cues = Array.isArray(v)
        ? v.filter((c) => c && typeof c.id === "string").map((c) => ({ id: c.id, at: Math.max(0, Number(c.at) || 0), gain: Math.min(1, Math.max(0, Number(c.gain ?? 1))), name: String(c.name || c.id.split("/").pop()), seconds: Number(c.seconds) || 1, length: Math.min(Number(c.length) || Number(c.seconds) || 1, Number(c.seconds) || 1) }))
        : [];
    } catch (e) {
      this.cues = [];
    }
    this.pickedCue = -1;
    // these hold the player's own settings as text; keep them off the node's face
    for (const name of ["sound_cues", "sound_mix", "marked_region", "export"]) {
      const w = this.widget(name);
      if (w) w.hidden = true;
    }
    if (account() && this.node.properties?.cinemakit_sounds_open && !this.soundsRow.classList.contains("on")) {
      this.soundsRow.classList.add("on");
      this.loadSounds();
    }
    // the mixer shows whenever there are sounds to balance, unless it was closed by hand
    this.mixer.classList.toggle("on", this.node.properties?.cinemakit_mixer_open ?? this.cues.length > 0);
    this.recallMix();
    this.resize();
    this.sync();
  }
  cueAt(e) {
    const r = this.time.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const x = (e.clientX - r.left) * dpr;
    const y = (e.clientY - r.top) * dpr;
    return [...this.cueBoxes].reverse().find((k) => x >= k.a && x <= k.b && y >= k.y && y <= k.y + k.h);
  }
  followCues() {
    // placed sounds play against the picture, like the take's own sound
    // ducking, as heard here: follow the loudness of the take in focus
    const voice = this.heard || this.current;
    const shape = voice?.wave || [];
    const loud = shape.length ? shape[Math.min(shape.length - 1, Math.floor((this.seconds / (voice.length || 1)) * shape.length))] > 0.25 : false;
    this.ducked += ((loud ? 1 : 0) - this.ducked) * (loud ? 0.35 : 0.08);
    for (const c of this.cues) {
      let a = this.cueSound.get(c);
      const tr = this.track(this.trackOf(c.id));
      const at = this.seconds - c.at;
      if (!this.playing || this.muted || at < 0 || at >= c.length) {
        if (a && !a.paused) a.pause();
        continue;
      }
      if (!a) {
        a = new Audio(this.soundUrl(c.id));
        a.preload = "auto";
        this.cueSound.set(c, a);
      }
      a.volume = Math.min(1, this.volume * c.gain * tr.level * (tr.duck ? 1 - this.mix.duck * this.ducked : 1));
      a.playbackRate = this.speed || 1;
      if (a.paused) {
        try {
          a.currentTime = at;
        } catch (e) {}
        a.play().catch(() => {});
      } else if (!a.seeking && Math.abs(a.currentTime - at) > 0.15 * Math.max(1, this.speed || 1)) {
        try {
          a.currentTime = at;
        } catch (e) {}
      }
    }
  }
  stopCues() {
    for (const c of this.cues) this.cueSound.get(c)?.pause();
  }

  // ------------------------------------------------------------- marks
  toggleMark() {
    this.marking = !this.marking;
    // the area is drawn on the large picture, which only the wide layout has
    if (this.marking && !this.wide) this.maximize(true);
    if (this.marking) this.pause();
    this.sync();
  }
  saveRegion() {
    const w = this.widget("marked_region");
    if (w) {
      w.value = this.region && this.region.shapes.length ? JSON.stringify(this.region) : "";
      w.callback?.(w.value);
    }
    this.node.graph?.setDirtyCanvas?.(true, true);
    this.sync();
  }
  recallRegion() {
    try {
      const v = JSON.parse(this.widget("marked_region")?.value || "null");
      this.region = v && Array.isArray(v.shapes) && v.shapes.length ? v : null;
    } catch (e) {
      this.region = null;
    }
    this.sync();
  }
  markDown(e) {
    if (!this.marking || !this.current || !this.mainRect) return;
    this.root.focus();
    this.pause();
    const box = this.mainView.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const [rx, ry, rw, rh] = this.mainRect;
    const at = (ev) => [
      Math.min(1, Math.max(0, ((ev.clientX - box.left) * dpr - rx) / rw)),
      Math.min(1, Math.max(0, ((ev.clientY - box.top) * dpr - ry) / rh)),
    ];
    const t = this.current;
    if (!this.region || this.region.take !== t.take) this.region = { take: t.take, frame: 0, shapes: [] };
    this.region.frame = t.indexAt(this.seconds) * t.stride;
    const shape = [at(e)];
    this.region.shapes.push(shape);
    const move = (ev) => {
      const p = at(ev);
      const q = shape[shape.length - 1];
      if (Math.hypot((p[0] - q[0]) * rw, (p[1] - q[1]) * rh) < 3 * dpr) return;
      shape.push(p.map((v) => Math.round(v * 10000) / 10000));
      this.dirty = true;
    };
    const up = () => {
      this.mainView.removeEventListener("pointermove", move);
      this.mainView.removeEventListener("pointerup", up);
      if (shape.length < 3) this.region.shapes.pop(); // a click, not a shape
      this.saveRegion();
    };
    try {
      this.mainView.setPointerCapture(e.pointerId);
    } catch (err) {} // a pen or touch that cannot be captured still draws
    this.mainView.addEventListener("pointermove", move);
    this.mainView.addEventListener("pointerup", up);
    e.preventDefault();
  }
  drawMarks(g, rect, dpr) {
    const r = this.region;
    if (!r || !this.current || r.take !== this.current.take) return;
    const [x, y, w, h] = rect;
    g.save();
    g.lineWidth = 2 * dpr;
    g.lineJoin = "round";
    g.strokeStyle = ACCENT;
    g.fillStyle = "rgba(240,140,42,0.20)";
    for (const shape of r.shapes) {
      g.beginPath();
      shape.forEach(([px, py], k) => (k ? g.lineTo(x + px * w, y + py * h) : g.moveTo(x + px * w, y + py * h)));
      g.closePath();
      g.fill();
      g.stroke();
    }
    g.restore();
  }

  get frameTime() {
    return this.takes.length ? 1 / (this.ref.fps || 24) : 1 / 24;
  }
  get offset() {
    // seconds into the take at which the connected audio starts
    return Number(this.widget("audio_offset")?.value ?? 0);
  }
  setOffset(seconds, remark = "") {
    const w = this.widget("audio_offset");
    if (!w) return;
    w.value = Math.round(Math.min(30, Math.max(-30, seconds)) * 1000) / 1000;
    w.callback?.(w.value);
    this.lineRemark = remark;
    this.node.graph?.setDirtyCanvas?.(true, true);
    if (this.playing) this.soundPlay();
    this.sync();
  }
  lineUp() {
    // slide the audio to where its loudness best matches the focused take's own sound
    const found = this.current?.line_up;
    if (!found) return;
    this.setOffset(found.offset, found.match < 0.5 ? "weak match, check by ear" : "lined up to " + this.current.label);
  }
  soundTime(t) {
    return this.seconds - (t === this.added ? this.offset : 0);
  }
  get soundTake() {
    // the take in focus if it has sound, else the starred one, else any
    if (this.added && this.useAdded) return this.added;
    const has = (t) => t && t.sound;
    if (has(this.current)) return this.current;
    const starred = this.takes.find((t) => t.take === this.selected);
    return has(starred) ? starred : this.takes.find(has) || null;
  }
  tune() {
    const t = this.soundTake;
    if (t !== this.heard) {
      this.heard = t;
      this.audio.pause();
      if (t) this.audio.src = t.soundUrl;
      else this.audio.removeAttribute("src");
    }
    this.audio.volume = this.muted ? 0 : this.volume * (this.mix?.take ?? 1);
    this.audio.playbackRate = this.speed;
    return t;
  }
  soundPlay() {
    const t = this.tune();
    const at = t ? this.soundTime(t) : 0;
    if (!t || this.muted || at < 0 || at >= t.length) {
      this.audio.pause(); // it comes in later, or has already ended
      return;
    }
    try {
      this.audio.currentTime = at;
    } catch (e) {} // not loaded yet: the drift check below catches up
    this.audio.play().catch(() => {});
  }
  soundFollow() {
    // the picture is the clock; pull the sound back when it wanders
    const t = this.heard;
    if (!t || this.muted) return;
    const at = this.soundTime(t);
    if (at < 0 || at >= t.length) {
      this.audio.pause();
      return;
    }
    if (this.audio.paused) this.audio.play().catch(() => {});
    if (!this.audio.seeking && Math.abs(this.audio.currentTime - at) > 0.12 * Math.max(1, this.speed)) {
      try {
        this.audio.currentTime = at;
      } catch (e) {}
    }
  }
  toggleSound() {
    this.muted = !this.muted;
    if (!this.muted && this.volume === 0) {
      this.volume = 1;
      this.volumeSlider.value = 1;
    }
    if (this.muted) this.audio.pause();
    else if (this.playing) this.soundPlay();
    this.sync();
  }

  // ---------------------------------------------------------- transport
  seek(frame) {
    const f = Math.min(this.lastFrame, Math.max(0, Math.round(frame)));
    if (f === this.frame) return;
    this.frame = f;
    this.follow();
    this.readTime();
    this.describe();
    this.dirty = true;
    if (!this.playing) {
      this.queueAround();
      this.sharpen();
    }
  }
  stepBy(n) {
    this.pause();
    this.seek(this.frame + n);
  }
  toggle() {
    this.playing ? this.pause() : this.play();
  }
  play() {
    if (!this.takes.length) return;
    if (this.frame >= this.lastFrame) this.frame = 0;
    this.playing = true;
    this.clock = null;
    this.carry = 0;
    clearTimeout(this.sharpTimer);
    this.soundPlay();
    this.followCues();
    this.sync();
  }
  pause() {
    if (!this.playing) return;
    this.playing = false;
    this.audio.pause();
    this.stopCues();
    this.sync();
    this.queueAround();
    this.sharpen();
  }
  tick(now) {
    if (this.dead) return;
    if (this.playing && this.takes.length) {
      if (this.clock == null) this.clock = now;
      this.carry += ((now - this.clock) / 1000) * this.speed;
      this.clock = now;
      const step = this.ref.step;
      let moved = false;
      while (this.carry >= step) {
        this.carry -= step;
        if (this.frame >= this.lastFrame) {
          if (this.loop) this.frame = 0;
          else {
            this.playing = false;
            this.audio.pause();
            this.sync();
            this.sharpen();
            break;
          }
        } else this.frame++;
        moved = true;
      }
      if (moved) {
        this.soundFollow();
        this.followCues();
        this.follow();
        this.readTime();
        this.describe();
        this.dirty = true;
      }
    }
    if (this.dirty) {
      this.dirty = false;
      this.drawCompare();
      this.drawMain();
      this.drawTime();
    }
    this.raf = requestAnimationFrame((t) => this.tick(t));
  }

  // -------------------------------------------------------------- state
  setMode(mode) {
    if (this.takes.length < 2 && mode !== "solo") return;
    this.mode = mode;
    this.sync();
  }
  nextPair() {
    const n = this.takes.length;
    if (n < 2) return;
    const pairs = [];
    for (let a = 0; a < n; a++) for (let b = a + 1; b < n; b++) pairs.push([a, b]);
    const at = pairs.findIndex((p) => p[0] === this.pair[0] && p[1] === this.pair[1]);
    this.pair = pairs[(at + 1) % pairs.length];
    this.sync();
  }
  setFocus(i) {
    if (i < 0 || i >= this.takes.length || i === this.focus) return;
    this.focus = i;
    this.resize();
    if (this.playing) this.soundPlay();
    this.sync();
  }
  select(number) {
    this.selected = number;
    const w = this.node.widgets?.find((x) => x.name === "selected_take");
    if (w) {
      w.value = number;
      w.callback?.(number);
    }
    this.node.graph?.setDirtyCanvas?.(true, true);
    this.sync();
  }
  readTime() {
    if (!this.takes.length) {
      this.readout.textContent = "";
      return;
    }
    const frame = this.frame * this.ref.stride;
    this.readout.innerHTML =
      `frame <b>${frame}</b> / ${this.ref.frames - 1} &nbsp; ` +
      `<b>${timecode(this.seconds)}</b> / ${timecode((this.lastFrame + 1) * this.ref.step)}` +
      (!this.playing && this.takes.some((t) => t.sharp && t.sharp.index === t.indexAt(this.seconds))
        ? "<i>full size</i>"
        : "");
  }
  sync() {
    const many = this.takes.length > 1;
    if (this.wide && many && this.mode === "solo") this.mode = "grid";
    // with two takes a grid and a row are the same picture: offer one
    if (this.takes.length === 2 && this.mode === "grid") this.mode = "row";
    for (const [id, b] of Object.entries(this.modeButtons)) {
      b.classList.toggle("on", id === this.mode);
      const hide = (id === "solo" && this.wide && many) || (id === "grid" && this.takes.length === 2);
      b.style.display = hide ? "none" : "";
    }
    const paired = this.mode === "wipe" || this.mode === "diff";
    const blocks = many && (this.mode === "grid" || this.mode === "row");
    this.fillButton.style.display = blocks ? "" : "none";
    this.fillButton.textContent = this.fill ? "Blocks: filled" : "Blocks: whole picture";
    this.fillButton.title = this.fill
      ? "Each take fills its block, cropped at the edges. Click to show whole pictures."
      : "Each take is shown whole. Click to fill the blocks.";
    this.pairButton.style.display = paired && this.takes.length > 2 ? "" : "none";
    this.pairLabel.style.display = paired && many ? "" : "none";
    if (paired && many) {
      const [a, b] = this.pair.map((i) => this.takes[i].take);
      this.pairLabel.innerHTML = `Take <b>${pad2(a)}</b> against <b>${pad2(b)}</b>`;
    }
    this.playButton.innerHTML = this.playing ? ICON.pause : ICON.play;
    this.playButton.classList.toggle("on", this.playing);
    this.loopButton.classList.toggle("on", this.loop);
    this.speedButton.textContent = `${this.speed}x`;
    const voiced = this.soundTake;
    this.soundButton.style.display = this.volumeSlider.style.display = voiced ? "" : "none";
    this.soundButton.innerHTML = this.muted ? SPEAKER_OFF : SPEAKER;
    this.soundButton.title = voiced
      ? `${this.muted ? "Sound is off" : `Playing the sound of ${voiced.label}`} (M).` +
        (voiced === this.added ? "" : " Focus another take to hear it.")
      : "";
    this.audio.volume = this.muted ? 0 : this.volume * (this.mix?.take ?? 1);
    this.audio.playbackRate = this.speed;
    this.addedButton.style.display = this.outButton.style.display = this.added ? "" : "none";
    for (const b of [this.earlierButton, this.offsetLabel, this.laterButton, this.lineButton])
      b.style.display = this.added ? "" : "none";
    if (this.added) {
      const o = this.offset;
      const frames = Math.round(o / this.frameTime);
      this.offsetLabel.innerHTML =
        `audio <b>${o > 0 ? "+" : ""}${o.toFixed(3)} s</b> (${frames > 0 ? "+" : ""}${frames} f)` +
        (this.lineRemark ? `<i>${this.lineRemark}</i>` : "");
      const found = this.current?.line_up;
      this.lineButton.textContent = `Line up to ${this.current ? this.current.label : "take"}`;
      this.lineButton.disabled = !found;
      this.lineButton.style.opacity = found ? 1 : 0.45;
      this.lineButton.title = found
        ? "Slide your audio to where it best matches this take's own sound. " +
          "This moves the audio only: mouth movement is not regenerated."
        : "This take has no sound of its own to line up to. Use − and + to place your audio by eye. " +
          "This moves the audio only: mouth movement is not regenerated.";
    }
    if (this.added) {
      const on = !!this.widget("audio_to_output")?.value;
      this.addedButton.textContent = this.useAdded ? "Hearing: your audio" : "Hearing: the take";
      this.addedButton.classList.toggle("on", this.useAdded);
      this.addedButton.title = "Switch between the audio you connected and the take's own sound";
      this.outButton.textContent = on ? "Your audio goes to the output" : "Use your audio on the output";
      this.outButton.classList.toggle("on", on);
      this.outButton.title = on
        ? "From the next run the output video carries your audio in place of its own sound. Click to undo."
        : "Put your audio on the output video in place of its own sound, from the next run. The original file is not changed.";
    }
    this.lookButton.classList.toggle("on", !!this.look || this.lookRow.classList.contains("on"));
    this.soundsButton.classList.toggle("on", this.soundsRow.classList.contains("on") || this.cues.length > 0);
    this.soundsButton.textContent = this.cues.length ? `Sounds (${this.cues.length})` : "Sounds";
    {
      const c = this.cues[this.pickedCue];
      const out = !!this.widget("sounds_to_output")?.value;
      this.cueLabel.textContent = c ? `${c.name} at ${timecode(c.at)}, ${c.length.toFixed(2)}s${c.length < c.seconds ? " (shortened)" : ""}` : "";
      this.cueVolume.style.display = this.cueRemove.style.display = this.cueVolumeLabel.style.display = this.cueVolumeOut.style.display = c ? "" : "none";
      this.cueVolumeOut.textContent = c ? `${Math.round(c.gain * 100)}%` : "";
      if (c) this.cueVolume.value = c.gain;
      this.cuesClear.style.display = this.cuesOut.style.display = this.cues.length ? "" : "none";
      this.mixerButton.classList.toggle("on", this.mixer.classList.contains("on"));
      this.cuesOut.textContent = out ? "Sounds go to the output" : "Use sounds on the output";
      this.cuesOut.classList.toggle("on", out);
      this.cuesOut.title = out
        ? "The placed sounds are mixed into the output video's sound on the next run. Click to keep them in the player only."
        : "Mix the placed sounds into the output video's sound, from the next run. The original file is not changed.";
    }
    this.markButton.classList.toggle("on", this.marking);
    this.markButton.textContent = this.marking ? "Marking: draw on the picture" : "Mark area";
    this.markButton.title =
      "Circle part of the picture. The area goes out of the node as region_mask, for an inpainting or " +
      "editing node of your choice. CinemaKit does not change the picture itself.";
    this.mainView.style.cursor = this.marking ? "crosshair" : "";
    const marks = this.region ? this.region.shapes.length : 0;
    this.clearMarkButton.style.display = marks ? "" : "none";
    this.markNote.style.display = marks ? "" : "none";
    if (marks) {
      const starred = this.region.take === this.selected;
      this.markNote.innerHTML =
        `<b>${marks}</b> area${marks > 1 ? "s" : ""} on Take ${pad2(this.region.take)}, frame ${this.region.frame}` +
        (starred ? " → region_mask" : `<i>star Take ${pad2(this.region.take)} to send it out</i>`);
    }
    for (const [id, b] of Object.entries(this.channelButtons)) b.classList.toggle("on", id === this.channel);
    const [se, sg] = this.savedLook;
    const same = Math.abs(se - this.exposure) < 0.005 && Math.abs(sg - this.gamma) < 0.005;
    const plain = se === 0 && sg === 1;
    this.saveButton.classList.toggle("on", same && !plain);
    this.saveButton.textContent = same && !plain ? "Saved to output" : "Save to output";
    this.saveButton.disabled = same;
    this.saveButton.style.opacity = same && plain ? 0.45 : 1;
    this.saveButton.title = "Apply this exposure and gamma to the video the node outputs, from the next run";
    this.lookNote.innerHTML = plain
      ? "Output: the original take, unchanged. Save to output to grade it."
      : `Output: <b style="color:var(--ink)">${se > 0 ? "+" : ""}${se.toFixed(1)} st, gamma ${sg.toFixed(2)}</b>` +
        " on a new copy from the next run. The original file is never changed." +
        (this.channel !== "rgb" ? " Channel views are for looking only." : "");
    this.readTime();
    this.panels();
    this.describe();
    this.dirty = true;
  }

  // ------------------------------------------------------------- panels
  panels() {
    const t = this.current;
    const set = ([title, body, name], extra, html) => {
      const fold = this.root.classList.contains("ck-fold");
      title.innerHTML =
        `${name}${extra ? ` <small>${extra}</small>` : ""}` +
        `<span class="ck-chev">${fold ? "\u25B8" : "\u25BE"}</span>`;
      body.innerHTML = html;
    };
    if (!t) {
      this.mainTitle.textContent = "Selected take";
      this.tlTitle.textContent = "Timeline";
      for (const p of [this.metaPanel, this.reportPanel, this.overPanel]) set(p, "", "");
      return;
    }
    this.mainTitle.innerHTML = `${t.label} <small>(${t.facts})</small>`;
    this.tlTitle.innerHTML = `Timeline <small>${t.label}${
      t.cuts.length ? `, ${t.cuts.length + 1} scenes` : ""
    }${
      this.zoom > 1 ? `, zoom ${Number(this.zoom.toFixed(1))}x, double-click to reset` : ", scroll to zoom"
    }</small>`;

    const g = t.generation || {};
    const kv = [
      ["Seed", g.seed ?? "not recorded"],
      ["Resolution", `${t.width} × ${t.height}`],
      ["Model", g.model ?? "not recorded"],
      ["FPS", Number(t.fps.toFixed(3))],
      ["Sampler", g.sampler ?? "not recorded"],
      ["Duration", `${t.duration.toFixed(2)} s`],
      ["Codec", t.codec || "unknown"],
      ["Frames", t.frames],
    ];
    set(
      this.metaPanel,
      `(${t.label})`,
      `<div class="ck-prompt">${g.prompt ? esc(g.prompt) : "No prompt was saved in this file."}</div>` +
        `<div class="ck-kv">${kv.map(([k, v]) => `<span>${k}</span><span>${esc(v)}</span>`).join("")}</div>`
    );

    let report;
    if (!t.inspected) {
      report = `<div class="ck-flag off">Turn on "inspect" on the node to check each take.</div>`;
    } else {
      const n = t.warnings.length;
      const count = (kind) => t.findings.filter((f) => f.kind === kind).length;
      const rows = REPORT.map((kind) => {
        const c = count(kind);
        return `<div class="ck-check"><i style="color:${c ? WARN : OK}">${c ? "!" : "✓"}</i>${KINDS[kind]}<em>${c || "None"}</em></div>`;
      });
      rows.push(
        `<div class="ck-check"><i style="color:${OK}">✓</i>Scene changes<em>${t.cuts.length || "None"}</em></div>`
      );
      const audio = count("audio");
      rows.push(
        `<div class="ck-check"><i style="color:${audio ? WARN : t.audio ? OK : "#9a9a92"}">${
          audio ? "!" : t.audio ? "✓" : "–"
        }</i>Audio stream<em>${audio ? "Problem" : t.audio ? esc(t.audio) : "None"}</em></div>`
      );
      report =
        `<div class="ck-flag ${n ? "warn" : "ok"}">${
          n ? `${n} warning${n === 1 ? "" : "s"} found` : "No issues found by these checks"
        }</div><div class="ck-checks">${rows.join("")}</div>`;
    }
    set(this.reportPanel, `(${t.label})`, report);

    const body =
      `<table class="ck-table"><tr><th></th><th>Take</th><th>Seed</th><th>Issues</th><th>Score</th></tr>` +
      this.takes
        .map((x, i) => {
          const s = x.summary();
          return (
            `<tr class="row${i === this.focus ? " focus" : ""}" data-i="${i}">` +
            `<td><button class="ck-star${x.take === this.selected ? " on" : ""}" data-take="${x.take}" ` +
            `title="Send this take to the output on the next run">★</button></td>` +
            `<td><span class="ck-dot" style="background:${x.color}"></span>${pad2(x.take)}</td>` +
            `<td class="num">${esc(x.generation?.seed ?? "–")}</td>` +
            `<td class="issues" style="color:${s.color}">${esc(s.text)}</td>` +
            `<td class="num">${x.score ?? "–"}</td></tr>`
          );
        })
        .join("") +
      `</table>`;
    set(this.overPanel, "", body);
    const [, over] = this.overPanel;
    over.querySelectorAll("tr.row").forEach((row) => {
      row.onclick = () => this.setFocus(Number(row.dataset.i));
    });
    over.querySelectorAll(".ck-star").forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        this.select(Number(b.dataset.take));
      };
    });
  }

  describe(hoverText) {
    if (hoverText) {
      this.note.innerHTML = hoverText;
      return;
    }
    if (!this.takes.length) {
      this.note.textContent = "";
      return;
    }
    const here = [];
    for (const t of this.takes) {
      const frame = t.indexAt(this.seconds) * t.stride;
      for (const f of t.spots) {
        if (frame >= f.start_frame && frame <= f.end_frame) {
          here.push(`<b>${t.label}</b> ${esc(KINDS[f.kind] || f.kind)}: ${esc(f.detail)}`);
        }
      }
    }
    const chosen = this.takes.find((t) => t.take === this.selected);
    this.note.innerHTML = here.length
      ? here.join(" &nbsp;|&nbsp; ")
      : chosen
        ? `<b>${chosen.label}</b> is starred. It goes to the output on the next run.`
        : "";
  }

  // --------------------------------------------------------------- draw
  resize() {
    const wide = this.root.offsetWidth >= WIDE; // layout width, so canvas zoom does not flip it
    if (wide !== this.wide) {
      this.wide = wide;
      this.root.classList.toggle("wide", wide);
      this.sync();
    }
    this.layoutTime();
    const shown = this.current;
    if (this.wide && shown) {
      // the big viewer is as wide as its picture: no black bars beside a
      // vertical take, and the comparison gets the room instead
      const h = this.mainView.clientHeight;
      const want = Math.round((h * shown.width) / Math.max(shown.height, 1)) + 14;
      const most = this.root.clientWidth * 0.62;
      this.mainPanel.style.flex = `0 0 ${Math.max(240, Math.min(want, most))}px`;
    }
    const fit = (canvas, box) => {
      const r = box.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const w = Math.max(1, Math.round(r.width * dpr));
      const h = Math.max(1, Math.round(r.height * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    };
    fit(this.canvas, this.cmpView);
    fit(this.mainCanvas, this.mainView);
    fit(this.timeCanvas, this.time);
    this.dirty = true;
  }

  contain(img, x, y, w, h) {
    const s = Math.min(w / img.naturalWidth, h / img.naturalHeight);
    const dw = img.naturalWidth * s;
    const dh = img.naturalHeight * s;
    return [x + (w - dw) / 2, y + (h - dh) / 2, dw, dh];
  }

  pill(g, text, x, y, color, dpr, icon) {
    g.font = `600 ${11 * dpr}px system-ui, sans-serif`;
    const h = 20 * dpr;
    const w = g.measureText(text).width + (icon ? 30 : 16) * dpr;
    g.fillStyle = "rgba(12,12,14,0.82)";
    g.beginPath();
    g.roundRect(x, y, w, h, 5 * dpr);
    g.fill();
    g.strokeStyle = color;
    g.lineWidth = dpr;
    g.stroke();
    g.fillStyle = color;
    g.textAlign = "left";
    g.textBaseline = "middle";
    if (icon) g.fillText(icon, x + 8 * dpr, y + h / 2 + dpr * 0.5);
    g.fillText(text, x + (icon ? 22 : 8) * dpr, y + h / 2 + dpr * 0.5);
    return w;
  }

  dress(g, t, rect, dpr) {
    // the strip across a take: star box, name, seed, length, and its verdict
    const [x, y, w, h] = rect;
    g.save();
    g.beginPath();
    g.rect(x, y, w, h); // nothing a take wears may spill onto its neighbor
    g.clip();
    const bar = 24 * dpr;
    const grad = g.createLinearGradient(0, y, 0, y + bar * 1.6);
    grad.addColorStop(0, "rgba(0,0,0,0.78)");
    grad.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grad;
    g.fillRect(x, y, w, bar * 1.6);
    const box = 14 * dpr;
    const bx = x + 8 * dpr;
    const by = y + 6 * dpr;
    const on = t.take === this.selected;
    g.beginPath();
    g.roundRect(bx, by, box, box, 3 * dpr);
    g.fillStyle = on ? ACCENT : "rgba(0,0,0,0.35)";
    g.fill();
    g.strokeStyle = on ? ACCENT : "rgba(255,255,255,0.7)";
    g.lineWidth = 1.2 * dpr;
    g.stroke();
    if (on) {
      g.strokeStyle = "#1a1206";
      g.lineWidth = 2 * dpr;
      g.beginPath();
      g.moveTo(bx + box * 0.22, by + box * 0.52);
      g.lineTo(bx + box * 0.43, by + box * 0.74);
      g.lineTo(bx + box * 0.8, by + box * 0.28);
      g.stroke();
    }
    this.stars.push({ take: t.take, x: bx - 5 * dpr, y: by - 5 * dpr, w: box + 10 * dpr, h: box + 10 * dpr });
    g.textBaseline = "middle";
    g.textAlign = "left";
    g.fillStyle = "#fff";
    g.font = `700 ${12 * dpr}px system-ui, sans-serif`;
    const name = t.label;
    const ty = by + box / 2 + dpr * 0.5;
    g.fillText(name, bx + box + 7 * dpr, ty);
    const cx = bx + box + 7 * dpr + g.measureText(name).width + 10 * dpr;
    g.font = `${11 * dpr}px system-ui, sans-serif`;
    g.fillStyle = "rgba(255,255,255,0.8)";
    if (t.generation?.seed != null) {
      const seed = `Seed: ${t.generation.seed}`;
      if (cx + g.measureText(seed).width < x + w - 70 * dpr) g.fillText(seed, cx, ty);
    }
    g.textAlign = "right";
    if (w > 190 * dpr) g.fillText(timecode(t.duration, 3), x + w - 8 * dpr, ty);
    const s = t.summary();
    if (h > 110 * dpr) {
      const mark = s.ok ? "✓" : s.ok === false ? "!" : "";
      g.font = `600 ${11 * dpr}px system-ui, sans-serif`;
      const fits = g.measureText(s.text).width + 46 * dpr < w;
      // on a narrow tile the badge is just its mark, in its color
      this.pill(g, fits ? s.text : mark || "–", x + 8 * dpr, y + h - 28 * dpr, s.color, dpr, fits ? mark : "");
    }
    g.restore();
  }

  tile(g, i, x, y, w, h, dpr) {
    const t = this.takes[i];
    const img = this.frameOf(i);
    let rect = [x, y, w, h];
    if (img && this.fill && this.mode !== "solo") {
      // fill the block; what does not fit is cropped, a little more from
      // the bottom than the top because faces sit high in a frame
      const k = Math.max(w / img.naturalWidth, h / img.naturalHeight);
      const dw = img.naturalWidth * k;
      const dh = img.naturalHeight * k;
      g.save();
      g.beginPath();
      g.roundRect(x, y, w, h, 4 * dpr);
      g.clip();
      this.paint(g, img, x + (w - dw) / 2, y + (h - dh) * 0.3, dw, dh);
      g.restore();
    } else if (img) {
      rect = this.contain(img, x, y, w, h);
      this.paint(g, img, ...rect);
    }
    this.rects.push({ i, x, y, w, h });
    this.ended(g, t, this.fill && this.mode !== "solo" ? [x, y, w, h] : rect, dpr);
    this.dress(g, t, rect, dpr);
    if (t.take === this.selected || i === this.focus) {
      g.strokeStyle = t.take === this.selected ? ACCENT : "rgba(255,255,255,0.55)";
      g.lineWidth = (t.take === this.selected ? 2.5 : 1.2) * dpr;
      g.beginPath();
      g.roundRect(rect[0] + dpr, rect[1] + dpr, rect[2] - 2 * dpr, rect[3] - 2 * dpr, 4 * dpr);
      g.stroke();
    }
  }

  drawMain() {
    if (!this.wide) return;
    const c = this.mainCanvas;
    const g = c.getContext("2d");
    g.fillStyle = "#000";
    g.fillRect(0, 0, c.width, c.height);
    if (!this.current) return;
    const img = this.frameOf(this.focus);
    if (img) {
      const rect = this.contain(img, 0, 0, c.width, c.height);
      this.paint(g, img, ...rect);
      this.mainRect = rect;
      this.drawMarks(g, rect, window.devicePixelRatio || 1);
      this.ended(g, this.current, rect, window.devicePixelRatio || 1);
    }
  }

  drawCompare() {
    const c = this.canvas;
    const g = c.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const W = c.width;
    const H = c.height;
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
    g.fillStyle = "#000";
    g.fillRect(0, 0, W, H);
    this.rects = [];
    this.stars = [];
    this.wipeRect = null;
    const n = this.takes.length;
    if (!n) return;
    const gap = 6 * dpr;

    if (this.mode === "solo" || n === 1) {
      this.tile(g, Math.min(this.focus, n - 1), 0, 0, W, H, dpr);
      return;
    }
    if (this.mode === "grid" || this.mode === "row") {
      // Grid is always two across (2 x 2 for four takes), so it never looks
      // the same as Side by side, which puts every take in one row.
      const cols = this.mode === "grid" ? Math.min(n, 2) : n;
      const rows = Math.ceil(n / cols);
      const w = (W - gap * (cols - 1)) / cols;
      const h = (H - gap * (rows - 1)) / rows;
      // Tiles are the shape of the picture and sit together in the middle,
      // not one per corner of a wide panel.
      const t0 = this.takes[0];
      const shape = t0.width / Math.max(t0.height, 1);
      const tw = this.fill ? w : Math.min(w, h * shape);
      const th = this.fill ? h : tw / shape;
      const left = (W - (cols * tw + gap * (cols - 1))) / 2;
      const top = (H - (rows * th + gap * (rows - 1))) / 2;
      for (let i = 0; i < n; i++) {
        const row = Math.floor(i / cols);
        // a last row that is not full is centered too
        const inRow = row === rows - 1 ? n - row * cols : cols;
        const shift = ((cols - inRow) * (tw + gap)) / 2;
        this.tile(g, i, left + shift + (i % cols) * (tw + gap), top + row * (th + gap), tw, th, dpr);
      }
      return;
    }

    const [ia, ib] = this.pair;
    const a = this.frameOf(ia);
    const b = this.frameOf(ib);
    const base = a || b;
    if (!base) return;
    const rect = this.contain(base, 0, 0, W, H);
    const [x, y, w, h] = rect;
    const ta = this.takes[ia];
    const tb = this.takes[ib];

    if (this.mode === "diff") {
      const map = a && b ? this.heat(a, b) : null;
      if (map && map.share > 0.45) {
        // different shots: a difference map would be noise, so say so
        g.globalAlpha = 0.22;
        g.drawImage(a, x, y, w, h);
        g.globalAlpha = 1;
        const lines = [
          `${ta.label} and ${tb.label} are framed differently,`,
          "so there is nothing to line up.",
          "",
          "Differences is for two versions of the same shot.",
          "Use Wipe or Grid to compare these.",
        ];
        g.textAlign = "center";
        g.textBaseline = "middle";
        lines.forEach((text, k) => {
          g.font = `${k < 2 ? 600 : 400} ${(k < 2 ? 14 : 12) * dpr}px system-ui, sans-serif`;
          g.fillStyle = k < 2 ? "#f0efe9" : "#9a9a92";
          g.fillText(text, x + w / 2, y + h / 2 + (k - 2) * 20 * dpr, w - 24 * dpr);
        });
        return;
      }
      if (map) g.drawImage(map.canvas, x, y, w, h);
      else if (a) this.paint(g, a, x, y, w, h);
      const pct = map ? Math.round(map.share * 100) : 0;
      const text =
        map && map.share < 0.002
          ? `${ta.label} and ${tb.label} match on this frame.`
          : `Orange marks where ${tb.label} differs from ${ta.label} (${pct}% of the frame).`;
      g.font = `${11 * dpr}px system-ui, sans-serif`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillStyle = "rgba(0,0,0,0.62)";
      g.fillRect(x, y + h - 26 * dpr, w, 26 * dpr);
      g.fillStyle = "rgba(255,255,255,0.9)";
      g.fillText(text, x + w / 2, y + h - 13 * dpr, w - 16 * dpr);
      return;
    }

    // wipe: A on the left of the line, B on the right
    const cut = x + w * this.wipe;
    this.wipeRect = rect;
    const half = (img, from, to) => {
      if (!img) return;
      g.save();
      g.beginPath();
      g.rect(from, y, to - from, h);
      g.clip();
      this.paint(g, img, x, y, w, h);
      g.restore();
    };
    half(a, x, cut);
    half(b, cut, x + w);
    const tag = (t, left) => {
      g.font = `700 ${12 * dpr}px system-ui, sans-serif`;
      const tw = g.measureText(t.label).width + 16 * dpr;
      const tx = left ? x + 8 * dpr : x + w - 8 * dpr - tw;
      g.fillStyle = "rgba(12,12,14,0.8)";
      g.beginPath();
      g.roundRect(tx, y + 8 * dpr, tw, 22 * dpr, 5 * dpr);
      g.fill();
      g.fillStyle = t.color;
      g.textAlign = "left";
      g.textBaseline = "middle";
      g.fillText(t.label, tx + 8 * dpr, y + 19.5 * dpr);
    };
    tag(ta, true);
    tag(tb, false);
    g.fillStyle = "#fff";
    g.fillRect(cut - dpr, y, 2 * dpr, h);
    g.beginPath();
    g.arc(cut, y + h / 2, 10 * dpr, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "#111";
    g.font = `700 ${10 * dpr}px system-ui, sans-serif`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText("<>", cut, y + h / 2);
  }

  heat(a, b) {
    // A dimmed grey copy of take A, with orange laid over every place the
    // two takes differ, brighter where they differ more. Kept for the last
    // pair of frames so a redraw costs nothing.
    if (this.heatMap && this.heatMap.a === a && this.heatMap.b === b) return this.heatMap;
    const w = Math.min(a.naturalWidth, 640);
    const h = Math.max(1, Math.round((a.naturalHeight * w) / a.naturalWidth));
    const work = (this.heatWork ||= document.createElement("canvas"));
    work.width = w;
    work.height = h;
    const wg = work.getContext("2d", { willReadFrequently: true });
    let A, B;
    try {
      wg.drawImage(a, 0, 0, w, h);
      A = wg.getImageData(0, 0, w, h);
      wg.drawImage(b, 0, 0, w, h);
      B = wg.getImageData(0, 0, w, h);
    } catch (e) {
      return null;
    }
    const p = A.data;
    const q = B.data;
    let changed = 0;
    for (let i = 0; i < p.length; i += 4) {
      const d = (Math.abs(p[i] - q[i]) + Math.abs(p[i + 1] - q[i + 1]) + Math.abs(p[i + 2] - q[i + 2])) / 3;
      const grey = (p[i] * 0.299 + p[i + 1] * 0.587 + p[i + 2] * 0.114) * 0.45;
      const t = d < 6 ? 0 : Math.min(1, (d - 6) / 70); // ignore compression noise
      if (t > 0.15) changed++;
      // orange over the dimmed picture; only the largest differences go pale
      const hot = t > 0.7 ? (t - 0.7) / 0.3 : 0;
      const r = 240 + 10 * hot;
      const gr = 120 + 90 * hot;
      const bl = 40 + 50 * hot;
      const mix = t === 0 ? 0 : 0.35 + 0.6 * t;
      p[i] = grey + (r - grey) * mix;
      p[i + 1] = grey + (gr - grey) * mix;
      p[i + 2] = grey + (bl - grey) * mix;
    }
    wg.putImageData(A, 0, 0);
    const out = document.createElement("canvas");
    out.width = w;
    out.height = h;
    out.getContext("2d").drawImage(work, 0, 0);
    this.heatMap = { a, b, canvas: out, share: changed / (p.length / 4) };
    return this.heatMap;
  }

  // ----------------------------------------------------------- timeline
  layoutTime() {
    // which rows the timeline has, top to bottom, in CSS pixels
    const t = this.current;
    const rows = [];
    const add = (id, h, label) => rows.push({ id, h, label });
    add("scenes", this.wide ? 22 : 18, "");
    add("ruler", 18, "");
    if (this.wide) add("film", 50, t ? `Video (${t.label})` : "Video");
    if (this.wide && this.takes.some((x) => x.wave.length)) add("wave", 30, "Audio");
    if (this.cues.length) add("cues", this.laneCues() * (this.wide ? 20 : 12) + 2, "Sounds");
    add("quality", 34, "Quality");
    const others = this.takes.length > 1 ? this.takes.length : 0;
    if (others) add("lanes", others * 5 + 4, "");
    let y = 0;
    for (const r of rows) {
      r.y = y;
      y += r.h + 3;
    }
    this.rows = rows;
    this.gutter = this.wide ? 124 : 10;
    this.time.style.height = `${y + 2}px`;
  }

  drawTime() {
    const c = this.timeCanvas;
    const g = c.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const W = c.width;
    const H = c.height;
    g.clearRect(0, 0, W, H);
    this.marks = [];
    const t = this.current;
    if (!t || !this.rows) return;
    const left = this.gutter * dpr;
    const right = W - 10 * dpr;
    const span = this.span;
    const vis = span / this.zoom;
    const X = (s) => left + ((right - left) * (s - this.view0)) / vis;
    const x0 = X(0);
    const row = (id) => this.rows.find((r) => r.id === id);
    const frameTime = (f) => f / (t.fps || 24);

    g.textBaseline = "middle";
    for (const r of this.rows) {
      if (!r.label || !this.wide) continue;
      g.fillStyle = "#9a9a92";
      g.font = `${11 * dpr}px system-ui, sans-serif`;
      g.textAlign = "left";
      g.fillText(r.label, 6 * dpr, (r.y + r.h / 2) * dpr);
    }

    g.save();
    g.beginPath();
    g.rect(left - 7 * dpr, 0, right - left + 16 * dpr, H);
    g.clip();

    // scenes of the take in focus
    const rs = row("scenes");
    const edges = [0, ...t.cuts, t.frames];
    const nowFrame = t.indexAt(this.seconds) * t.stride;
    edges.slice(0, -1).forEach((a, k) => {
      const x0 = X(frameTime(a));
      const x1 = X(frameTime(edges[k + 1]));
      const here = nowFrame >= a && nowFrame < edges[k + 1];
      g.beginPath();
      g.roundRect(x0 + dpr, rs.y * dpr, Math.max(x1 - x0 - 3 * dpr, 2 * dpr), rs.h * dpr, 4 * dpr);
      g.fillStyle = here ? "rgba(240,140,42,0.28)" : "#222227";
      g.fill();
      g.strokeStyle = here ? ACCENT : "#34343b";
      g.lineWidth = dpr;
      g.stroke();
      if (x1 - x0 > 54 * dpr) {
        g.fillStyle = here ? "#f6e3cc" : "#9a9a92";
        g.font = `${10.5 * dpr}px system-ui, sans-serif`;
        g.textAlign = "left";
        g.fillText(`Scene ${k + 1}`, x0 + 9 * dpr, (rs.y + rs.h / 2) * dpr);
      }
    });

    // ruler
    const rr = row("ruler");
    const pxPerSec = (right - left) / vis;
    const steps = [0.25, 0.5, 1, 2, 5, 10, 30, 60];
    const major = [0.05, 0.1, ...steps].find((s) => s * pxPerSec > 62 * dpr) || 120;
    g.font = `${10 * dpr}px system-ui, sans-serif`;
    g.textAlign = "left";
    for (let k = Math.max(0, Math.floor((this.view0 * 4) / major)); (k * major) / 4 <= Math.min(span, this.view0 + vis) + 1e-6; k++) {
      const s = (k * major) / 4;
      const whole = k % 4 === 0;
      const x = X(s);
      g.fillStyle = whole ? "#5a5a62" : "#34343b";
      g.fillRect(x, (rr.y + (whole ? 9 : 13)) * dpr, dpr, (whole ? 9 : 5) * dpr);
      if (whole && x < right - 40 * dpr) {
        g.fillStyle = "#9a9a92";
        g.fillText(timecode(s, 3), x + 4 * dpr, (rr.y + 6) * dpr);
      }
    }

    // filmstrip of the take in focus
    const rf = row("film");
    if (rf) {
      const y = rf.y * dpr;
      const h = rf.h * dpr;
      const end = X(t.length);
      const cell = h * (t.width / Math.max(t.height, 1));
      const count = Math.max(1, Math.ceil((end - x0) / cell));
      g.save();
      g.beginPath();
      g.roundRect(x0, y, end - x0, h, 4 * dpr);
      g.clip();
      g.fillStyle = "#1c1c20";
      g.fillRect(x0, y, end - x0, h);
      for (let k = 0; k < count; k++) {
        const at = Math.min(t.count - 1, Math.round(((k + 0.5) / count) * t.count));
        const img = this.nearest(t, at, 40);
        if (x0 + (k + 1) * cell < left || x0 + k * cell > right) continue;
        if (img) g.drawImage(img, x0 + k * cell, y, cell, h);
        g.fillStyle = "rgba(0,0,0,0.5)";
        g.fillRect(x0 + (k + 1) * cell - dpr, y, dpr, h);
      }
      g.restore();
    }

    // audio of the take in focus
    const rw = row("wave");
    if (rw) {
      const mid = (rw.y + rw.h / 2) * dpr;
      if (t.wave.length) {
        const end = X(t.length);
        const n = t.wave.length;
        g.fillStyle = ACCENT;
        const bw = Math.max(dpr, (end - x0) / n - dpr * 0.5);
        for (let k = 0; k < n; k++) {
          const a = Math.max(t.wave[k] * rw.h * 0.48 * dpr, dpr * 0.5);
          g.fillRect(x0 + ((end - x0) * k) / n, mid - a, bw, a * 2);
        }
      } else {
        g.fillStyle = "#56565e";
        g.font = `${10.5 * dpr}px system-ui, sans-serif`;
        g.textAlign = "left";
        g.fillText("This take has no audio.", x0 + 4 * dpr, mid);
      }
    }

    // sounds placed from the library
    const rc = row("cues");
    this.cueBoxes = [];
    if (rc) {
      const lanes = this.laneCues();
      const lh = rc.h / lanes;
      this.cues.forEach((c, i) => {
        const ly = rc.y + (c.lane || 0) * lh;
        const a = X(c.at);
        const b = Math.max(X(c.at + c.length), a + 6 * dpr);
        g.fillStyle = i === this.pickedCue ? "#4895ef" : "rgba(72,149,239,0.5)";
        g.beginPath();
        g.roundRect(a, (ly + 1) * dpr, b - a, (lh - 2) * dpr, 3 * dpr);
        g.fill();
        if (this.wide && b - a > 46 * dpr) {
          g.save();
          g.beginPath();
          g.rect(a, ly * dpr, b - a - 3 * dpr, lh * dpr);
          g.clip();
          g.fillStyle = "#fff";
          g.font = `${10.5 * dpr}px system-ui, sans-serif`;
          g.textAlign = "left";
          g.fillText(c.name, a + 5 * dpr, (ly + lh / 2) * dpr);
          g.restore();
        }
        this.cueBoxes.push({ a, b, y: ly * dpr, h: lh * dpr, i });
      });
    }

    // quality of the take in focus: a bar where, a label saying what
    const rq = row("quality");
    const base = (rq.y + rq.h - 5) * dpr;
    g.fillStyle = "#26262b";
    g.fillRect(x0, base, X(t.length) - x0, 4 * dpr);
    let free = x0;
    for (const f of t.spots) {
      const a = X(f.start_time);
      const b = Math.max(X(f.end_time), a + 4 * dpr);
      const color = f.level === "warning" ? (f.kind === "black" || f.kind === "frozen" ? BAD : WARN) : "#9a9a92";
      g.fillStyle = color;
      g.fillRect(a, base, b - a, 4 * dpr);
      const text = this.wide
        ? `${KINDS[f.kind] || f.kind} (${timecode(f.start_time)} – ${timecode(f.end_time)})`
        : KINDS[f.kind] || f.kind;
      const px = Math.max(a - 6 * dpr, free);
      g.font = `600 ${11 * dpr}px system-ui, sans-serif`;
      const need = g.measureText(text).width + 34 * dpr;
      let reach = b;
      if (px + need < right + 4 * dpr) {
        const w = this.pill(g, text, px, (rq.y + 2) * dpr, color, dpr, "!");
        free = px + w + 6 * dpr;
        reach = Math.max(b, px + w);
      }
      this.marks.push({ a: Math.min(a, px), b: reach, y: rq.y * dpr, h: rq.h * dpr, t, f });
    }
    if (!t.spots.length) {
      g.fillStyle = t.inspected ? OK : "#56565e";
      g.font = `${10.5 * dpr}px system-ui, sans-serif`;
      g.textAlign = "left";
      g.fillText(
        t.inspected ? "No timed issues on this take." : "Not inspected.",
        x0 + 4 * dpr,
        (rq.y + rq.h / 2 - 3) * dpr
      );
    }

    // every take as a thin lane: how much has loaded, and where its issues are
    const rl = row("lanes");
    if (rl) {
      this.takes.forEach((x, k) => {
        const y = (rl.y + 2 + k * 5) * dpr;
        const h = 3 * dpr;
        g.fillStyle = "#26262b";
        g.fillRect(x0, y, X(x.length) - x0, h);
        let got = 0;
        for (const img of x.images) if (img && img.complete) got++;
        g.fillStyle = x.color + (x === t ? "cc" : "66");
        g.fillRect(x0, y, (X(x.length) - x0) * (got / x.count), h);
        if (x !== t) {
          for (const f of x.spots) {
            const a = X(f.start_time);
            const b = Math.max(X(f.end_time), a + 3 * dpr);
            g.fillStyle = WARN;
            g.fillRect(a, y, b - a, h);
            this.marks.push({ a, b, y: y - 2 * dpr, h: 7 * dpr, t: x, f });
          }
        }
      });
    }

    // playhead
    const x = X(this.seconds);
    g.fillStyle = ACCENT;
    g.fillRect(x - dpr, 0, 2 * dpr, H);
    g.beginPath();
    g.moveTo(x - 6 * dpr, 0);
    g.lineTo(x + 6 * dpr, 0);
    g.lineTo(x, 8 * dpr);
    g.closePath();
    g.fill();
    g.restore();
  }

  // -------------------------------------------------------------- input
  scrubAt(e) {
    const r = this.time.getBoundingClientRect();
    const left = this.gutter;
    const share = Math.min(1, Math.max(0, (e.clientX - r.left - left) / (r.width - left - 10)));
    this.seek((this.view0 + (share * this.span) / this.zoom) / this.ref.step);
  }
  markAt(e) {
    const r = this.time.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const x = (e.clientX - r.left) * dpr;
    const y = (e.clientY - r.top) * dpr;
    return this.marks.find((k) => x >= k.a - 2 * dpr && x <= k.b + 2 * dpr && y >= k.y && y <= k.y + k.h);
  }
  follow() {
    // keep the playhead inside a zoomed timeline
    const vis = this.span / this.zoom;
    const s = this.seconds;
    if (s < this.view0 || s > this.view0 + vis) {
      this.view0 = Math.max(0, Math.min(this.span - vis, s - vis * 0.1));
    }
  }
  wheel(e) {
    if (!this.takes.length) return;
    e.preventDefault();
    const r = this.time.getBoundingClientRect();
    const share = Math.min(1, Math.max(0, (e.clientX - r.left - this.gutter) / (r.width - this.gutter - 10)));
    const before = this.span / this.zoom;
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      this.view0 += ((e.deltaX || e.deltaY) / 600) * before; // pan
    } else {
      const anchor = this.view0 + share * before;
      this.zoom = Math.min(32, Math.max(1, this.zoom * (e.deltaY < 0 ? 1.25 : 0.8)));
      this.view0 = anchor - share * (this.span / this.zoom);
    }
    this.view0 = Math.max(0, Math.min(this.span - this.span / this.zoom, this.view0));
    this.sync();
  }
  scrubDown(e) {
    if (!this.takes.length) return;
    this.root.focus();
    this.pause();
    const box = this.cueAt(e);
    this.pickedCue = box ? box.i : -1;
    if (box) {
      // a placed sound: pick it, and drag to move it
      const c = this.cues[box.i];
      const grab = this.timeAt(e) - c.at;
      // the right edge shortens the sound; anywhere else moves it
      const px = (e.clientX - this.time.getBoundingClientRect().left) * (window.devicePixelRatio || 1);
      const edge = box.b - px <= 7 * (window.devicePixelRatio || 1) && box.b - box.a > 14;
      try {
        this.time.setPointerCapture(e.pointerId);
      } catch (err) {}
      const move = (ev) => {
        if (edge) c.length = Math.min(c.seconds, Math.max(0.05, Math.round((this.timeAt(ev) - c.at) * 1000) / 1000));
        else c.at = Math.max(0, Math.round((this.timeAt(ev) - grab) * 1000) / 1000);
        this.dirty = true;
      };
      const up = () => {
        this.time.removeEventListener("pointermove", move);
        this.time.removeEventListener("pointerup", up);
        this.saveCues();
      };
      this.time.addEventListener("pointermove", move);
      this.time.addEventListener("pointerup", up);
      this.sync();
      return;
    }
    const mark = this.markAt(e);
    if (mark) {
      // a quality marker: show that take, at the first affected frame
      this.setFocus(this.takes.indexOf(mark.t));
      this.seek(mark.f.start_time / this.ref.step);
      return;
    }
    this.time.setPointerCapture(e.pointerId);
    this.scrubAt(e);
    const move = (ev) => this.scrubAt(ev);
    const up = () => {
      this.time.removeEventListener("pointermove", move);
      this.time.removeEventListener("pointerup", up);
      this.queueAround();
    };
    this.time.addEventListener("pointermove", move);
    this.time.addEventListener("pointerup", up);
  }
  hover(e) {
    if (!this.marks.length) return;
    const m = this.markAt(e);
    this.time.style.cursor = m ? "pointer" : "ew-resize";
    this.describe(
      m
        ? `<b>${m.t.label}</b> at ${timecode(m.f.start_time)}, ${esc(KINDS[m.f.kind] || m.f.kind)}: ${esc(m.f.detail)} Click to go there.`
        : null
    );
  }
  viewDown(e) {
    this.root.focus();
    if (!this.takes.length) return;
    const r = this.cmpView.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const x = (e.clientX - r.left) * dpr;
    const y = (e.clientY - r.top) * dpr;
    const inside = (k) => x >= k.x && x <= k.x + k.w && y >= k.y && y <= k.y + k.h;
    const star = this.stars.find(inside);
    if (star) {
      this.select(star.take);
      return;
    }
    if (this.mode === "wipe" && this.wipeRect) {
      const set = (ev) => {
        const px = (ev.clientX - r.left) * dpr;
        this.wipe = Math.min(1, Math.max(0, (px - this.wipeRect[0]) / this.wipeRect[2]));
        this.dirty = true;
      };
      set(e);
      this.cmpView.setPointerCapture(e.pointerId);
      const up = () => {
        this.cmpView.removeEventListener("pointermove", set);
        this.cmpView.removeEventListener("pointerup", up);
      };
      this.cmpView.addEventListener("pointermove", set);
      this.cmpView.addEventListener("pointerup", up);
      return;
    }
    const hit = this.rects.find(inside);
    if (hit) this.setFocus(hit.i);
  }
  key(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target?.tagName === "INPUT" || e.target?.tagName === "SELECT" || e.target?.tagName === "TEXTAREA") return; // typing, not a shortcut
    const k = e.key;
    const big = e.shiftKey ? 10 : 1;
    let used = true;
    if (k === " ") this.toggle();
    else if (k === "ArrowLeft") this.stepBy(-big);
    else if (k === "ArrowRight") this.stepBy(big);
    else if (k === "Home") this.seek(0);
    else if (k === "End") this.seek(this.lastFrame);
    else if (k >= "1" && k <= "4") {
      const i = this.takes.findIndex((t) => t.take === Number(k));
      if (i >= 0) this.setFocus(i);
    } else if (k === "Enter") {
      if (this.current) this.select(this.current.take);
    } else if (k.toLowerCase() === "l") {
      this.loop = !this.loop;
      this.sync();
    } else if (k.toLowerCase() === "p") this.nextPair();
    else if (k.toLowerCase() === "f") this.fullscreen();
    else if (k.toLowerCase() === "m") this.toggleSound();
    else if ((k === "," || k === ".") && this.added) this.setOffset(this.offset + (k === "," ? -1 : 1) * big * this.frameTime);
    else if (k.toLowerCase() === "c") this.toggleLook();
    else if (k.toLowerCase() === "s") this.toggleSounds();
    else if ((k === "Delete" || k === "Backspace") && this.pickedCue >= 0) this.removeCue(this.pickedCue);
    else if (k === "Escape" && this.marking) this.toggleMark();
    else if (k === "Escape" && this.root.classList.contains("ck-max")) this.maximize(false);
    else {
      const mode = MODES.find((m) => m[2].toLowerCase() === k.toLowerCase());
      if (mode) this.setMode(mode[0]);
      else used = false;
    }
    if (used) {
      e.preventDefault();
      e.stopPropagation();
    }
  }
  get isFull() {
    return document.fullscreenElement === this.root || this.root.classList.contains("ck-max");
  }
  fullLabel() {
    const on = this.isFull;
    this.fullButton.textContent = on ? "Exit full screen" : "Full screen";
    this.fullButton.title = on ? "Back to the workflow (F or Esc)" : "Open the full review screen (F)";
    this.fullButton.classList.toggle("on", on);
    this.resize();
  }
  fullscreen() {
    // Fills the ComfyUI window rather than asking the browser for full
    // screen: embedded and desktop windows often refuse that request, and
    // some never answer it. This always works, and Esc always leaves.
    this.maximize(!this.root.classList.contains("ck-max"));
  }
  maximize(on) {
    const root = this.root;
    if (on) {
      this.home = { parent: root.parentNode, next: root.nextSibling };
      document.body.appendChild(root);
      root.classList.add("ck-max");
    } else {
      root.classList.remove("ck-max");
      const { parent, next } = this.home || {};
      if (parent?.isConnected) parent.insertBefore(root, next?.parentNode === parent ? next : null);
      this.home = null;
      this.node.graph?.setDirtyCanvas?.(true, true);
    }
    root.focus();
    this.fullLabel();
  }
}

// Bring back a node's last review after a refresh. ComfyUI forgets what
// nodes were showing, but its run history still has this node's result, and
// the preview frames stay in the temp folder until ComfyUI restarts.
async function restore(node) {
  const player = node.ckPlayer;
  if (!player || player.takes.length) return;
  const picked = node.widgets?.find((x) => x.name === "selected_take")?.value;
  const now = app.nodeOutputs?.[node.id];
  if (now?.cinemakit_takes) {
    player.load(now.cinemakit_takes, picked);
    return;
  }
  try {
    const history = await (await api.fetchApi("/history?max_items=24")).json();
    const runs = Object.values(history).sort((a, b) => (b.prompt?.[0] ?? 0) - (a.prompt?.[0] ?? 0));
    for (const run of runs) {
      const id = String(node.id);
      if (run.prompt?.[2]?.[id]?.class_type !== NODE) continue;
      const takes = run.outputs?.[id]?.cinemakit_takes;
      if (!takes?.length) continue;
      const first = new Take(takes[0]);
      const there = await fetch(first.url(0), { method: "HEAD" });
      if (!there.ok) return; // frames are gone: run the workflow again
      if (node.ckPlayer === player && !player.takes.length) player.load(takes, picked);
      return;
    }
  } catch (e) {
    // no history to read: the node simply stays empty until the next run
  }
}

app.registerExtension({
  name: "comfypromptlab.cinemakit.compare",
  setup() {
    // A run that fails or is stopped must not leave Export waiting forever.
    const failed = (why) => {
      for (const n of app.graph?._nodes || []) if (n.type === NODE) n.ckPlayer?.exportFailed(why);
    };
    api.addEventListener("execution_error", (e) => failed(String(e?.detail?.exception_message || "").slice(0, 300)));
    api.addEventListener("execution_interrupted", () => failed("The run was stopped."));
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE) return;

    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      const player = new Player(this);
      this.ckPlayer = player;
      this.addDOMWidget("cinemakit_player", "cinemakit_player", player.root, {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => 520,
      });
      this.size = [Math.max(this.size[0], 1280), Math.max(this.size[1], 1180)];
      const w = this.widgets?.find((x) => x.name === "selected_take");
      if (w) player.selected = w.value;
      return r;
    };

    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      executed?.apply(this, arguments);
      if (message?.cinemakit_takes) {
        this.ckPlayer?.load(message.cinemakit_takes, message.cinemakit_selected?.[0]);
      }
      if (message?.cinemakit_exported?.[0]) this.ckPlayer?.exported(message.cinemakit_exported[0]);
    };

    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      const w = this.widgets?.find((x) => x.name === "selected_take");
      if (w && this.ckPlayer) {
        this.ckPlayer.selected = w.value;
        this.ckPlayer.sync();
      }
      this.ckPlayer?.recallLook();
      this.ckPlayer?.recallRegion();
      this.ckPlayer?.recallCues();
      // a workflow reopened, or the page refreshed: show the last run again
      setTimeout(() => restore(this), 400);
      return r;
    };

    const removed = nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved = function () {
      this.ckPlayer?.destroy();
      this.ckPlayer = null;
      return removed?.apply(this, arguments);
    };
  },
});
