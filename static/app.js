// stylemake 화면 — AI가 준 글은 모두 textContent 로만 넣는다.
const $ = (s) => document.querySelector(s);
let S = null; // /api/state

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : String(k));
  return el;
}
const safeUrl = (u) => /^https?:\/\//.test(u || "") ? u : null;
const VIA = { claude: "Claude (브라우저 · MCP)", gemini_api: "제미나이 무료 키", rules: "AI 없이 기본 규칙" };

function toast(msg, ms = 3500) {
  const t = $("#toast"); t.textContent = msg; t.style.display = "block";
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.style.display = "none"), ms);
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

async function runJob(kind, params, box, btn) {
  if (btn) btn.disabled = true;
  if (box) box.replaceChildren(h("p", { class: "hint" }, h("span", { class: "spin" }), "만드는 중… (Claude가 브라우저로 찾으면 몇 분 걸려요)"));
  try {
    const job = await post(`/api/jobs/${kind}`, params);
    for (;;) {
      await new Promise((r) => setTimeout(r, 2000));
      const j = await api(`/api/jobs/${job.id}`);
      if (j.status === "done") return j.result;
      if (j.status === "error") throw new Error(j.error);
    }
  } catch (e) {
    if (box) box.replaceChildren(h("p", { class: "notes" }, "실패: " + e.message));
    throw e;
  } finally { if (btn) btn.disabled = false; }
}

// ---------- 탭 ----------
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#tabs button, .tab").forEach((x) => x.classList.remove("on"));
  b.classList.add("on"); $("#" + b.dataset.tab).classList.add("on");
  location.hash = b.dataset.tab;
}));
if (location.hash) document.querySelector(`#tabs button[data-tab="${location.hash.slice(1)}"]`)?.click();

// ---------- 공통 ----------
const itemById = (id) => S.items.find((i) => i.id === id);
function viaLine(r) {
  return [h("p", { class: "via" }, `만든 방법: ${VIA[r.via] || r.via} · ${r.made || ""}`),
    r.notes?.length ? h("details", {}, h("summary", { class: "via" }, "건너뛴 방법 보기"), h("p", { class: "notes" }, r.notes.join("\n"))) : null];
}
function links(obj) {
  return h("div", { class: "links" }, Object.entries(obj || {}).map(([k, u]) => safeUrl(u) && h("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, k + " ↗")));
}

// ---------- 오늘 ----------
function renderPlan(p) {
  const box = $("#plan");
  if (!p) { box.replaceChildren(h("p", { class: "hint" }, "아직 오늘 코디가 없어요. 「지금 다시 짜기」를 누르거나 알림 시각을 기다리세요.")); return; }
  const w = p.weather;
  box.replaceChildren(
    h("div", { class: "card" },
      w ? h("div", { class: "weather" }, h("span", {}, h("b", {}, `${Math.round(w.tmin)}~${Math.round(w.tmax)}℃`)),
        h("span", {}, w.sky), h("span", {}, `체감 ${Math.round(w.feels_min)}~${Math.round(w.feels_max)}℃`),
        h("span", {}, `비 ${w.rain}%`), h("span", {}, `바람 ${w.wind}km/h`), w.uv != null ? h("span", {}, `자외선 ${w.uv}`) : null)
        : h("p", { class: "hint" }, "날씨를 못 읽었어요"),
      h("h3", { style: "margin-top:10px" }, "일정"),
      p.events?.length ? h("ul", {}, p.events.map((e) => h("li", {}, `${e.time} ${e.title}${e.where ? " @" + e.where : ""}`)))
        : h("p", { class: "hint" }, `일정 없음 (읽은 곳: ${p.calendar_via})`)),
    h("div", { class: "card" },
      h("h3", {}, p.summary || "오늘의 코디"),
      h("div", { class: "outfit" }, (p.items || []).map((x) => {
        const it = itemById(x.id);
        return it && h("figure", { onclick: () => openEdit(it.id) }, h("img", { src: `/photos/${it.id}`, alt: it.name || "" }), h("figcaption", {}, x.why));
      })),
      p.extra?.length ? [h("b", {}, "있으면 좋은 옷"), h("ul", {}, p.extra.map((t) => h("li", {}, t)))] : null,
      p.tips?.length ? [h("b", {}, "오늘의 팁"), h("ul", {}, p.tips.map((t) => h("li", {}, t)))] : null,
      p.hair ? h("p", {}, h("b", {}, "헤어 "), p.hair) : null,
      viaLine(p)));
}
$("#make-plan").addEventListener("click", async (e) => {
  try { const p = await runJob("plan", {}, $("#plan"), e.target); await load(); renderPlan(p); notifyPlan(p, true); } catch {}
});

// 열어 둔 화면에서도 아침 알림 (브라우저 알림 허용 시)
function notifyPlan(p, quiet) {
  if (!p || localStorage.notified === p.date || !("Notification" in window)) return;
  localStorage.notified = p.date;
  if (quiet || Notification.permission !== "granted") return;
  new Notification("오늘의 스타일", { body: `${p.weather ? p.weather.sky + " " + Math.round(p.weather.tmin) + "~" + Math.round(p.weather.tmax) + "℃ · " : ""}${p.summary || ""}` });
}
if ("Notification" in window && Notification.permission === "default") {
  document.addEventListener("click", () => Notification.requestPermission(), { once: true });
}
setInterval(async () => {
  try { const { plan } = await api("/api/plan"); if (plan && plan.made !== S.today?.made) { S.today = plan; renderPlan(plan); notifyPlan(plan); } } catch {}
}, 5 * 60 * 1000);

// ---------- 옷장 ----------
function renderGrid() {
  const cat = $("#f-cat").value, season = $("#f-season").value, text = $("#f-text").value.trim();
  const list = S.items.filter((i) => (!cat || i.category === cat) && (!season || i.season.includes(season))
    && (!text || `${i.name} ${i.color} ${i.note}`.includes(text))).reverse();
  $("#count").textContent = `${S.items.length}벌`;
  $("#grid").replaceChildren(...(list.length ? list.map((i) => h("div", { class: "item", onclick: () => openEdit(i.id) },
    h("img", { src: `/photos/${i.id}`, alt: i.name || "", loading: "lazy" }),
    h("div", { class: "cap" }, h("b", {}, i.name || "(이름 없음)"),
      [i.category, i.color, ...i.season, ...i.style].filter(Boolean).map((t) => h("span", { class: "tag" }, t)))))
    : [h("p", { class: "hint" }, "옷 사진을 올려 주세요. 사진은 이 PC의 data/photos 에만 저장돼요.")]));
}
["#f-cat", "#f-season", "#f-text"].forEach((s) => $(s).addEventListener("input", renderGrid));

async function upload(files) {
  const auto = $("#autotag").checked;
  let n = 0;
  for (const f of files) {
    if (!f.type.startsWith("image/")) continue;
    try {
      const r = await api("/api/items", { method: "POST", body: f, headers: { "X-Auto-Tag": auto ? "1" : "0" } });
      S.items.push(r.item); n++; renderGrid();
      if (r.job) waitTag(r.job);
    } catch (e) { toast(`${f.name}: ${e.message}`); }
  }
  if (n) toast(`${n}장 올렸어요${auto ? " — AI가 태그를 다는 중" : ""}`);
}
async function waitTag(jid) {
  for (let k = 0; k < 400; k++) {
    await new Promise((r) => setTimeout(r, 3000));
    const j = await api(`/api/jobs/${jid}`).catch(() => null);
    if (!j || j.status === "error") return;
    if (j.status === "done") { const it = j.result.item; const idx = S.items.findIndex((x) => x.id === it.id); if (idx >= 0) S.items[idx] = it; renderGrid(); return; }
  }
}
$("#upload").addEventListener("change", (e) => { upload([...e.target.files]); e.target.value = ""; });
const drop = $("#drop");
["dragover", "dragenter"].forEach((ev) => document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => document.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
document.addEventListener("drop", (e) => { if (e.dataTransfer?.files?.length) { document.querySelector('[data-tab="closet"]').click(); upload([...e.dataTransfer.files]); } });

// 편집 창
let editing = null;
function checks(box, all, have, name) {
  box.replaceChildren(...all.map((v) => h("label", { class: "chip" }, h("input", { type: "checkbox", name, value: v, checked: have.includes(v) || false }), v)));
}
function openEdit(id) {
  const it = itemById(id); if (!it) return;
  editing = id; const f = $("#edit-form");
  $("#edit-img").src = `/photos/${id}`;
  f.elements.name.value = it.name; f.color.value = it.color; f.note.value = it.note;
  f.category.replaceChildren(h("option", {}, ""), ...S.categories.map((c) => h("option", { selected: c === it.category || false }, c)));
  checks($("#edit-season"), S.seasons, it.season, "season");
  checks($("#edit-style"), S.styles, it.style, "style");
  $("#edit-meta").textContent = `올린 날 ${it.added}${it.tagged_by ? " · 태그: " + (VIA[it.tagged_by] || it.tagged_by) : ""}`;
  $("#edit").showModal();
}
$("#edit-form").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "save") return;
  const f = e.target;
  const body = { name: f.elements.name.value, category: f.category.value, color: f.color.value, note: f.note.value,
    season: [...f.querySelectorAll('[name=season]:checked')].map((x) => x.value),
    style: [...f.querySelectorAll('[name=style]:checked')].map((x) => x.value) };
  const r = await api(`/api/items/${editing}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  S.items[S.items.findIndex((x) => x.id === editing)] = r.item; renderGrid();
});
$("#edit-tag").addEventListener("click", async (e) => {
  try {
    const r = await runJob("tag", { id: editing }, null, e.target);
    S.items[S.items.findIndex((x) => x.id === r.item.id)] = r.item;
    openEdit(r.item.id); renderGrid(); toast(`태그 완료 — ${VIA[r.via] || r.via}`);
  } catch (err) { toast("태그 실패: " + err.message); }
});
$("#edit-del").addEventListener("click", async () => {
  const it = itemById(editing);
  if (!confirm(`「${it.name || "이 옷"}」 사진과 정보를 지울까요? 되돌릴 수 없어요.`)) return;
  await api(`/api/items/${editing}`, { method: "DELETE" });
  S.items = S.items.filter((x) => x.id !== editing); $("#edit").close(); renderGrid();
});

// ---------- 추천 셋 ----------
function renderRecs(kind, r) {
  const box = $(`#${kind}-out`);
  if (!r) { box.replaceChildren(); return; }
  const cards = (r.recs || []).map((x) => h("div", { class: "card" },
    h("h3", {}, x.kind || x.name),
    kind === "missing" ? h("div", {}, [x.category, x.color, x.style].filter(Boolean).map((t) => h("span", { class: "tag" }, t))) : null,
    h("p", {}, x.why), x.care ? h("p", { class: "hint" }, "손질: " + x.care) : null,
    x.price ? h("p", { class: "hint" }, "가격: " + x.price) : null,
    safeUrl(x.url) ? h("div", { class: "links" }, h("a", { href: x.url, target: "_blank", rel: "noopener noreferrer" }, "상품 페이지 ↗")) : null,
    links(x.links)));
  const listing = r.listing?.length ? h("div", { class: "card" }, h("h3", {}, "네이버쇼핑 검색 결과"),
    h("div", { class: "listing" }, r.listing.map((l) => safeUrl(l.url) && h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer" },
      safeUrl(l.image) ? h("img", { src: l.image, alt: "", loading: "lazy", referrerpolicy: "no-referrer" }) : null,
      h("div", {}, l.title), h("b", {}, l.price ? Number(l.price).toLocaleString() + "원" : ""), h("div", { class: "via" }, l.mall))))) : null;
  box.replaceChildren(h("p", {}, r.summary || ""), ...cards, listing || "", ...viaLine(r).filter(Boolean));
}
document.querySelectorAll("[data-job]").forEach((b) => b.addEventListener("click", async () => {
  const kind = b.dataset.job;
  const params = kind === "products" ? { kind: $("#prod-kind").value, query: $("#prod-query").value.trim() } : { wish: $(`#${kind}-wish`).value.trim() };
  try { renderRecs(kind, await runJob(kind, params, $(`#${kind}-out`), b)); } catch {}
}));

// ---------- 설정 ----------
const AI_NAMES = { claude: "Claude — 브라우저의 제미나이 웹(무료) · 구글 캘린더 MCP · 쇼핑몰 검색", gemini_api: "제미나이 API — 무료 키만 (결제 관문을 거침)", rules: "AI 없이 기본 규칙" };
function renderSettings() {
  const s = S.settings, f = $("#set-form");
  f.city.value = s.city; f.notify_time.value = s.notify_time; f.ics_url.value = s.ics_url; f.calendar_via_claude.checked = s.calendar_via_claude;
  for (const [k, v] of Object.entries(s.profile)) if (f[`p.${k}`]) f[`p.${k}`].value = v;
  const order = [...s.ai_order, ...Object.keys(AI_NAMES).filter((k) => !s.ai_order.includes(k))];
  const box = $("#ai-order");
  const draw = () => box.replaceChildren(...order.map((k, i) => h("div", {},
    h("input", { type: "checkbox", "data-k": k, checked: s.ai_order.includes(k) || k === "rules" || false, disabled: k === "rules" || false }),
    h("button", { type: "button", onclick: () => { if (i) { [order[i - 1], order[i]] = [order[i], order[i - 1]]; draw(); } } }, "↑"),
    h("span", {}, `${i + 1}. ${AI_NAMES[k]}`))));
  draw();
  const a = S.ai;
  $("#ai-status").textContent = [
    a.claude ? `Claude Code: 있음 (브라우저: ${a.browser})` : "Claude Code: 없음 (이 PC에 claude 명령이 없어요)",
    a.free_key ? `제미나이 무료 키: 넣음 (${a.model})` : "제미나이 무료 키: 아직 안 넣음 → API는 결제 승인 없이는 쓰지 않아요 (whatareaidoing의 set-free-gemini-key로 넣기)",
    a.naver_api ? "네이버 검색 API: 있음" : "네이버 검색 API: 없음 (NAVER_CLIENT_ID · SECRET 넣으면 상품 목록을 바로 보여줘요)",
    a.ntfy ? "폰 푸시(ntfy): 켬" : "폰 푸시(ntfy): 끔 — 폰은 사이트를 열어 두면 브라우저 알림",
  ].join(" · ");
  $("#ai-order").dataset.order = "";
  $("#set-form").onsubmit = async (e) => {
    e.preventDefault();
    const profile = {};
    for (const k of Object.keys(s.profile)) if (f[`p.${k}`]) profile[k] = f[`p.${k}`].value.trim();
    const ai_order = order.filter((k) => box.querySelector(`[data-k="${k}"]`).checked);
    try {
      const r = await post("/api/settings", { city: f.city.value.trim(), notify_time: f.notify_time.value, ics_url: f.ics_url.value.trim(),
        calendar_via_claude: f.calendar_via_claude.checked, ai_order, profile });
      S.settings = r.settings; $("#set-msg").textContent = `저장했어요 (${r.settings.city} ${r.settings.lat.toFixed(2)}, ${r.settings.lon.toFixed(2)})`;
      hint();
    } catch (err) { $("#set-msg").textContent = "저장 실패: " + err.message; }
  };
}
function hint() {
  const m = S.morning;
  $("#morning-hint").textContent = `매일 ${S.settings.notify_time}에 ${S.settings.city} 날씨와 일정으로 코디를 짜서 알려 드려요 (이 서버가 켜져 있을 때).`
    + (m.running ? " 지금 만드는 중…" : "") + (m.error ? ` 마지막 오류: ${m.error}` : "");
}

async function load() {
  S = await api("/api/state");
  const opt = (sel, list) => $(sel).replaceChildren($(sel).options[0], ...list.map((v) => h("option", {}, v)));
  opt("#f-cat", S.categories); opt("#f-season", S.seasons);
  renderGrid(); renderSettings(); hint();
}
load().then(() => {
  renderPlan(S.today); notifyPlan(S.today, true);
  for (const k of ["missing", "hair", "products"]) renderRecs(k, S.results[k]);
}).catch((e) => toast("불러오기 실패: " + e.message));
