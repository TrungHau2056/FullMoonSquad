/* Cầu nối UI của chị Quỳnh (ui/) với API v1. Không sửa file nào trong ui/.
   1. Trước khi app.js chạy: lấy mọi đơn của từng shop từ backend (GET /findings?detail=true) và ghi vào window.DATA.
      Đơn demo có sẵn trong data.js giữ lời mô tả, chỉ thay số; các đơn khác dựng từ kết quả rule.
   2. Ô "Hỏi AI" ở trang đơn có thêm nút gọi Advisor thật (Claude) qua POST /api/v1/ai/advisor/run.
   3. Đề xuất ở màn Kênh bán lấy từ POST /channels/recommend, thay câu viết sẵn trong app.js.
   4. Nạp chat.js: khung hỏi đáp về đơn hàng.
   Nếu API lỗi, giao diện chạy tiếp bằng data.js như cũ. */
"use strict";
(() => {
  const API = "/api/v1";
  const OWNER = { "MCH-018": "u-018-owner", "MCH-011": "u-011-owner", "MCH-015": "u-015-owner" };
  const STATE = { OPEN: "issue", NEEDS_REVIEW: "issue", DATA_MISSING: "issue", WAIT: "wait", MATCHED: "ok" };
  const tokens = {};
  const dmy = s => (s ? s.slice(0, 10).split("-").reverse().join("/") : "");
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const bridge = (window.API_BRIDGE = { ok: false, findings: {}, advice: {}, system: null });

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

  bridge.post = post;
  bridge.token = token;

  /* Tên và việc cần làm theo reference/root_causes.csv của BTC */
  const RC = {
    IN_TRANSIT: ["Tiền đang về", "Theo dõi, chưa truy thu."],
    FEE_NOT_ACCRUED: ["Chưa hạch toán phí cổng", "Hạch toán phí theo settlement, cấn công nợ. Không khiếu nại nhà cung cấp."],
    FEE_OVERCHARGE: ["Phí cao hơn hợp đồng", "Tách phần phí đúng hợp đồng và phần vượt; khiếu nại phần vượt."],
    STALE_FEE_SCHEDULE: ["Nội bộ đang dùng biểu phí cũ", "Cập nhật biểu phí nội bộ và hạch toán phần chênh."],
    SETTLEMENT_LATE: ["Tiền về quá hạn", "Mở tra soát với nhà cung cấp, theo dõi đến khi tiền về."],
    REFUND_NOT_SYNCED: ["Đã hoàn tiền nhưng sổ chưa ghi", "Ghi nhận hoàn tiền, giảm doanh thu, đối chiếu phần phí không được hoàn."],
    COD_NOT_REMITTED: ["Hãng chưa trả tiền COD", "Đối soát vận đơn với hãng, yêu cầu bảng kê nộp tiền."],
    TRANSFER_UNMATCHED: ["Tiền chuyển khoản chưa gắn vào đơn", "Khớp theo số tiền, thời điểm, người chuyển; cấn công nợ. Không thu khách lần hai."],
    DUPLICATE_CAPTURE: ["Khách bị trừ tiền 2 lần", "Hoàn một giao dịch cho khách, ghi khoản phải trả đến khi hoàn xong."],
    PARTIAL_PAYMENT: ["Khách thanh toán thiếu", "Thu nốt phần thiếu hoặc điều chỉnh nếu chấp nhận giảm giá."],
    PLATFORM_SUBSIDY_MISSING: ["Chưa ghi trợ giá sàn", "Ghi nhận doanh thu trợ giá sàn."],
    COMMISSION_NOT_ACCRUED: ["Chưa hạch toán hoa hồng sàn", "Hạch toán hoa hồng theo dòng settlement, đóng công nợ."],
    PROVIDER_HOLD: ["Đối tác đang giữ tiền", "Bổ sung chứng từ theo lý do giữ tiền, theo dõi ngày nhả tiền."],
    SHIPPING_OMITTED: ["Tiền về thiếu phí ship", "Yêu cầu đối tác trả bổ sung phí ship đã thu."],
    CHARGEBACK: ["Bị ghi nợ tranh chấp thẻ", "Lập hồ sơ giao hàng và hóa đơn, khiếu nại trong hạn."],
    CANCEL_NOT_REFUNDED: ["Đơn hủy nhưng chưa hoàn khách", "Hoàn tiền cho khách. Phí cổng có thể không được trả lại."],
    ORDER_MAPPING_ERROR: ["Thanh toán gắn sai đơn", "Sửa liên kết theo mã tham chiếu cổng, mở lại công nợ đúng đơn."],
    FALSE_PAYMENT_SUCCESS: ["Máy POS báo thành công nhưng không có tiền", "Đối chiếu log máy với cổng; thu lại khách hoặc ghi nhận thất thoát."],
    CASH_DRAWER_SHORT: ["Tiền mặt cuối ca bị thiếu", "Truy ca thu ngân, bồi hoàn hoặc ghi nhận thiếu quỹ."],
    WITHHOLDING_NOT_ACCRUED: ["Chưa ghi khoản khấu trừ trên tiền về", "Hạch toán khoản khấu trừ theo dòng settlement."],
    PAYOUT_NETTING: ["Bị phạt dù giao đúng hạn", "Khiếu nại kèm mốc thời gian giao hàng, yêu cầu hoàn phạt."],
  };
  const PNAME = { JNT: "J&T", CASH: "Tiền mặt", BANK_TRANSFER: "Chuyển khoản", TIKTOK: "TikTok Shop", SHOPEE: "Shopee",
                  VIETQR: "VietQR", ONEPAY: "OnePay", MOMO: "MoMo", ZALOPAY: "ZaloPay", VNPAY: "VNPAY", GHN: "GHN", GHTK: "GHTK" };
  const SRC = m => ({ COD: "carrier", ESCROW: "market", CASH: "oms", TRANSFER: "bank" }[m] || "gateway");
  const KIND = { REFUND: "refund", LEDGER_FIX: "book", LINK_CORRECTION: "link", CASH_SHORTAGE_REVIEW: "claim" };
  const STEP = { ORD: "Đơn hàng", PAY: "Thanh toán", TXN: "Giao dịch cổng", SHP: "Vận đơn", STL: "Tiền về từ đối tác", BNK: "Ngân hàng",
                 GL: "Sổ kế toán", AR: "Sổ công nợ", REF: "Hoàn tiền", CNT: "Kiểm quỹ" };
  const num = n => Math.abs(n).toLocaleString("en-US");
  const time = s => (s ? `${s.slice(11, 16)} ${dmy(s)}` : "");

  function toOrder(f, shop) {
    const p = PNAME[f.provider] || f.provider || "", state = STATE[f.status] || "issue", rc = f.root_cause_code;
    const net = f.entitled_net_vnd ?? f.contractual_net_vnd ?? null, due = dmy(f.expected_payout_date), age = f.days_overdue || 0;
    const o = { id: f.order_id, shop, ch: f.channel, p, src: SRC(f.method), date: dmy(f.order_time), net, got: f.received_vnd || 0,
      exp: f.open_exposure_vnd || 0, state, rc, pr: f.priority || "P3", ct: f.contract_id || "", age, due,
      grace: dmy(f.grace_end_date), review: dmy(f.recheck_date || f.grace_end_date), cust: rc === "PARTIAL_PAYMENT",
      title: state === "ok" ? undefined : (RC[rc] || [rc])[0], chain: [], calc: [], dates: [], terms: "", acts: [] };
    if (state === "ok") return o;
    o.why = (f.reasoning || []).join(" ") || (RC[rc] || ["", ""])[0];
    o.todo = (RC[rc] || ["", "Kiểm tra chứng từ."])[1];
    o.short = o.exp ? `${o.exp > 0 ? "Thiếu" : "Thừa"} ${num(o.exp)}${due ? `, hạn ${due}` : ""}` : due ? `Hạn ${due}` : o.title;
    o.terms = (f.date_reasoning || []).join(" ");
    const b = f.net_breakdown || {};
    if (net != null && b.customer_paid != null) {
      o.calc = [["Khách thanh toán", b.customer_paid], ["Trợ giá sàn", b.platform_subsidy], ["Phí thanh toán", -(b.processing_fee || 0)],
                ["Hoa hồng sàn", -(b.commission || 0)], ["Khấu trừ", -(b.withholding || 0)], ["Phí giao hàng shop chịu", -(b.shipping_merchant || 0)]]
        .filter(([, n]) => n).concat([[`${p || "Đối tác"} phải trả shop`, net]]);
    }
    o.dates = [["Ngày đặt hàng", time(f.order_time)], ...(due ? [["Hạn thanh toán", due]] : []), ...(age > 0 ? [["Trễ hạn", `${age} ngày`]] : []),
               ...(state === "wait" && o.review ? [["Kiểm tra lại", o.review]] : [])].filter(r => r[1]);
    const refs = (f.evidence_refs || []).filter(r => STEP[r.split("-")[0]]);
    o.chain = refs.map(r => [STEP[r.split("-")[0]], r, "ok", ""]);
    if (state === "wait") o.chain.push([`${p} chuyển tiền`, "Chưa đến hạn", "wait", ""]);
    else if (o.exp > 0 && !refs.some(r => /^(STL|BNK)/.test(r))) o.chain.push([`${p} chuyển tiền`, "Chưa có", "miss", ""]);
    o.acts = (f.recommended_actions || []).map((a, i) => ({
      id: "A" + (i + 1), kind: KIND[a.action_type] || "claim", name: a.label.replace(/\bprovider\b/g, p || "đối tác"), amt: a.amount_vnd,
      to: a.action_type === "REFUND" || a.action_type === "COLLECT_BALANCE" ? "Khách hàng" : a.action_type === "CASH_SHORTAGE_REVIEW" ? "Cửa hàng"
        : a.action_type === "LEDGER_FIX" ? "Sổ kế toán" : a.action_type === "LINK_CORRECTION" ? "Phần mềm bán hàng" : p,
      note: a.recipient || "", msg: "" }));
    if (state === "issue" && !o.acts.length) o.acts = [{ id: "A1", kind: "book", name: "Kiểm tra và điều chỉnh sổ", amt: Math.abs(o.exp), to: "Sổ kế toán", note: "", msg: "" }];
    return o;
  }

  async function shopFindings(shop) {
    const user = OWNER[shop], out = [];
    let cursor = "";
    do {
      const r = await fetch(`${API}/findings?detail=true&limit=200${cursor ? "&cursor=" + encodeURIComponent(cursor) : ""}`,
        { headers: { Authorization: "Bearer " + (await token(user)) } });
      if (!r.ok) throw new Error(`findings ${shop}: ${r.status}`);
      const page = await r.json();
      out.push(...page.data);
      cursor = page.next_cursor || "";
    } while (cursor);
    return out;
  }

  /* Mỗi shop: lấy mọi đơn từ API. Đơn có sẵn trong data.js giữ lời mô tả của UI, chỉ thay số; đơn khác dựng từ kết quả rule.
     Bỏ các dòng gộp (cells) của shop đó vì danh sách đã đủ đơn. */
  async function syncOrders() {
    const D = window.DATA;
    bridge.system = await fetch(API + "/system").then(r => r.json());
    const shops = Object.keys(D.shops).filter(s => OWNER[s]);
    const [lists, recs] = await Promise.all([Promise.all(shops.map(shopFindings)), Promise.all(shops.map(s => post(OWNER[s], "/channels/recommend")))]);
    shops.forEach((s, i) => { if (recs[i].ok) bridge.advice[s] = recs[i].data.advice; });
    shops.forEach((shop, i) => {
      for (const f of lists[i]) {
        bridge.findings[f.order_id] = f;
        const o = D.orders.find(x => x.id === f.order_id);
        if (!o) { D.orders.push(toOrder(f, shop)); continue; }
        const set = (k, v) => { if (v !== null && v !== undefined && v !== "") o[k] = v; };
        set("net", f.entitled_net_vnd); set("got", f.received_vnd); set("exp", f.open_exposure_vnd);
        set("rc", f.root_cause_code); set("pr", f.priority); set("ct", f.contract_id);
        set("due", dmy(f.expected_payout_date)); set("grace", dmy(f.grace_end_date)); set("state", STATE[f.status]);
      }
      D.cells = D.cells.filter(c => c.shop !== shop);
    });
    bridge.ok = true;
  }

  /* ADVICE là bảng câu viết sẵn của app.js. Shop nào backend trả lời thì thay cả bảng của shop đó. */
  function syncAdvice() {
    for (const [shop, list] of Object.entries(bridge.advice)) {
      ADVICE[shop] = Object.fromEntries(list.map(a => [a.channel, { rec: esc(a.headline), why: esc(a.reason), vp: esc(a.vpbank_product), cmp: esc(a.vpbank_condition) }]));
    }
    if (route()[0] === "kenh") render(true);
  }

  function loadApp() {
    const s = document.createElement("script");
    s.src = "app.js";
    s.onload = () => { syncAdvice(); const c = document.createElement("script"); c.src = "chat.js"; document.body.appendChild(c); };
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
