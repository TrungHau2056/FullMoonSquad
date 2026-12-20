/* Duyệt, ghi kết quả, nhật ký và chia sẻ doanh thu chạy thật. Nạp sau app.js.
   app.js tự đổi trạng thái trong bộ nhớ. File này giữ nguyên hộp thoại của app.js, gửi quyết định lên API v1, rồi dựng lại
   các thẻ việc và nhật ký theo đúng những gì backend đang lưu. Backend từ chối thì màn hình quay về trạng thái đã lưu. */
"use strict";
(() => {
  const bridge = window.API_BRIDGE, EMPTY = { actions: [], log: [] };

  /* app.css còn một luật cũ cho .cg (lưới hai cột) đè lên bảng hiệu quả kênh, làm các dòng xếp lệch nhau */
  document.head.insertAdjacentHTML("beforeend", "<style>.dash .cg{display:block}</style>");

  window.askBox = () => ""; // trang đơn dùng chung trợ lý AI ở góc màn hình
  window.botPanel = () => { if (!document.getElementById("bot")) { const el = document.createElement("div"); el.id = "bot"; el.hidden = true; document.body.appendChild(el); } const el = document.getElementById("bot"); el.hidden = true; el.innerHTML = ""; };

  /* Không có đơn hàng hoặc sao kê thì không đối soát được đơn nào, mọi số về 0. Lần đầu thiếu nguồn nào thì dùng bản mẫu của nguồn đó. */
  const first0 = CMD.first;
  CMD.first = () => {
    const miss = ["oms", "bank"].filter(k => used().includes(k) && !S.on[k]);
    miss.forEach(k => { S.on[k] = true; });
    first0();
    if (miss.length) toast(`Chưa có ${miss.map(k => (k === "oms" ? "đơn hàng" : "sao kê ngân hàng")).join(" và ")}: đang dùng dữ liệu mẫu.`);
  };

  /* Chưa có database chung thì mỗi lượt gọi có thể rơi vào một máy chủ khác, việc vừa duyệt sẽ biến mất.
     Khi đó để app.js tự xử lý trong trình duyệt như bản mẫu và báo cho người dùng biết. */
  if (bridge.system && bridge.system.state_shared === false) {
    render(true);
    toast("Chưa nối database: thao tác duyệt chỉ lưu tạm trong trình duyệt này.");
    return;
  }

  const store = {}; // shop → dữ liệu lần đọc gần nhất
  const uid = (role, shop = S.shop) => `u-${shop.slice(4)}-${role === "own" ? "owner" : "acct"}`;
  const ROLE = { accountant: "acc", owner: "own", approver2: "mgr" };
  const MGR = { name: "Người duyệt thay", title: "Duyệt lần 2" }, AI = { name: "Trợ lý AI", title: "Tự động" };
  const CLAIM = ["CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST", "COLLECT_BALANCE", "CASH_SHORTAGE_REVIEW"];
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
    const [actions, log, consent] = await Promise.all([all(), get("/audit?limit=200"), get("/consent")]);
    return { actions, log: log.data, consent };
  }

  function fill(a, x) {
    const last = x.info_requests.at(-1), out = x.outcome || {};
    const signed = [x.approval_1, x.approval_2].filter(Boolean).map(s => ROLE[s.role]);
    Object.assign(a, { aid: x.action_id, amt: x.amount_vnd, two: x.required_approvals > 1, got: x.recovered_vnd, by: signed });
    if (x.draft && x.draft.text && ["claim", "refund"].includes(a.kind)) a.msg = money(x.draft.text);
    if (last) { a.ques = last.comment; a.ans = x.approval_1 ? x.approval_1.comment : ""; }
    if (x.outcome) Object.assign(a, { sent: out.amount_vnd || x.amount_vnd, ref: out.external_ref, rem: day(out.remind_on) });
    if (x.rejection) Object.assign(a, { rejBy: ROLE[x.rejection.role], why2: x.rejection.comment });
    const said = x.replies.map(r => r.reply), quiet = said.length - 1 - said.findLastIndex(r => r !== "pending");
    a.esc = Math.min(quiet, 3);
    a.third = x.status === "REVIEWED" && signed.includes("own"); // chủ shop đã ký lượt 1: lượt 2 phải là người khác
    const sent = a.kind === "claim" ? "track" : a.kind === "refund" ? "wait" : "closed";
    a.st = { PROPOSED: last ? "back" : "p1", REVIEWED: "p2", APPROVED: "ok", REJECTED: "rej", CANCELLED: "cancel",
             COMPLETED_EXTERNALLY: sent, PARTLY_RECOVERED: "part", CLOSED: "closed" }[x.status];
    if (["track", "part"].includes(a.st) && said.at(-1) === "refused") a.st = "no";
    if (a.msg2 && ["ok", "wait", "closed"].includes(a.st)) a.msg = a.msg2;
  }

  function extra(o, x, i) { // đề xuất không có sẵn trong danh sách của UI
    const base = { oid: o.id, amt: x.amount_vnd, to: "Sổ kế toán", note: "", msg: "", type: x.action_type };
    if (x.action_type === "RECEIPT_ENTRY") return { ...base, id: "R" + i, kind: "book", rcpt: true, why: "áp dụng cho mọi bút toán ghi vào sổ kế toán",
      name: `Ghi sổ tiền ${o.p} trả${i > 1 ? `, lần ${i}` : ""}`, note: `Báo Có ngân hàng, đơn ${o.id}`,
      entry: [["Nợ", "112", "Tiền gửi ngân hàng", o.id, x.amount_vnd], ["Có", "131", "Phải thu khách hàng", o.id, x.amount_vnd]] };
    if (x.action_type === "WRITE_OFF") return { ...base, id: "L" + i, kind: "loss", name: "Ghi lỗ phần không thu được", why: "áp dụng cho mọi lần sửa sổ kế toán" };
    return { ...bridge.toAct(x, 0, o.p), oid: o.id, id: "B" + i };
  }

  function apply(shop) {
    const { actions, log, consent } = store[shop] || EMPTY;
    const old = S.acts, ids = new Set(D.orders.filter(o => o.shop === shop).map(o => o.id));
    S.acts = Object.fromEntries(Object.entries(old).filter(([, a]) => !ids.has(a.oid)));
    for (const o of D.orders) if (ids.has(o.id)) {
      delete S.rec[o.id];
      for (const a of o.acts || []) { const k = o.id + a.id, was = old[k] || {}; S.acts[k] = { ...a, oid: o.id, st: "p1", by: [], early: was.early, ...(was.msg && !was.aid ? { msg: was.msg } : {}) }; }
    }
    const back = {}, n = {};
    for (const x of [...actions].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
      const o = byId(x.order_id); if (!o) continue;
      let a = actsOf(o).find(y => y.oid === o.id && y.type === x.action_type && !["RECEIPT_ENTRY", "WRITE_OFF"].includes(y.type));
      if (!a) { const c = o.id + x.action_type; n[c] = (n[c] || 0) + 1; a = extra(o, x, n[c]); S.acts[o.id + a.id] = a; }
      fill(a, x);
      const all = Math.abs(o.exp), now = x.status === "CANCELLED" && (x.cancel_reason || {}).code === "money_arrived" ? all
        : x.action_type === "REFUND" ? (x.status === "CLOSED" ? all : 0) : CLAIM.includes(x.action_type) ? x.recovered_vnd + (x.written_off_vnd || 0) : 0;
      if (now) back[o.id] = Math.min(all, (back[o.id] || 0) + now);
    }
    Object.assign(S.rec, back);
    S.log = [...S.log.filter(l => l.shop !== shop || !l.live), ...logRows(shop, log)].sort((a, b) => key(b).localeCompare(key(a)));
    const fin = (consent || []).find(c => c.purpose === "FINANCING" && c.active);
    if (fin) S.fin[shop] = { purpose: fin.scope, exp: day(fin.expires_at), at: day(fin.granted_at), id: fin.consent_id }; else delete S.fin[shop];
  }

  /* ---------- nhật ký ---------- */
  const key = l => l.ts || `${l.d.split("/").reverse().join("-")}T${l.t}`;
  const actor = id => /-acct$/.test(id) ? WHO.acc : /-owner$/.test(id) ? WHO.own : /-appr2$/.test(id) ? MGR : /^agent:/.test(id) ? AI : BOT;
  function logRows(shop, events) {
    const out = [], runs = {}, acts = {}; // đọc từ cũ tới mới: tên và số tiền lấy từ chính nhật ký, vì đề xuất có thể đã bị xóa khi đặt lại demo
    for (const e of [...events].sort((a, b) => a.seq - b.seq)) {
      const p = e.payload || {}, row = (what, detail, oid, basis) => out.push({ live: true, shop, ts: e.ts, t: e.ts.slice(11, 16), d: day(e.ts), who: actor(e.actor), what, detail: detail || "", oid, basis: basis || "" });
      const oid = (String(e.subject_id).match(/ORD-\d{5}/) || [])[0], o = byId(oid);
      if (p.action_type && o) { const x = extra(o, p, 1); acts[e.subject_id] = { ...x, name: (o.acts || []).find(y => y.type === p.action_type)?.name || x.name, two: p.required_approvals > 1, ref: p.external_ref }; }
      const a = acts[e.subject_id], name = a ? `${a.name}, ${f(a.amt)} VND` : e.subject_id;
      if (e.event_type === "FINDING_GENERATED") { const r = runs[e.ts.slice(0, 16)] ||= { n: 0, e }; r.n++; continue; }
      if (e.event_type === "APPROVAL_COMPLETED") {
        if (p.decision === "approve") row(a && a.two ? `Duyệt lần ${p.level}` : "Duyệt", name, oid, a && a.why ? `Quy tắc duyệt: ${a.why}` : "");
        else row(p.decision === "reject" ? "Từ chối" : "Yêu cầu bổ sung", `${name}. ${p.comment || ""}`, oid);
      } else if (e.event_type === "APPROVAL_REQUESTED") {
        if (a && a.type === "WRITE_OFF") row("Đề xuất ghi lỗ", name, oid);
        else if (p.source === "ai") row("Soạn đề xuất", name, oid, "Chứng từ và kết quả đối soát của đơn");
        else if (p.source === "manual") row("Lập đề xuất", name, oid);
      } else if (e.event_type === "ACTION_STATUS_CHANGED") {
        if (p.event === "draft" && a && a.rcpt) row("Soạn bút toán ghi sổ", name, oid, "Báo Có ngân hàng");
        else if (p.after === "CANCELLED") row("Hủy yêu cầu", `${name}, không cần làm nữa`, oid, "Đối soát lại trước khi thực hiện");
        else if (p.event === "executed") row(a && a.kind === "refund" ? "Đã hoàn tiền" : a && a.kind === "claim" ? "Đã gửi" : "Đã ghi sổ", `${name}${a && a.ref ? `, mã ${a.ref}` : ""}`, oid);
        else if (p.event === "partner_reply") row("Đã ghi phản hồi của đối tác", name, oid);
        else if (p.event === "evidence_found") {
          if (a && a.kind === "refund") row("Đã xác nhận hoàn tiền", name, oid, "Đối tác xác nhận");
          else row(p.after === "CLOSED" ? "Tiền đã về đủ" : "Đã thu một phần", name, oid, "Sao kê ngân hàng");
          out.at(-1).who = BOT; // hệ thống tự thấy tiền, không phải người bấm
        }
        else if (p.event === "write_off_approved") row("Đã ghi lỗ", name, oid);
      } else if (e.event_type === "CONSENT_RECORDED") row(p.state === "granted" ? "Đồng ý chia sẻ doanh thu" : "Ngừng chia sẻ doanh thu", p.scope || "");
      else if (e.event_type === "ACCESS_DENIED") row("Thao tác bị chặn", "", oid, "Phân quyền");
      else if (e.event_type === "DEMO_RESET") row("Đặt lại dữ liệu demo", "");
    }
    for (const { n, e } of Object.values(runs)) if (n > 1) out.push({ live: true, shop, ts: e.ts, t: e.ts.slice(11, 16), d: day(e.ts), who: BOT, what: "Đối soát tự động", detail: `${n} đơn`, oid: "", basis: `Dữ liệu đến ${D.cutoff}` });
    return out.reverse(); // cùng một giây thì dòng mới nằm trên
  }

  async function sync(shop) { store[shop] = await pull(shop); apply(shop); }
  async function refresh() { // có người khác vừa duyệt thì cập nhật; không đổi gì thì không vẽ lại, để không mất chữ đang gõ
    const shop = S.shop, was = JSON.stringify((store[shop] || EMPTY).actions);
    try { await sync(shop); if (shop === S.shop && !busy && !sheet.open && JSON.stringify(store[shop].actions) !== was) render(true); } catch { /* giữ số liệu lần trước */ }
  }

  /* ---------- gửi lên backend ---------- */
  let busy = false, hold = null, pending = null;
  const toast0 = toast, ask0 = ask;
  window.toast = m => { if (hold) hold.msg = m; else toast0(m); };
  /* "Quản lý" trong form mời chỉ là người duyệt lần 2 khi shop không có kế toán: gọi đúng tên việc để không tưởng là thêm một cấp duyệt. */
  const ALT = "Người duyệt thay", memTab0 = memTab;
  window.memTab = own => memTab0(own).replaceAll("Quản lý · ", ALT + " · ");
  window.ask = (title, body, label, done) => {
    if (title === "Mời nhân viên") {
      const done0 = done;
      body = body.replace(">Quản lý<", `>${ALT} (khi không có kế toán)<`);
      done = d => { const bad = done0(d); if (!bad) S.log[0].detail = S.log[0].detail.replace(/, Quản lý$/, `, ${ALT}`); return bad; };
    }
    const send = pending;
    ask0(title, body, label, send ? d => commit(() => done(d), () => send(d)) : done);
  };

  /* Chạy phần đổi màn hình của app.js, giữ lại lời báo và nhật ký của nó, rồi mới gửi. Lời báo chỉ hiện khi backend đã lưu. */
  function commit(local, send) {
    const n = S.log.length, shop = S.shop;
    hold = {};
    let bad, msg;
    try { bad = local(); } finally { msg = hold.msg; hold = null; }
    S.log.splice(0, S.log.length - n);
    if (bad) return bad;
    busy = true;
    document.body.setAttribute("aria-busy", "true");
    (async () => {
      let say = msg || "Đã lưu.";
      try { say = (await send()) || say; } catch (e) { say = e.message; }
      try { await sync(shop); } catch { apply(shop); say = "Mất kết nối. Tải lại trang để xem đã lưu chưa."; } // về lại trạng thái đọc được lần cuối
      busy = false;
      document.body.removeAttribute("aria-busy");
      render(true);
      toast0(say);
    })();
  }
  const dialog = (name, make) => { const fn = DO[name]; DO[name] = (a, o) => { if (busy) return toast0("Đang xử lý, chờ một chút."); pending = make(a, o); try { fn(a, o); } finally { pending = null; } }; };
  const direct = (name, make) => { const fn = DO[name]; DO[name] = (a, o) => { if (busy) return toast0("Đang xử lý, chờ một chút."); const send = make(a, o); if (send) commit(() => { fn(a, o); }, send); else fn(a, o); }; };

  const role = () => (S.role === "own" ? "own" : "acc");
  /* Việc rule đề xuất chỉ được lưu khi kế toán quyết định lần đầu. */
  async function saved(a, o, text) {
    if (a.aid) return a.aid;
    return (await api(bridge.post(uid("acc"), `/findings/${o.id}/draft`, { action_type: a.type, rule_text: text || "" }))).action.action_id;
  }
  const decide = async (id, who, decision, more) => api(bridge.post(uid(who), `/actions/${id}/approve`, { approver_id: uid(who), decision, ...more }));
  const outcome = (a, body) => api(bridge.post(uid(role()), `/actions/${a.aid}/outcome`, body));
  const receipt = (a, o, n) => api(bridge.post(uid(role()), "/demo/receipts", { order_id: o.id, kind: PROOF[a.type] || "bank_credit", amount_vnd: n }));

  dialog("yes", (a, o) => {
    const text = a.msg, who = role(), first = a.early && (!a.two || who === "own");
    return async () => {
      const id = await saved(a, o, text);
      if (first) await receipt(a, o, a.amt);
      const x = await decide(id, who, "approve", text ? { text } : {});
      if (x.status === "CANCELLED") return (x.cancel_reason || {}).code === "money_arrived" ? "Tiền đã về, yêu cầu đã tự hủy." : "Không cần làm nữa, yêu cầu đã tự hủy.";
      if (a.type === "WRITE_OFF" && x.status === "CLOSED") return "Đã duyệt ghi lỗ.";
    };
  });
  dialog("no", (a, o) => { const who = role(), text = a.msg; return async d => { await decide(await saved(a, o, text), who, "reject", { comment: d.get("w").trim() }); }; });
  dialog("ask", a => async d => { await decide(a.aid, "own", "request_info", { comment: d.get("w").trim() }); });
  direct("reply", a => { const w = document.querySelector(`[data-ans="${a.oid + a.id}"]`).value.trim(); return w ? async () => { await decide(a.aid, "acc", "approve", { comment: w }); } : null; });
  dialog("did", a => async d => { await outcome(a, { kind: "executed", external_ref: d.get("r").trim(), amount_vnd: int(d.get("m")), ...(d.get("d") ? { remind_on: d.get("d") } : {}) }); });
  direct("full", (a, o) => { const n = a.amt - (a.got || 0); return async () => { await receipt(a, o, n); }; });
  dialog("half", (a, o) => async d => { await receipt(a, o, int(d.get("m"))); });
  direct("deny", a => async () => { await outcome(a, { kind: "partner_reply", reply: "refused", note: "Đối tác từ chối" }); });
  direct("mute", a => async () => { await outcome(a, { kind: "partner_reply", reply: "pending", note: "Quá hạn phản hồi" }); });
  direct("loss", a => async () => { await outcome(a, { kind: "write_off", note: "Không thu hồi được phần còn lại" }); });

  /* ---------- chia sẻ doanh thu, đặt lại ---------- */
  const share0 = CMD.share, unshare0 = CMD.unshare, reset0 = CMD.reset;
  CMD.share = () => {
    if (busy) return;
    pending = async q => { const days = Math.ceil((new Date(q.get("x")) - new Date()) / 864e5);
      await api(bridge.post(uid("own"), "/consent", { purpose: "FINANCING", scope: q.get("p"), days: Math.max(1, Math.min(365, days)) })); };
    try { share0(); } finally { pending = null; }
  };
  CMD.unshare = () => { const fin = S.fin[S.shop]; if (busy || !fin) return; commit(() => { unshare0(); }, async () => { await api(bridge.post(uid("own"), `/consent/${fin.id}/revoke`)); return "Đã ngừng chia sẻ."; }); };
  CMD.reset = async () => {
    if (busy) return;
    const shop = S.shop;
    reset0();
    Object.keys(store).forEach(apply);
    try { await api(bridge.post(uid("acc", shop), "/demo/reset")); await sync(shop); render(true); toast0(`Đã đặt lại dữ liệu demo của ${D.shops[shop].name}.`); }
    catch (e) { toast0(e.message); }
  };

  /* ---------- phần thêm vào màn hình ---------- */
  const prop0 = prop;
  window.prop = a => {
    const k = a.oid + a.id, r = S.role;
    let h;
    if (a.third) { S.role = "rm"; try { h = prop0(a).replaceAll("Chờ chủ shop duyệt", "Chờ người duyệt thay duyệt lần 2"); } finally { S.role = r; } }
    else h = prop0(a);
    if (a.st === "p1" && S.role === "acc" && !a.aid && !a.msg && ["CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST"].includes(a.type) && !S.aiDown)
      h = h.replace('<div class="acts">', `<div class="acts"><button class="btn sm" data-live="draft" data-k="${k}">${ic("spark", 16, 2)}Soạn tin gợi ý</button>`);
    return h;
  };
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-live]"); if (!b) return;
    if (busy) return toast0("Đang xử lý, chờ một chút.");
    const a = S.acts[b.dataset.k], o = byId(a.oid);
    b.disabled = true; b.innerHTML = '<span class="spin g"></span>Đang soạn tin, khoảng nửa phút';
    commit(() => {}, async () => { await api(bridge.post(uid("acc"), `/findings/${o.id}/draft`, { action_type: a.type })); return "Đã soạn tin. Kiểm tra trước khi duyệt."; });
  });


  const render0 = render;
  window.render = keep => {
    render0(keep);
    document.querySelectorAll("[data-set=lim]").forEach(x => { x.disabled = true; x.title = "Hạn mức do hệ thống quy định"; }); // ngưỡng nằm ở backend
    document.querySelectorAll("[data-do=limedit]").forEach(x => x.remove());
  };

  const setShop0 = setShop;
  window.setShop = v => { setShop0(v); refresh(); };
  document.addEventListener("change", e => { if (e.target.dataset.set === "role") refresh(); });
  addEventListener("focus", refresh);

  Promise.all(Object.keys(D.shops).map(s => sync(s))).then(() => render(true), e => { console.warn("Chưa đọc được đề xuất đã lưu", e); toast0("Chưa tải được trạng thái duyệt. Tải lại trang."); });
})();
