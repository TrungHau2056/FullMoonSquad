/* Cầu nối UI của chị Quỳnh (ui/) với API v1. Không sửa file nào trong ui/.
   1. Trước khi app.js chạy: lấy kết quả rule của từng đơn trong data.js từ backend
      (net, đã về, exposure, mã nguyên nhân, ưu tiên, hạn, trạng thái) và ghi đè lên window.DATA.
   2. Ô "Hỏi AI" ở trang đơn có thêm nút gọi Advisor thật (Claude) qua POST /api/v1/ai/advisor/run.
   Nếu API lỗi, giao diện chạy tiếp bằng data.js như cũ. */
"use strict";
(() => {
  const API = "/api/v1";
  const OWNER = { "MCH-018": "u-018-owner", "MCH-011": "u-011-owner", "MCH-015": "u-015-owner" };
  const STATE = { OPEN: "issue", NEEDS_REVIEW: "issue", DATA_MISSING: "issue", WAIT: "wait", MATCHED: "ok" };
  const tokens = {};
  const dmy = s => (s ? s.slice(0, 10).split("-").reverse().join("/") : "");
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const bridge = (window.API_BRIDGE = { ok: false, findings: {}, system: null });

  async function token(user) {
    if (!tokens[user]) {
      const r = await fetch(API + "/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user_id: user }) });
      tokens[user] = (await r.json()).access_token;
    }
    return tokens[user];
  }
  async function post(user, path, body) {
    const r = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + (await token(user)), "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify(body || {}),
    });
    return { ok: r.ok, status: r.status, data: await r.json().catch(() => ({})) };
  }

  async function syncOrders() {
    const D = window.DATA;
    bridge.system = await fetch(API + "/system").then(r => r.json());
    await Promise.all(D.orders.map(async o => {
      const user = OWNER[o.shop];
      if (!user) return;
      const r = await post(user, "/reconcile/order", { order_id: o.id });
      if (!r.ok) return;
      const f = r.data.finding;
      bridge.findings[o.id] = f;
      const set = (k, v) => { if (v !== null && v !== undefined && v !== "") o[k] = v; };
      set("net", f.entitled_net_vnd);
      set("got", f.received_vnd);
      set("exp", f.open_exposure_vnd);
      set("rc", f.root_cause_code);
      set("pr", f.priority);
      set("ct", f.contract_id);
      set("due", dmy(f.expected_payout_date));
      set("grace", dmy(f.grace_end_date));
      set("state", STATE[f.status]);
    }));
    bridge.ok = true;
  }

  function loadApp() {
    const s = document.createElement("script");
    s.src = "app.js";
    document.body.appendChild(s);
  }

  /* Nút AI thật trong ô "Hỏi AI" của trang đơn (#/don/ORD-xxxxx). */
  function orderId() {
    const m = location.hash.match(/ORD-[A-Z0-9]{4,6}/);
    return m && m[0];
  }
  function addRealAI() {
    const asks = document.querySelector(".asks");
    if (!asks || asks.querySelector("[data-real-ai]")) return;
    const oid = orderId(), o = oid && window.DATA.orders.find(x => x.id === oid);
    if (!o || !OWNER[o.shop]) return;
    const b = document.createElement("button");
    b.className = "pill";
    b.dataset.realAi = "1";
    b.type = "button";
    b.textContent = "Hỏi AI thật (Claude)";
    asks.appendChild(b);
    b.addEventListener("click", async e => {
      e.stopPropagation();
      const card = asks.parentElement;
      let out = card.querySelector(".ans-real");
      if (!out) { out = document.createElement("div"); out.className = "ans ans-real"; card.appendChild(out); }
      b.disabled = true;
      out.innerHTML = "AI đang đọc chứng từ của đơn, khoảng 10–30 giây…";
      const r = await post(OWNER[o.shop], "/ai/advisor/run", { order_id: oid });
      b.disabled = false;
      const run = r.data || {};
      if (!r.ok) { out.innerHTML = `Chưa gọi được AI (${esc(run.detail || r.status)}). Số liệu của rule không bị ảnh hưởng.`; return; }
      out.innerHTML = run.output
        ? `<p style="white-space:pre-wrap">${esc(run.output.text)}</p><p class="note">${esc(run.model)} · kiểm tra: ${esc(run.status)} · nguồn: ${esc((run.output.evidence_refs || []).join(", "))}</p>`
        : `<p>AI trả lời không qua kiểm tra (${esc(run.status)}) nên bị chặn. Màn hình chỉ giữ kết quả rule.</p>`;
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const main = document.getElementById("main");
    main.innerHTML = '<p style="padding:32px;color:#5b6475">Đang lấy kết quả đối soát từ hệ thống…</p>';
    try { await syncOrders(); } catch (e) { console.warn("API bridge: dùng data.js vì API lỗi", e); }
    loadApp();
    new MutationObserver(addRealAI).observe(document.getElementById("main"), { childList: true, subtree: true });
  });
})();
