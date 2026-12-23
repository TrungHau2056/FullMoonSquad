/* Duyệt, ghi kết quả, nhật ký và chia sẻ doanh thu chạy thật. Nạp sau app.js.
   app.js tự đổi trạng thái trong bộ nhớ. File này giữ nguyên hộp thoại của app.js, gửi quyết định lên API v1, rồi dựng lại
   các thẻ việc và nhật ký theo đúng những gì backend đang lưu. Backend từ chối thì màn hình quay về trạng thái đã lưu. */
"use strict";
(() => {
  const bridge = window.API_BRIDGE, EMPTY = { actions: [], log: [] };

  /* app.css còn một luật cũ cho .cg (lưới hai cột) đè lên bảng hiệu quả kênh, làm các dòng xếp lệch nhau */
  /* .info vừa là màu chữ vừa là nút tròn 32px: khối số tiền của đơn "đang về" bị bóp lại và tràn ngang */
  document.head.insertAdjacentHTML("beforeend", `<style>.dash .cg{display:block}
.info:not(button){display:revert;width:auto;height:auto;border-radius:0;place-items:normal;color:var(--sky);cursor:auto} .info:not(button):hover{background:transparent;color:var(--sky)} .amt.info{display:block}
@media (max-width:860px){.amt.info,.amt.info:hover{width:100%;background:#f3f5f7;border-radius:12px} .demo select,.demo button{min-height:34px} .in,input:not([type=checkbox]):not([type=radio]),textarea,.sheet select{font-size:16px!important}
.info.sm{position:relative} .info.sm:after{content:"";position:absolute;inset:-10px}
.main .line.src>div:first-child{flex:1 1 100%} .main .line.src .srcact{margin-left:0} .main .line.src .chip{margin-left:4px}}
.dtop{overflow-y:hidden} .dtop,.snav,.tabs{scrollbar-width:none} .dtop::-webkit-scrollbar,.snav::-webkit-scrollbar,.tabs::-webkit-scrollbar{display:none}
.sheet{max-height:calc(100dvh - 32px)} #toast{z-index:8}
@media (min-width:861px){.main{padding-bottom:96px}}
@media (max-width:860px){.info.sm{width:32px;height:32px}}
</style>`);
  /* trên điện thoại, thanh mục và thanh thẻ cuộn ngang: đưa mục đang mở vào giữa, nếu không người dùng không biết đang ở mục nào */
  const centre = () => document.querySelectorAll("#main .snav [aria-current], #main .tabs [aria-selected=true]").forEach(x => { const p = x.parentElement; if (p.scrollWidth > p.clientWidth) p.scrollLeft = x.offsetLeft - p.offsetLeft - (p.clientWidth - x.offsetWidth) / 2; });
  new MutationObserver(centre).observe(document.getElementById("main"), { childList: true });
  const brand = () => document.querySelector("#head .brand")?.setAttribute("aria-label", "Về trang chính");
  new MutationObserver(brand).observe(document.getElementById("head"), { childList: true, subtree: true }); brand();
  new MutationObserver(() => { const h = sheet.querySelector("h2"); if (h) { h.id = "sheet-t"; sheet.setAttribute("aria-labelledby", "sheet-t"); } }).observe(sheet, { childList: true });

  window.askBox = () => ""; // trang đơn dùng chung trợ lý AI ở góc màn hình
  window.botPanel = () => { if (!document.getElementById("bot")) { const el = document.createElement("div"); el.id = "bot"; el.hidden = true; document.body.appendChild(el); } const el = document.getElementById("bot"); el.hidden = true; el.innerHTML = ""; };

  /* Chưa có database chung thì mỗi lượt gọi có thể rơi vào một máy chủ khác, việc vừa duyệt sẽ biến mất.
     Khi đó để app.js tự xử lý trong trình duyệt như bản mẫu và báo cho người dùng biết. */
  if (bridge.system && bridge.system.state_shared === false) {
    render(true);
    bridge.offline("Chưa nối được nơi lưu dữ liệu. Thao tác chỉ lưu tạm trong trình duyệt này.");
    return;
  }

  const store = {}; // shop → dữ liệu lần đọc gần nhất
  const uid = (role, shop = S.shop) => `u-${shop.slice(4)}-${role === "own" ? "owner" : "acct"}`;
  const ROLE = { accountant: "acc", owner: "own", approver2: "mgr" };
  const MGR = { name: "Người duyệt thay", title: "Duyệt lần 2" }, AI = { name: "Trợ lý AI", title: "Tự động" };
  const CLAIM = ["CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST", "COLLECT_BALANCE", "CASH_SHORTAGE_REVIEW"];
  const NAME = { JNT: "J&T", MOMO: "MoMo", ZALOPAY: "ZaloPay", ONEPAY: "OnePay", VIETQR: "VietQR", SHOPEE: "Shopee", TIKTOK: "TikTok Shop", BANK_TRANSFER: "Chuyển khoản", LAZADA: "Lazada", FACEBOOK: "Facebook" };
  const FROM = { CONTRACT: "Hợp đồng", PARTNER_NOTICE: "Thông báo của đối tác", MANUAL: "Nhập tay" };
  const PROOF = { REFUND: "refund", CASH_SHORTAGE_REVIEW: "journal" };
  const money = s => s.replace(/(\d{1,3}(?:\.\d{3})+|\d+)\s?₫/g, (_, n) => n.replace(/\./g, ",") + " VND");
  const day = iso => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "");

  async function api(promise) {
    let r;
    try { r = await promise; } catch { throw new Error("Mất kết nối, chưa lưu được. Thử lại sau."); }
    if (!r.ok) throw new Error(r.data.detail || "Chưa lưu được. Thử lại sau.");
    return r.data;
  }

  /* ---------- đọc từ backend ---------- */
  async function pull(shop) {
    const get = p => api(bridge.get(uid("own", shop), p));
    const all = async () => { // đọc hết mọi trang: thiếu một đề xuất thì màn hình sẽ mời duyệt lại việc đã duyệt
      const out = [];
      for (let cur = ""; cur !== null;) { const r = await get(`/actions?limit=200${cur && `&cursor=${encodeURIComponent(cur)}`}`); out.push(...r.data); cur = r.next_cursor || null; }
      return out;
    };
    const [actions, log, consent, settings, contracts, sources, reviews, tasks, credits, period] = await Promise.all([all(), get("/audit?limit=200"), get("/consent"),
      get("/settings"), get("/contracts"), get("/sources"), get("/ai/reviews"), get("/tasks"), get("/credits"), get("/period")]);
    return { actions, log: log.data, logMore: !!log.next_cursor, consent, settings, contracts: contracts.data, sources: sources.data, reviews, tasks: tasks.data, credits, period };
  }

  function fill(a, x) {
    const last = x.info_requests.at(-1), out = x.outcome || {};
    const signed = [x.approval_1, x.approval_2].filter(Boolean).map(s => ROLE[s.role]);
    Object.assign(a, { aid: x.action_id, ai: (x.draft || {}).written_by === "ai", amt: x.amount_vnd, two: x.required_approvals > 1, got: x.recovered_vnd, by: signed });
    const w = x.draft || {}; // bỏ lời nhắn điền sẵn lúc tạo việc ở bản cũ, và lời giải thích cho chủ shop: không phải tin gửi đi
    if (w.text && hasMsg(a) && w.kind !== "owner_explanation" && (w.written_by !== "rule" || w.edited_by)) a.msg = money(w.text);
    if (last) { a.ques = last.comment; a.ans = x.approval_1 ? x.approval_1.comment : ""; }
    if (x.outcome) Object.assign(a, { sent: out.amount_vnd || x.amount_vnd, ref: out.external_ref, rem: day(out.remind_on) });
    if (x.rejection) Object.assign(a, { rejBy: ROLE[x.rejection.role], why2: x.rejection.comment });
    const said = x.replies.map(r => r.reply), quiet = said.length - 1 - said.findLastIndex(r => r !== "pending");
    a.esc = Math.min(quiet, 3);
    a.mk = /-owner$/.test(x.maker) ? "own" : /-acct$/.test(x.maker) ? "acc" : ""; // người lập tay không tự duyệt việc của mình
    const sent = a.kind === "claim" ? "track" : a.kind === "refund" ? "wait" : "closed";
    a.st = { PROPOSED: last ? "back" : "p1", REVIEWED: "p2", APPROVED: "ok", REJECTED: "rej", CANCELLED: "cancel",
             COMPLETED_EXTERNALLY: sent, PARTLY_RECOVERED: "part", CLOSED: "closed" }[x.status];
    if (["track", "part"].includes(a.st) && said.at(-1) === "refused") a.st = "no";
  }

  function extra(o, x, i) { // đề xuất không có sẵn trong danh sách của UI
    const base = { oid: o.id, amt: x.amount_vnd, to: "Sổ kế toán", note: "", msg: "", type: x.action_type };
    if (x.action_type === "RECEIPT_ENTRY") return { ...base, id: "R" + i, kind: "book", rcpt: true, why: "áp dụng cho mọi việc liên quan đến sổ kế toán",
      name: `Nhờ kế toán ghi sổ tiền ${o.p} trả${i > 1 ? `, lần ${i}` : ""}`, note: `Báo Có ngân hàng, đơn ${o.id}`,
      entry: [["Nợ", "112", "Tiền gửi ngân hàng", o.id, x.amount_vnd], ["Có", "131", "Phải thu khách hàng", o.id, x.amount_vnd]] };
    if (x.action_type === "WRITE_OFF") return { ...base, id: ["REJECTED", "CANCELLED"].includes(x.status) ? "W" + i : "L1", kind: "loss", name: "Ghi lỗ phần không thu được", why: "áp dụng cho mọi việc liên quan đến sổ kế toán" };
    return { ...bridge.toAct(x, 0, o.p, o.shop), oid: o.id, id: "B" + i };
  }

  function apply(shop) {
    const { actions, log, consent } = store[shop] || EMPTY;
    const old = S.acts, ids = new Set(D.orders.filter(o => o.shop === shop).map(o => o.id));
    S.acts = Object.fromEntries(Object.entries(old).filter(([, a]) => !ids.has(a.oid)));
    for (const o of D.orders) if (ids.has(o.id)) {
      delete S.rec[o.id];
      for (const a of o.acts || []) { const k = o.id + a.id, was = old[k] || {}; S.acts[k] = { ...a, tpl: a.tpl || a.msg2 || a.msg, msg: "", oid: o.id, st: "p1", by: [], early: was.early }; }
    }
    const back = {}, n = {};
    for (const x of [...actions].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
      const o = byId(x.order_id); if (!o) continue;
      let a = actsOf(o).find(y => y.oid === o.id && y.type === x.action_type && !["RECEIPT_ENTRY", "WRITE_OFF"].includes(y.type));
      if (!a) { const c = o.id + x.action_type; n[c] = (n[c] || 0) + 1; a = extra(o, x, n[c]); S.acts[o.id + a.id] = a; }
      fill(a, x);
      if (o.state === "ok" && !o.short) o.short = "Tiền đã về đủ";
      const was = old[o.id + a.id], saved_ = a.msg;
      for (const k of ["asg", "due", "tname", "chan", "own"]) if (was && was[k]) a[k] = was[k]; // lựa chọn đang sửa, chưa gửi lên server: giữ trong phiên này
      // tin nhắn người dùng đang sửa mà bản đã lưu không đổi: giữ chữ đang sửa
      if (was && was.aid === a.aid && was.st === a.st && was.draft0 === saved_ && was.msg) a.msg = was.msg;
      a.draft0 = saved_;
      const t = x.task; // tên việc, người làm, hạn, kênh đã lưu trên server: còn nguyên sau khi tải lại
      if (t) Object.assign(a, { ...(t.title ? { tname: t.title } : {}), ...(t.assignee ? { asg: t.assignee } : {}), ...(t.due_date ? { due: t.due_date } : {}), ...(t.channel ? { chan: t.channel } : {}) });
      const all = Math.abs(o.exp), now = x.status === "CANCELLED" && (x.cancel_reason || {}).code === "money_arrived" ? all
        : x.action_type === "REFUND" ? (x.status === "CLOSED" ? all : 0) : CLAIM.includes(x.action_type) ? x.recovered_vnd - (x.recovered_in_source_vnd || 0) + (x.written_off_vnd || 0) : 0;
      if (now) back[o.id] = Math.min(all, (back[o.id] || 0) + now);
    }
    Object.assign(S.rec, back);
    S.log = [...S.log.filter(l => l.shop !== shop || !l.live), ...logRows(shop, log)].sort((a, b) => key(b).localeCompare(key(a)));
    const fin = (consent || []).find(c => c.purpose === "FINANCING" && c.active);
    if (fin) S.fin[shop] = { purpose: fin.scope, exp: day(fin.expires_at), at: day(fin.granted_at), id: fin.consent_id }; else delete S.fin[shop];
    const adv = (consent || []).find(c => c.purpose === "RM_VIEW" && c.active);
    (S.adv ||= {})[shop] = adv ? { exp: day(adv.expires_at), at: day(adv.granted_at), id: adv.consent_id } : null;
    window.SHOP?.fill(shop, store[shop]);
  }

  /* ---------- nhật ký ---------- */
  const key = l => l.ts || `${l.d.split("/").reverse().join("-")}T${l.t}`;
  const actor = (shop,id) => {
    const user = bridge.actors?.[id];
    if (user?.merchant_id===shop) return {name:user.name,title:user.role_label};
    if (id === "u-rm") return WHO.rm;
    return /-appr2$/.test(id) ? MGR : /^agent:/.test(id) ? AI : BOT;
  };
  function logRows(shop, events) {
    // số vừa về, không phải số của cả yêu cầu; bút toán cộng chung cả đơn nên chỉ ghi tên việc; nhật ký cũ không có số này thì chỉ ghi tên việc
    const got = (p, a, name) => !a || !["claim", "refund"].includes(a.kind) || a.type === "CASH_SHORTAGE_REVIEW" ? name : p.after === "CLOSED" ? (p.newly_vnd && !(p.newly_vnd === a.amt && p.recovered_vnd === a.amt) ? `${a.name}: ${a.kind === "refund" ? "hoàn" : "nhận"} ${p.newly_vnd < p.recovered_vnd ? "thêm " : ""}${f(p.newly_vnd)} VND, ${p.recovered_vnd > a.amt ? `nhiều hơn ${f(p.recovered_vnd - a.amt)} VND` : `đủ ${f(a.amt)} VND`}` : name)
      : p.newly_vnd ? `${a.name}: ${a.kind === "refund" ? "hoàn" : "nhận"} ${f(p.newly_vnd)} VND, còn ${a.kind === "refund" ? "" : "thiếu "}${f(a.amt - p.recovered_vnd)} VND` : a.name;
    const out = [], runs = {}, acts = {}; // đọc từ cũ tới mới: tên và số tiền lấy từ chính nhật ký, vì đề xuất có thể đã bị xóa khi đặt lại demo
    for (const e of [...events].sort((a, b) => a.seq - b.seq)) {
      const p = e.payload || {}, row = (what, detail, oid, basis) => out.push({ live: true, shop, ts: e.ts, t: e.ts.slice(11, 16), d: day(e.ts), who: actor(shop,e.actor), what, detail: detail || "", oid, basis: basis || "" });
      const oid = (String(e.subject_id).match(/ORD-\d{5}/) || [])[0], o = byId(oid);
      if (p.action_type && o) { const x = extra(o, p, 1); acts[e.subject_id] = { ...x, name: (o.acts || []).find(y => y.type === p.action_type)?.name || x.name, two: p.required_approvals > 1, ref: p.external_ref }; }
      const a = acts[e.subject_id], name = a ? `${a.name}, ${f(a.amt)} VND` : e.subject_id;
      if (e.event_type === "FINDING_GENERATED") { const r = runs[e.ts.slice(0, 16)] ||= { all: 0, n: 0, e }; r.all++; if (o) r.n++; continue; } // n: chỉ đơn đang hiện, không đếm đơn tại quầy bị ẩn
      if (e.event_type === "APPROVAL_COMPLETED") {
        if (p.decision === "approve") row(a && a.two ? `Duyệt lần ${p.level}` : "Duyệt", name, oid, a && a.why ? `Quy tắc duyệt: ${a.why}` : "");
        else row(p.decision === "reject" ? "Từ chối" : "Yêu cầu bổ sung", `${name}. ${p.comment || ""}`, oid);
      } else if (e.event_type === "APPROVAL_REQUESTED") {
        if (a && a.type === "WRITE_OFF") row("Đề xuất ghi lỗ", name, oid);
        else if (p.source === "ai") row("Soạn đề xuất", name, oid, "Chứng từ và kết quả đối soát của đơn");
        else if (p.source === "manual") row("Lập đề xuất", name, oid);
      } else if (e.event_type === "ACTION_STATUS_CHANGED") {
        if (p.event === "message") row("Soạn tin nhắn", name, oid);
        else if (p.event === "draft" && a && a.rcpt) row("Gợi ý bút toán ghi sổ", name, oid, "Báo Có ngân hàng");
        else if (p.after === "CANCELLED") row("Hủy yêu cầu", `${name}, không cần làm nữa`, oid, "Đối soát lại trước khi thực hiện");
        else if (p.event === "executed") row(a && a.kind === "refund" ? "Đã hoàn tiền" : a && a.kind === "claim" ? "Đã gửi" : "Đã ghi sổ", `${name}${a && a.ref ? `, mã ${a.ref}` : ""}`, oid);
        else if (p.event === "partner_reply") row("Đã ghi phản hồi của đối tác", name, oid);
        else if (p.event === "evidence_found") {
          if (a && a.kind === "refund") row(p.after === "CLOSED" ? "Đã xác nhận hoàn tiền" : "Đã hoàn một phần", got(p, a, name), oid, "Đối tác xác nhận");
          else row(p.after === "CLOSED" ? "Tiền đã về đủ" : "Đã thu một phần", got(p, a, name), oid, "Sao kê ngân hàng");
          out.at(-1).who = BOT; // hệ thống tự thấy tiền, không phải người bấm
        }
        else if (p.event === "write_off_approved") row("Đã ghi lỗ", name, oid);
      } else if (e.event_type === "CONSENT_RECORDED") row(`${p.state === "granted" ? "Đồng ý" : "Ngừng"} chia sẻ với VPBank`, p.purpose === "RM_VIEW" ? "Tư vấn dịch vụ thu tiền" : "Xem xét hạn mức thấu chi, ứng tiền trước");
      else if (e.event_type === "BANK_LEAD_MOVED") row("VPBank cập nhật tư vấn", `${p.product === "ACCOUNT" ? "Tài khoản nhận tiền" : p.product}: ${{ NEW: "Chưa liên hệ", CONTACTED: "Đã liên hệ", INTERESTED: "Shop quan tâm", PILOT: "Chạy thử", ACTIVE: "Đang dùng", DECLINED: "Shop từ chối" }[p.after]}`);
      else if (e.event_type === "OFFER_SENT") row("VPBank gửi đề xuất", p.product === "ACCOUNT" ? "Tài khoản nhận tiền" : p.product);
      else if (e.event_type === "OFFER_ANSWERED") row("Trả lời đề xuất của VPBank", `${p.product === "ACCOUNT" ? "Tài khoản nhận tiền" : p.product}: ${p.answer === "INTERESTED" ? "quan tâm" : "không cần"}`);
      else if (e.event_type === "DATA_IMPORTED") row("Nhập file", `${SRC[p.source_type === "marketplace" ? "market" : p.source_type][0]}: ${p.rows_new} dòng mới, bỏ qua ${p.rows_duplicate} dòng trùng, ${p.rows_error} dòng lỗi`, "", p.file_name);
      else if (e.event_type === "SOURCE_SYNCED") row("Đồng bộ dữ liệu", `${SRC[p.source_type === "marketplace" ? "market" : p.source_type][0]}: ${p.rows_new} dòng mới`, "", `API ${(p.partner_names || []).join(", ")}${p.simulated ? ", mô phỏng" : ""}`);
      else if (e.event_type === "SOURCE_CHANGED") row(p.status === "PAUSED" ? "Tạm dừng nguồn dữ liệu" : p.status === "DISCONNECTED" ? "Ngắt nguồn dữ liệu" : "Kết nối nguồn dữ liệu",
        `${SRC[p.source_type === "marketplace" ? "market" : p.source_type][0]}${p.status === "ACTIVE" ? `: ${p.mode === "api" ? (p.partner_names || []).join(", ") : p.mode === "file" ? "tải file" : "dữ liệu mẫu"}` : ""}`);
      else if (e.event_type === "FEE_VERSION_ADDED") row("Sửa biểu phí", `${NAME[p.provider] || p.provider}: ${p.before} → ${p.after}, từ ${day(p.effective_from)}${p.effective_to ? ` đến ${day(p.effective_to)}` : ""}${p.verified ? "" : ", chờ chủ shop xác nhận"}`, "", `${FROM[p.source]}. Ảnh hưởng ${p.affected_orders} đơn`);
      else if (e.event_type === "FEE_SCHEDULE_CONFIRMED") row("Xác nhận biểu phí đối tác", p.fee_version_ids.length ? `${p.fee_version_ids.length} mức mới` : "", "", "Đối chiếu với hợp đồng");
      else if (e.event_type === "FEE_VERSION_VOIDED") row("Hủy mức biểu phí", `${NAME[p.provider] || p.provider}: ${p.before}, từ ${day(p.effective_from)}. Lý do: ${p.reason}`);
      else if (e.event_type === "RUN_FINISHED") row(p.trigger ? "Đối soát tự động" : "Đối soát lại", `${p.orders_processed} đơn, bỏ qua ${p.orders_skipped} đơn đã khớp, ${p.orders_changed} đơn đổi kết quả, ${p.need_action} đơn cần xử lý`, "", `${day(p.date_from)} đến ${day(p.date_to)}${!p.trigger ? "" : /^IMP-\w+-\d+$/.test(p.trigger) ? ", sau khi gắn tiền vào đơn" : ", sau khi nhập file"}`);
      else if (e.event_type === "APPROVAL_SETTING_CHANGED") { const c = p.changes || {}, l = c.single_approver_limit_vnd; row("Đổi quy tắc duyệt", [l && `hạn mức ${f(l.before)} VND → ${f(l.after)} VND`, c.approval_order && `thứ tự duyệt: ${ORD[c.approval_order.after][0].toLowerCase()}`, c.second_approver_invite_id && `người duyệt thay: ${p.second_approver_name || "bỏ chỉ định"}`].filter(Boolean).join(", "), "", "Quy tắc duyệt của cửa hàng"); }
      else if (e.event_type === "CHANNEL_ADDED") row("Thêm kênh bán", CH[p.channel] || NAME[p.channel] || p.channel);
      else if (e.event_type === "STAFF_INVITED") row("Mời nhân viên", `${p.name}, ${{ accountant: "Kế toán", approver2: "Người duyệt thay", viewer: "Người xem" }[p.role]}`);
      else if (e.event_type === "CREDIT_LINKED" || e.event_type === "CREDIT_UNLINKED") row(e.event_type === "CREDIT_LINKED" ? "Gắn tiền vào đơn" : "Gỡ tiền khỏi đơn", `${f(p.amount_vnd)} VND, tiền về ${day(p.value_date)}`, p.order_id, "Sao kê ngân hàng");
      else if (e.event_type === "PERIOD_LOCKED") row("Khóa kỳ đối soát", `Đến hết ${day(p.until)}. ${p.snapshot.orders} đơn, còn thiếu ${f(p.snapshot.missing_vnd)} VND`);
      else if (e.event_type === "PERIOD_UNLOCKED") row("Mở khóa kỳ đối soát", `Kỳ đến ${day(p.before)}. Lý do: ${p.reason}`);
      else if (e.event_type === "SETUP_COMPLETED") row("Hoàn thành thiết lập", "");
      else if (e.event_type === "AI_REVIEWED") row("Đánh giá AI", p.passed ? "Đạt cả 4 câu hỏi" : `Chưa đạt ${p.wrong.length}/4 câu hỏi`, p.order_id, p.subject_type === "chat" ? "Câu trả lời của trợ lý" : "Bản nháp AI viết");
      else if (e.event_type === "TASK_ADDED") row("Thêm việc", p.title, p.order_id || "");
      else if (e.event_type === "TASK_MOVED") row("Đổi trạng thái việc", `${p.title}: ${{ TODO: "Cần làm", WAITING: "Chờ kết quả", DONE: "Đã xong" }[p.after]}`, p.order_id || "");
      else if (e.event_type === "TASK_REMOVED") row("Xóa việc tự tạo", p.title, p.order_id || "");
      else if (e.event_type === "ACCESS_DENIED") row("Thao tác bị chặn", "", oid, "Phân quyền");
      else if (e.event_type === "DEMO_RESET") row("Đặt lại dữ liệu demo", "");
    }
    for (const { all, n, e } of Object.values(runs)) if (all > 1 && n) out.push({ live: true, shop, ts: e.ts, t: e.ts.slice(11, 16), d: day(e.ts), who: BOT, what: "Đối soát tự động", detail: `${n} đơn`, oid: "", basis: `Dữ liệu đến ${D.cutoff}` });
    return out.reverse(); // cùng một giây thì dòng mới nằm trên
  }

  /* Có lần đối soát mới hoặc hạn mức mới (kể cả do người khác làm) thì số liệu của đơn đã đổi: lấy lại danh sách đơn. */
  const mark = s => `${s.last_run_id}|${s.approval.single_approver_limit_vnd}`;
  async function sync(shop) {
    const d = await pull(shop);
    if (mark(d.settings) !== mark(bridge.settings[shop])) await bridge.reload(shop);
    store[shop] = d;
    apply(shop);
  }
  async function refresh() { // có người khác vừa duyệt thì cập nhật; không đổi gì thì không vẽ lại, để không mất chữ đang gõ
    const seen = () => { const { log, ...x } = store[S.shop] || EMPTY; return JSON.stringify(x); }, shop = S.shop, was = seen();
    try { await sync(shop); if (shop === S.shop && !busy && !sheet.open && seen() !== was) render(true); } catch { /* giữ số liệu lần trước */ }
  }

  /* ---------- gửi lên backend ---------- */
  let busy = false, hold = null, pending = null;
  const toast0 = toast, ask0 = ask;
  window.toast = m => { if (hold) hold.msg = m; else toast0(m); };
  window.ask = (title, body, label, done) => {
    const send = pending;
    ask0(title, body, label, send ? d => commit(() => done(d), () => send(d)) : done);
  };

  const hold_ = () => { busy = true; document.body.setAttribute("aria-busy", "true"); };
  const free = () => { busy = false; document.body.removeAttribute("aria-busy"); };
  /* Đang gửi thì không đổi shop hay vai trò: các bước còn lại sẽ gửi bằng tài khoản của shop khác. */
  document.addEventListener("change", e => {
    const k = e.target.dataset.set;
    if (!busy || !["shop", "role"].includes(k)) return;
    e.stopImmediatePropagation(); e.target.value = S[k]; toast0("Đang xử lý, chờ một chút.");
  }, true);

  /* Chạy phần đổi màn hình của app.js, giữ lại lời báo và nhật ký của nó, rồi mới gửi. Lời báo chỉ hiện khi backend đã lưu. */
  function commit(local, send) {
    const n = S.log.length, shop = S.shop;
    hold = {};
    let bad, msg;
    try { bad = local(); } finally { msg = hold.msg; hold = null; }
    S.log.splice(0, S.log.length - n);
    if (bad) return bad;
    hold_();
    (async () => {
      let say = msg || "Đã lưu.";
      try { say = (await send()) || say; } catch (e) { say = money(e.message); }
      try {
        try { await sync(shop); } catch { apply(shop); say = "Mất kết nối. Tải lại trang để xem đã lưu chưa."; } // về lại trạng thái đọc được lần cuối
      } finally { free(); }
      render(true);
      toast0(say);
    })();
  }
  const dialog = (name, make) => { const fn = DO[name]; DO[name] = (a, o) => { if (busy) return toast0("Đang xử lý, chờ một chút."); pending = make(a, o); try { fn(a, o); } finally { pending = null; } }; };
  const direct = (name, make) => { const fn = DO[name]; DO[name] = (a, o) => { if (busy) return toast0("Đang xử lý, chờ một chút."); const send = make(a, o); if (send) commit(() => { fn(a, o); }, send); else fn(a, o); }; };

  const role = () => (S.role === "own" ? "own" : "acc");
  /* Việc rule đề xuất chỉ được lưu khi có người quyết định lần đầu. */
  async function saved(a, o, text) {
    if (a.aid) return a.aid;
    return (await api(bridge.post(uid(role()), `/findings/${o.id}/draft`, { action_type: a.type, rule_text: text || "" }))).action.action_id;
  }
  const decide = async (id, who, decision, more) => api(bridge.post(uid(who), `/actions/${id}/approve`, { approver_id: uid(who), decision, ...more }));
  const outcome = (a, body) => api(bridge.post(uid(role()), `/actions/${a.aid}/outcome`, body));
  const receipt = (a, o, n) => api(bridge.post(uid(role()), "/demo/receipts", { order_id: o.id, kind: PROOF[a.type] || "bank_credit", amount_vnd: n }));

  dialog("yes", (a, o) => {
    const text = a.msg, who = role(), first = a.early && (!a.two || a.by.length > 0);
    return async () => {
      const task = { title: a.tname || "", assignee: a.asg || null, due_date: a.due || null, channel: a.chan || "" };
      const id = await saved(a, o, text);
      if (first) await receipt(a, o, a.amt);
      const x = await decide(id, who, "approve", { task, ...(text ? { text } : {}) });
      if (x.status === "CANCELLED") return (x.cancel_reason || {}).code === "money_arrived" ? "Tiền đã về, yêu cầu đã tự hủy." : "Không cần làm nữa, yêu cầu đã tự hủy.";
      if (a.type === "WRITE_OFF" && x.status === "CLOSED") return "Đã duyệt ghi lỗ.";
    };
  });
  dialog("no", (a, o) => { const who = role(), text = a.msg; return async d => { await decide(await saved(a, o, text), who, "reject", { comment: d.get("w").trim() }); }; });
  dialog("ask", (a, o) => async d => { await decide(await saved(a, o, a.msg), "own", "request_info", { comment: d.get("w").trim() }); });
  direct("reply", a => { const w = document.querySelector(`[data-ans="${a.oid + a.id}"]`).value.trim(); return w ? async () => { await decide(a.aid, "acc", "approve", { comment: w }); } : null; });
  const keep = async (a, text) => { if (text.trim() && text !== a.draft0) await api(bridge.post(uid(role()), `/actions/${a.aid}/message`, { text })); }; // lưu tin đúng như người làm đã gửi
  dialog("did", a => async d => { if (hasMsg(a) && !a.drawn) await keep(a, a.msg); await outcome(a, { kind: "executed", external_ref: d.get("r").trim(), amount_vnd: int(d.get("m")), ...(d.get("d") ? { remind_on: d.get("d") } : {}) }); });
  direct("full", (a, o) => { const n = a.amt - (a.got || 0); return async () => { await receipt(a, o, n); }; });
  dialog("half", (a, o) => async d => { await receipt(a, o, int(d.get("m"))); });
  direct("deny", a => async () => { await outcome(a, { kind: "partner_reply", reply: "refused", note: "Đối tác từ chối" }); });
  direct("mute", a => async () => { await outcome(a, { kind: "partner_reply", reply: "pending", note: "Quá hạn phản hồi" }); });
  direct("loss", a => async () => { await outcome(a, { kind: "write_off", note: "Không thu hồi được phần còn lại" }); });

  /* Investigator điều tra, Advisor tóm tắt, chạy nền. Màn hình chỉ nhận lời của Advisor. Máy chủ tự dừng sau 75 giây. */
  const investigate = async id => {
    if (AIX.get(id)?.wait) return;
    AIX.set(id, { wait: true }); render(true);
    let x = { err: true };
    try {
      const r = await Promise.race([bridge.post(uid(role()), `/findings/${id}/analysis`, {}), new Promise((_, no) => setTimeout(no, 90000))]);
      if (r.ok && r.data.note) x = { out: { ...r.data.note, cause: r.data.suggested_cause } };
    } catch { /* báo chưa phân tích được */ }
    AIX.set(id, x); await idle(); render(true);
  };
  /* Mở đơn thì lấy lời nhắn đã lưu, không gọi AI. Lấy lại mỗi lần mở, vì người khác có thể vừa nhờ AI hoặc số liệu đã đổi. */
  const savedNote = async id => {
    if (AIX.has(id)) return;
    const mark = { load: true }; AIX.set(id, mark);
    let x = {};
    try { const r = await bridge.get(uid(role()), `/findings/${id}/analysis`); if (r.ok && r.data.note) x = { out: { ...r.data.note, cause: r.data.suggested_cause } }; } catch { /* vẫn còn nút nhờ AI xem */ }
    if (AIX.get(id) !== mark) return;
    AIX.set(id, x); await idle(); render(true);
  };
  addEventListener("hashchange", () => { for (const [id, x] of AIX) if (!x.wait && !x.load) AIX.delete(id); }, true);
  /* AI viết lại tin, chạy nền: màn hình không bị khóa, tin đang có vẫn sửa và gửi được. */
  const drafting = new Set(), WAIT_MS = 60000; // máy chủ tự dừng AI trước mốc này
  const typing = () => document.activeElement?.matches("#main input, #main textarea");
  const idle = async () => { while (busy || sheet.open || typing()) await new Promise(r => setTimeout(r, 300)); };
  DO.draft = async a => {
    const k = a.oid + a.id, shop = S.shop, before = a.msg, failed = "AI chưa viết được. Bạn vẫn dùng được tin đang có.";
    if (drafting.has(k)) return;
    drafting.add(k); render(true);
    let say = failed, ok = false;
    try {
      const r = await Promise.race([bridge.post(uid(role()), `/actions/${a.aid}/message`, {}), new Promise((_, no) => setTimeout(no, WAIT_MS))]);
      if (ok = r.ok) say = "AI đã viết xong. Đọc lại trước khi gửi.";
    } catch { /* giữ tin đang có */ }
    await idle(); // không vẽ lại khi người dùng đang gõ, đang mở hộp xác nhận hoặc đang lưu việc khác
    drafting.delete(k);
    const now = S.acts[k], mine = now && now.msg !== before ? now.msg : null; // người dùng đã sửa tin trong lúc chờ
    try { await sync(shop); } catch { /* lần làm mới sau sẽ lấy */ }
    const x = S.acts[k];
    if (!x || x.st !== "ok") say = ""; // việc đã làm xong trong lúc chờ
    else if (ok && mine !== null) { x.msg = mine; x.own = true; say = "AI đã viết xong. Bạn đã sửa tin nên bản của bạn được giữ lại."; }
    if (shop === S.shop && !busy && !sheet.open) render(true);
    if (say) toast0(say);
  };

  /* ---------- đặt lại ---------- */
  const reset0 = CMD.reset;
  CMD.reset = async () => {
    if (busy) return;
    const shop = S.shop;
    reset0();
    S.shop = shop; // bản gốc luôn quay về shop đầu tiên
    Object.keys(store).forEach(apply);
    try { await api(bridge.post(uid("acc", shop), "/demo/reset")); await sync(shop); S.ready = false; S.step = 0; render(true); toast0(`Đã đặt lại dữ liệu demo của ${D.shops[shop].name}.`); }
    catch (e) { toast0(e.message); }
  };

  /* ---------- phần thêm vào màn hình ---------- */
  const prop0 = prop;
  window.prop = a => {
    let h = prop0(a);
    if (a.aid && a.ai && a.msg) h = h.replace(/<\/details><\/article>$/, `${rateBar("draft", a.aid)}</details></article>`);
    return h;
  };
  const home1 = home;
  window.home = () => { // đơn đã làm xong mọi việc được tính là khớp; nói rõ là còn chờ dữ liệu mới xác nhận
    const n = cnt(whole().filter(o => o.state === "issue" && isShut(o))), h = home1();
    return n ? h.replace("Đã nhận đủ tiền, sổ ghi đúng", `Gồm ${n} đơn đã xử lý xong, chờ dữ liệu mới xác nhận`) : h;
  };
  /* Đơn đã nhận đủ nhờ sao kê mới nhập có thể còn bút toán tiền về chờ duyệt: trang đơn của app.js không vẽ phần xử lý cho đơn đã khớp. */
  const detail0 = detail;
  window.detail = id => {
    const h = detail0(id), o = byId(id), A = o && o.state === "ok" && o.shop === S.shop && !noData(o) ? actsOf(o) : [];
    if (!A.length) return h;
    const open = A.some(a => !["rej", "cancel", "closed"].includes(a.st));
    return `${open ? h.replace("Đơn hàng, sao kê và sổ kế toán đã khớp.", "Tiền đã về đủ. Còn bút toán ghi tiền về chưa làm xong.") : h}${taskPanel(A)}`;
  };
  const logTab0 = logTab;
  window.logTab = () => logTab0() + ((store[S.shop] || {}).logMore ? '<p class="sub small">Chỉ hiện 200 sự kiện mới nhất của cửa hàng.</p>' : "");

  const setShop0 = setShop;
  window.setShop = v => { if (busy) return toast0("Đang xử lý, chờ một chút."); setShop0(v); apply(v); render(true); refresh(); };
  window.LIVE = { drafting, investigate, savedNote, api, uid, role, commit, store, busy: () => busy, toast: toast0, money, hold: hold_, free,
    after: async say => { try { await sync(S.shop); } catch { say = `${say || "Đã lưu."} Chưa tải lại được số liệu, tải lại trang để xem.`; } render(true); if (say) toast0(say); } };
  document.addEventListener("change", e => { if (e.target.dataset.set === "role") refresh(); });
  addEventListener("focus", refresh);

  LIVE.ready = Promise.allSettled(Object.keys(D.shops).map(s => sync(s).catch(() => sync(s)))).then(all => { // một shop lỗi không kéo theo shop khác
    render(true);
    const bad = all.find(x => x.status === "rejected");
    if (bad) { console.warn("Chưa đọc được đề xuất đã lưu", bad.reason); toast0("Chưa tải được trạng thái duyệt. Tải lại trang."); }
  });
})();
