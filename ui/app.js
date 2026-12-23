/* Demo UI. Data comes from data.js. Demo profile lives in sessionStorage; reconciliation state lives in memory.
   Flow follows the final BPMN: accountant decides first, owner second when needed, re-check, people act outside the app. */
"use strict";
const D = window.DATA, MAX = 1000000, NEXT = "2026-12-07"; // default reminder: three business days after the data date
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const f = n => Math.abs(n).toLocaleString("en-US");
const sg = n => (n < 0 ? "-" : "") + f(n);
const vnd = n => sg(n) + " VND";
const pct = x => (x * 100).toFixed(1).replace(".", ",") + "%";
const dmy = s => s.split("-").reverse().join("/");
const int = s => +String(s).replace(/[^\d]/g, "");

// Show the same demo identity as the API, including when switching shops.
const shopUser = (shop, role, fallback) => {
  const actor = window.API_BRIDGE?.actors?.["u-"+shop.slice(4)+"-"+role];
  if (!actor || actor.merchant_id!==shop) return fallback;
  const ini = actor.name.split(" ").slice(-2).map(part=>part[0]).join("");
  return {name:esc(actor.name), title:esc(actor.role_label), ini:esc(ini)};
};
const WHO = {
  get acc() {return shopUser(S.shop,"acct",{name:"Lan Phương", title:"Kế toán", ini:"LP"});},
  get own() {return shopUser(S.shop,"owner",{name:"Hoàng Nam", title:"Chủ shop", ini:"HN"});},
  rm: {name: "Thu Trang", title: "Cán bộ VPBank", ini: "TT"}};
/* root cause per reference/root_causes.csv of the case: name_vi, loss_stage, default_owner */
const RCN = {"IN_TRANSIT":["Tiền đang về, còn trong hạn","in_transit",""],"FEE_NOT_ACCRUED":["Sổ chưa ghi phí cổng thanh toán","accounting","merchant_finance"],"FEE_OVERCHARGE":["Đối tác thu phí cao hơn hợp đồng","at_risk","payment_ops"],"STALE_FEE_SCHEDULE":["Sổ đang dùng biểu phí cũ","accounting","merchant_finance"],"SETTLEMENT_LATE":["Quá hạn nhưng chưa thấy tiền về ngân hàng","at_risk","payment_ops"],"REFUND_NOT_SYNCED":["Đã hoàn tiền cho khách nhưng sổ chưa ghi","accounting","merchant_finance"],"COD_NOT_REMITTED":["Hãng vận chuyển đã thu tiền nhưng chưa trả shop","at_risk","carrier_ops"],"TRANSFER_UNMATCHED":["Tiền đã vào tài khoản nhưng chưa biết của đơn nào","unapplied","bank_recon"],"DUPLICATE_CAPTURE":["Khách bị trừ tiền 2 lần cho 1 đơn","excess","payment_ops"],"PARTIAL_PAYMENT":["Khách mới trả một phần","at_risk","merchant_finance"],"PLATFORM_SUBSIDY_MISSING":["Sổ chưa ghi tiền sàn trợ giá","accounting","merchant_finance"],"COMMISSION_NOT_ACCRUED":["Sổ chưa ghi hoa hồng sàn","accounting","merchant_finance"],"PROVIDER_HOLD":["Đối tác đang giữ tiền, chưa trả","at_risk","payment_ops"],"SHIPPING_OMITTED":["Đối tác trả thiếu tiền ship khách đã trả","at_risk","payment_ops"],"CHARGEBACK":["Khách tranh chấp giao dịch thẻ, ngân hàng đã trừ tiền","realized","payment_ops"],"CANCEL_NOT_REFUNDED":["Đơn đã hủy nhưng chưa hoàn tiền cho khách","excess","merchant_finance"],"ORDER_MAPPING_ERROR":["Tiền bị ghi vào nhầm đơn","allocation","payment_ops"],"FALSE_PAYMENT_SUCCESS":["Máy POS báo đã thu nhưng tiền không về","at_risk","payment_ops"],"CASH_DRAWER_SHORT":["Tiền mặt cuối ca bị thiếu","realized","store_ops"],"WITHHOLDING_NOT_ACCRUED":["Sổ chưa ghi khoản sàn khấu trừ","accounting","merchant_finance"],"PAYOUT_NETTING":["Sàn phạt giao trễ dù đơn giao đúng hạn","at_risk","marketplace_ops"]};
const LOSS = {in_transit: "Chưa mất tiền, chỉ cần chờ", accounting: "Không mất tiền, chỉ cần sửa sổ", at_risk: "Cần đối tác xác nhận và chuyển phần chưa trả", unapplied: "Tiền đã về, chỉ cần gắn đúng đơn", excess: "Shop đang giữ tiền của khách", realized: "Tiền đã bị trừ", allocation: "Tổng tiền đúng nhưng ghi sai đơn"};
const OWNR = {merchant_finance: "kế toán", payment_ops: "kế toán, làm việc với cổng thanh toán", carrier_ops: "kế toán, làm việc với hãng vận chuyển", bank_recon: "kế toán, đối chiếu sao kê ngân hàng", store_ops: "quản lý cửa hàng", marketplace_ops: "kế toán, làm việc với sàn"};
/* an online order has no POS terminal: same cause, different name */
const rcName = (o, c) => c === "FALSE_PAYMENT_SUCCESS" && o.ch !== "POS" ? "Đơn báo đã thanh toán nhưng tiền không về" : (RCN[c] || [c])[0];
const rcLine = o => { const n = o.rc && RCN[o.rc]; return n ? `<p class="rcl small"><b>${o.wallet ? "Tiền đang ở ví, chưa rút về ngân hàng" : rcName(o, o.rc)}</b> <code title="Mã theo danh mục nguyên nhân của đề">${o.rc}</code><br>${o.wallet ? "Không mất tiền, chỉ cần rút về ngân hàng" : o.state === "issue" && lateOnly(o) ? "Chưa thấy tiền về ngân hàng, chưa kết luận mất tiền" : o.drawer ? "Tiền mặt kiểm được ít hơn máy POS" : LOSS[n[1]]}${n[2] ? `. Người xử lý: ${OWNR[n[2]]}.` : "."}</p>` : ""; };
const CH = {WEB: "Website", POS: "Tại quầy", SHOPEE: "Shopee", TIKTOK: "TikTok Shop"};
const SRC = {oms: ["Phần mềm bán hàng", "Đơn hàng, vận đơn, hoàn hủy", "KiotViet, Sapo, POS365"], bank: ["Tài khoản ngân hàng", "Sao kê tiền vào, tiền ra", ""], books: ["Sổ kế toán", "Doanh thu, phí, công nợ", "MISA, Fast, file Excel"],
  gateway: ["Cổng thanh toán, ví điện tử", "Giao dịch, phí", "VNPAY, MoMo, ZaloPay, VietQR"], carrier: ["Hãng giao hàng", "Tiền thu hộ (COD), phí giao hàng", "J&T, GHN, GHTK"], market: ["Sàn thương mại điện tử", "Đơn hàng, hoa hồng, thanh toán", "Shopee, TikTok Shop"]};

/* Channel decision and nearest VPBank service, used when the backend is not reachable; the wording is in recFor */
const ADVICE = {
  "MCH-018": {POS: {kind: "KEEP", vp: "SmartPOS"}, WEB: {kind: "ADD", vp: "MerchantQR"}},
  "MCH-011": {WEB: {kind: "ADD", vp: "EcomPay"}, TIKTOK: {kind: "KEEP"}, SHOPEE: {kind: "KEEP"}},
  "MCH-015": {POS: {kind: "ADD", vp: "MerchantQR"}}};
const P = {
  plus: '<path d="M12 5v14M5 12h14"/>', info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  spark: '<path d="M12 3.5l2.100 6.400L20.500 12l-6.400 2.100L12 20.500l-2.100-6.400L3.500 12l6.400-2.100z"/>', send: '<path d="M5 12h13M13 6l6 6-6 6"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>', sync: '<path d="M20 7a8 8 0 00-14.500-1.500M4 3v4h4M4 17a8 8 0 0014.500 1.500M20 21v-4h-4"/>',
  home: '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>', todo: '<rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8.500 12.500l2.500 2.500 4.500-5M9 4V2.500h6V4"/>', list: '<path d="M8 6h13M8 12h13M8 18h13M3.500 6h.01M3.500 12h.01M3.500 18h.01"/>',
  ok: '<path d="M5 12.500l4.500 4.500L19 7.500"/>', shop: '<path d="M4 9.500L5 4h14l1 5.500M5 10v10h14V10M4 9.500h16M9.500 20v-5.500h5V20"/>', log: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>',
  set: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>', back: '<path d="M15 5l-7 7 7 7"/>', go: '<path d="M9 5l7 7-7 7"/>', x: '<path d="M7 7l10 10M17 7L7 17"/>',
  run: '<path d="M20 11a8 8 0 10-2.300 6M20 5v6h-6"/>', copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4V4h11v1"/>', bank: '<path d="M4 10l8-5 8 5M5 10v8M10 10v8M14 10v8M19 10v8M3.500 20h17"/>', cash: '<rect x="3" y="7" width="18" height="11" rx="2"/><circle cx="12" cy="12.500" r="2.500"/>',
  msg: '<path d="M5 5h14a1 1 0 011 1v10a1 1 0 01-1 1h-8l-4 3.500V17H5a1 1 0 01-1-1V6a1 1 0 011-1z"/><path d="M8 10h8M8 13h5"/>',
  out: '<path d="M14 4h4a2 2 0 012 2v12a2 2 0 01-2 2h-4M10 16l-4-4 4-4M6 12h10"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 01-12 0zM12 17v4"/>', up: '<path d="M12 15V4M7.500 8.500L12 4l4.500 4.500M5 15v4h14v-4"/>', user: '<circle cx="12" cy="8" r="4"/><path d="M4.500 20.500c1.300-3.700 4.200-5.500 7.500-5.500s6.200 1.800 7.500 5.500"/>',
  cal: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 10h16M8.500 3v4M15.500 3v4"/>', bell: '<path d="M6 16V11a6 6 0 0112 0v5l1.500 2h-15zM10 21h4"/>', hash: '<path d="M9.500 4L7.500 20M16.500 4l-2 16M4.500 9h16M3.500 15h16"/>',
  mark: '<circle cx="12" cy="12" r="9"/><path d="M8 12.300l2.800 2.800L16 9.500"/>', clock: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>'};
const ic = (n, s = 20, w = 1.8) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]}</svg>`;
const logo = p => `<i class="pt" aria-hidden="true">${p === "Tiền mặt" ? ic("cash") : p === "Chuyển khoản" ? ic("bank") : p === "TikTok Shop" ? "TikTok" : p}</i>`;

/* ---------- state ---------- */
let S;
function reset() {
  S = {role: "own", shop: "MCH-018", ready: false, step: 0, on: {}, aiDown: false, tab: "issue", q: "", ch: "", p: "", log: [], off: {}, fin: {}, acts: {}, rec: {}, lim: {}, ask: {}, how: {}, st: "profile", fresh: {}, fee: {}, mem: {}, noti: {}, mfa: {}, dev: {}, feeok: {}, ck: "", ckshut: {}, sy: "store", chat: {}, sync: {}, fh: {}, newch: {}, own: {}, alt: {}, ord: {}, lf: "all", chg: {}, jump: ""};
  for (const o of D.orders) for (const a of o.acts || []) S.acts[o.id + a.id] = {...a, tpl: a.msg2 || a.msg, msg: "", oid: o.id, st: "p1", by: []};
}
reset();
const byId = id => D.orders.find(o => o.id === id);
const inShop = () => D.orders.filter(o => o.shop === S.shop);
/* every order of the shop, for channel totals: the demo orders plus grouped counts without order codes */
const whole = () => [...inShop(), ...D.cells.filter(c => c.shop === S.shop)];
const cnt = r => r.reduce((t, o) => t + (o.n || 1), 0);
const host = o => o.same ? byId(o.same) : o;
const actsOf = o => Object.values(S.acts).filter(a => a.oid === host(o).id);
const shopActs = () => Object.values(S.acts).filter(a => byId(a.oid).shop === S.shop && !noData(byId(a.oid)));
/* tasks the shop writes itself: no amount, no approval, never part of the reconciliation result */
const ownTasks = () => S.own[S.shop] || [], ownById = id => ownTasks().find(t => t.id === id);
const END = ["rej", "cancel", "closed"];
const offSrc = () => S.off[S.shop] || {};
const limit = () => S.lim[S.shop] || MAX;
const used = () => Object.keys(SRC).filter(k => ["oms", "bank", "books"].includes(k) || whole().some(o => o.src === k));
const noData = o => { const x = offSrc(); return !!(x.oms || x.bank || x[o.src] || (x.books && o.state === "issue" && o.exp === 0)); };
/* money still open: rule result minus what was recovered or written off */
const openAmt = o => { const r = S.rec[o.id] || 0; return o.exp >= 0 ? o.exp - r : o.exp + r; };
/* money in, counting what arrived after the reconciliation; a write-off is not money in, so the live layer keeps S.got apart from S.rec */
const gotNow = o => (o.got || 0) + (OWED.includes(o.rc) ? (S.got && o.id in S.got ? S.got[o.id] : S.rec[o.id] || 0) : 0);
const ended = o => { const a = actsOf(o); return a.length > 0 && a.every(x => END.includes(x.st)); };
const isShut = o => ended(o) && actsOf(o).some(x => x.st !== "rej");
const isDrop = o => ended(o) && !isShut(o);
const live = () => whole().filter(o => o.state === "issue" && !noData(o) && !isShut(o)); // bỏ đề xuất thì tiền vẫn thiếu
const fine = o => !noData(o) && (o.state === "ok" || (o.state === "issue" && isShut(o)));
const rank = (a, b) => a.pr.localeCompare(b.pr) || Math.abs(openAmt(b)) - Math.abs(openAmt(a));
const arank = (a, b) => byId(a.oid).pr.localeCompare(byId(b.oid).pr)
  || Number(b.kind === "refund") - Number(a.kind === "refund")
  || rank(byId(a.oid), byId(b.oid)) || a.id.localeCompare(b.id);
const now = () => new Date().toLocaleTimeString("vi-VN", {hour: "2-digit", minute: "2-digit"});
const today = () => new Date().toLocaleDateString("vi-VN", {day: "2-digit", month: "2-digit", year: "numeric"});
/* basis: what the action rests on (rule, document, file, source), shown in the log */
const say = (what, detail, oid, who, basis) => S.log.unshift({shop: S.shop, who: who || WHO[S.role], what, detail, oid, basis: basis || "", t: now(), d: today()});
const iso = s => s.split("/").reverse().join("-");
const BOT = {name: "Hệ thống", title: "Tự động"};

/* Second approval: above the limit (claims to the same partner are added up) or any change to the books */
function rule(a) {
  if (a.two != null) return a;
  if (a.kind === "book" || a.kind === "loss") return {two: true, why: "việc này sửa sổ của shop"};
  const single = a.kind !== "claim" || ["Khách hàng", "Cửa hàng"].includes(a.to), shop = byId(a.oid).shop;
  const sum = single ? a.amt : Object.values(S.acts).filter(x => byId(x.oid).shop === shop && x.kind === "claim" && x.to === a.to && !["rej", "cancel"].includes(x.st)).reduce((t, x) => t + x.amt, 0);
  if (a.amt > limit()) return {two: true, why: `trên ${f(limit())} VND`};
  if (sum > limit()) return {two: true, why: `tổng yêu cầu gửi ${a.to} là ${f(sum)} VND, trên ${f(limit())} VND`};
  return {two: false, why: `đến ${f(limit())} VND, không sửa sổ kế toán`};
}
/* Who may agree first is the shop's choice (set-up, Settings). "any": either the accountant or the owner; two-person tasks always need the owner. */
const ORD = {any: ["Kế toán hoặc chủ shop", "Khoản trong hạn mức chỉ cần một người. Khoản lớn, sửa sổ, ghi lỗ cần cả hai, ai duyệt trước cũng được."],
  accountant_first: ["Kế toán luôn duyệt trước", "Chủ shop chỉ duyệt khoản lớn, sửa sổ, ghi lỗ, sau khi kế toán đã duyệt."]};
const ord = () => S.ord[S.shop] || "any", free = () => ord() === "any";
/* a.mk: who drafted it by hand; that person cannot approve it, except a write-off, which always takes both */
const canSign = (a, r = S.role) => {
  if (!["acc", "own"].includes(r) || a.by.includes(r) || (a.mk === r && a.kind !== "loss")) return false;
  if (a.st === "p2") return a.by.includes("own") ? r === "acc" : r === "own";
  return ["p1", "back"].includes(a.st) && (r === "acc" || free() || (a.mk === "acc" && a.kind !== "loss"));
};
const third = a => a.st === "p2" && !canSign(a, "acc") && !canSign(a, "own"); // only the stand-in approver is left
const mine = a => canSign(a) && !(a.st === "back" && S.role === "own");
const stOf = a => a.st === "track" && atWallet(a) ? ["Chờ tiền về ngân hàng", "s"] : third(a) ? ["Chờ người duyệt thay đồng ý", "o"] : a.st === "p2" && a.by.includes("own") ? ["Chờ kế toán đồng ý", "o"] : a.st === "p1" && free() ? ["Chờ tạo việc", "o"] : ST[a.st];
const ordPick = (v, dis, inForm) => Object.entries(ORD).map(([k, [t, d]]) => `<label class="line ordp"><input type="radio" name="ord" ${inForm ? "" : 'data-set="ord"'} value="${k}" ${k === v ? "checked" : ""} ${dis ? "disabled" : ""}><div><b>${t}</b><div class="sub small">${d}</div></div></label>`).join("");
const ST = {p1: ["Chờ kế toán tạo việc", "o"], p2: ["Chờ chủ shop đồng ý", "o"], back: ["Chờ kế toán trả lời", "o"], ok: ["Chưa làm", "s"], track: ["Đã gửi, chờ phản hồi", "s"], part: ["Đã thu một phần", "o"],
  no: ["Đối tác từ chối", "r"], wait: ["Chờ xác nhận hoàn tiền", "s"], rej: ["Đã bỏ đề xuất", "n"], cancel: ["Tiền đã về", "g"], closed: ["Hoàn tất", "g"]};
const chip = ([t, c]) => `<span class="chip ${c}">${t}</span>`;
const lead = o => ["p2", "back", "no", "part", "p1", "ok", "track", "wait"].map(s => actsOf(o).find(x => x.st === s)).find(Boolean);
function status(o) {
  if (noData(o)) return ["Thiếu dữ liệu", "n"];
  if (o.state === "ok") return ["Đã khớp", "g"];
  if (o.state === "wait") return o.wallet ? ["Đang ở ví", "s"] : ["Đang về", "s"];
  return isShut(o) ? ["Hoàn tất", "g"] : isDrop(o) ? ["Đã từ chối", "n"] : stOf(lead(o));
}
const diff = o => {
  if (noData(o)) return "—";
  if (S.tab === "refund") return "Hoàn " + f(sumOf(actsOf(o).filter(activeRefund),a=>a.amt));
  if (o.rc === "ORDER_MAPPING_ERROR" && !ended(o)) return "Kiểm tra mã đơn";
  const v = openAmt(o); return v > 0 ? `<span class="neg">Thiếu ${f(v)}</span>` : v < 0 ? `<span class="warn">Thừa ${f(v)}</span>` : '<span class="sub">0</span>'; };
const nextOf = o => noData(o) || o.state === "ok" || ended(o) ? "" : o.wallet ? "Rút từ ví về ngân hàng" : o.state === "wait" ? `Dự kiến ${o.due.slice(0, 5)}` : lead(o).name;

/* Keep demo identity separate from the fixture actors, orders and merchant IDs. */
const profileRole = profile => profile.role === "owner" ? "own" : "acc";
const VIEW = "fms.view"; // shop and role being viewed, so a reload stays on the same shop
const keepView = () => { try { sessionStorage.setItem(VIEW, JSON.stringify([S.shop, S.role])); } catch {} };
const enter = profile => {
  S.profile = profile; S.role = profileRole(profile);
  try { const [shop, role] = JSON.parse(sessionStorage.getItem(VIEW)); if (Object.hasOwn(D.shops, shop) && ["own", "acc", "rm"].includes(role)) Object.assign(S, {shop, role}); } catch {}
  keepView();
};
function showProfile() {
  FMSOnboarding.mount({
    force: !!S.profile,
    initialProfile: S.profile,
    onFeedback() { sheet.inert = false; CMD.fb(); }, // the onboarding overlay makes the page inert; keep the feedback sheet usable
    onComplete(profile) {
      enter(profile);
      render();
    }
  });
}
function displayUser() {
  const w = WHO[S.role], p = S.profile;
  if (!p || S.role !== profileRole(p)) return w;
  const initials = p.fullName.split(/\s+/).slice(-2).map(part => [...part][0]).join("").toUpperCase();
  return {...w, name: esc(p.fullName), ini: esc(initials), email: esc(p.email) || "Chưa có", phone: esc(p.phone) || "Chưa có"};
}

/* ---------- frame ---------- */
const NAV = [["hom-nay", "home", "Tổng quan"], ["kenh", "shop", "Kênh bán"], ["don-hang", "list", "Đơn hàng"], ["viec", "todo", "Việc cần làm"], ["ket-noi", "plug", "Kết nối dữ liệu", "Kết nối"], ["he-thong", "set", "Thiết lập"]];
const route = () => { const [a, b, c] = location.hash.replace(/^#\/?/, "").split("/"); return [a || (S.ready ? "hom-nay" : "bat-dau"), b, c]; };
const queue = () => shopActs().filter(mine).sort(arank);
const todoN = () => [...shopActs(), ...ownTasks()].filter(a => a.st === "ok" && S.role === asgOf(a)).length;
/* orders with a proposal still waiting for approval; an order handled together with another one is listed once */
const ASK = ["p1", "p2", "back"];
const asking = o => !!o.id && !o.same && !noData(o) && actsOf(o).some(a => ASK.includes(a.st));
const mineN = () => new Set(queue().map(a => a.oid)).size;
/* demo-only: on an order page with a partner claim awaiting approval, simulate the money arriving first */
function early() {
  const [r, id] = route(), o = r === "don" && byId(id); if (!o) return "";
  const a = actsOf(o).find(x => ["p1", "p2"].includes(x.st) && x.kind === "claim" && x.to !== "Cửa hàng");
  return a ? `<label><input type="checkbox" data-early="${o.id + a.id}" ${a.early ? "checked" : ""}> Giả lập tiền về trước khi duyệt xong</label>` : "";
}
function frame() {
  const opt = (v, t, cur) => `<option value="${v}" ${v === cur ? "selected" : ""}>${t}</option>`, setup = route()[0] === "bat-dau";
  $("#demo").innerHTML = `<b>Bản demo, số liệu giả lập</b>
    ${setup ? "" : `<label>Vai trò <select data-set="role">${Object.entries(WHO).map(([k, w]) => opt(k, w.title, S.role)).join("")}</select></label>`}
    ${S.role === "rm" && !setup && window.BANKNAV ? "" : `<label>Shop <select data-set="shop">${Object.entries(D.shops).map(([k, s]) => opt(k, s.name, S.shop)).join("")}</select></label>`}
    ${setup ? "" : `<label><input type="checkbox" data-set="ai" ${S.aiDown ? "checked" : ""}> Giả lập AI lỗi</label>`}${early()}
    ${setup ? '<button data-do="skip">Bỏ qua thiết lập</button>' : ""}<button data-do="reset">Đặt lại demo</button>`;
  const w = displayUser(), s = D.shops[S.shop], cur = route()[0], rm = S.role === "rm", N = rm ? {viec: [window.BANKTODO ? BANKTODO() : 0, "shop cần liên hệ"]} : {viec: [todoN(), "việc"], "don-hang": [mineN(), "đơn chờ bạn duyệt"]}, bare = setup || (rm && !window.BANKNAV);
  $("#head").innerHTML = `<a class="brand" href="#/${setup ? "bat-dau" : "hom-nay"}">${ic("mark", 28, 2)}<span>Đối soát doanh thu</span></a><div class="shop">${rm && !setup ? "<b>VPBank</b><span>Khách hàng doanh nghiệp nhỏ và hộ kinh doanh</span>" : `<b>${esc(S.profile.companyName)}</b><span>Mẫu · ${esc(s.name)} · ${S.shop}</span>`}</div>
    <details class="who"><summary aria-label="Tài khoản"><i>${w.ini}</i><div><b>${w.name}</b><span>${w.title}</span></div></summary><div class="menu" role="menu">
      <div class="mhead"><i class="av">${w.ini}</i><div><b>${w.name}</b><span>${w.title}</span></div></div>
      ${S.role === "rm" && !setup ? "" : `<div class="msec"><span class="mlab">Cửa hàng</span>${Object.entries(D.shops).map(([k, x]) => `<button role="menuitemradio" aria-checked="${k === S.shop}" data-do="shopsw" data-s="${k}"><i class="sav">${esc(x.name[0])}</i><span><b>${esc(x.name)}</b><small>${x.type} · ${k}</small></span>${k === S.shop ? ic("ok", 16, 2.4) : ""}</button>`).join("")}</div>`}
      <div class="msec">${setup || S.role === "rm" ? "" : `<button role="menuitem" data-do="goset">${ic("user", 18)}Tài khoản</button><a role="menuitem" href="#/he-thong">${ic("set", 18)}Thiết lập</a><a role="menuitem" href="#/nhat-ky">${ic("log", 18)}Nhật ký</a>`}<button role="menuitem" data-do="fb">${ic("msg", 18)}Gửi góp ý</button></div></details>`;
  $("#shell").classList.toggle("bare", bare);
  $("#nav").hidden = bare;
  $("#nav").innerHTML = (rm && window.BANKNAV || NAV).map(([k, i, t, m]) => `<a href="#/${k}" data-k="${k}" ${cur === k || (k === "don-hang" && cur === "don") || (k === "he-thong" && cur === "nhat-ky") ? 'aria-current="page"' : ""}>${ic(i)}<span class="lf">${t}</span><span class="ls">${m || t}</span>${N[k] && N[k][0] ? `<span class="badge" aria-label="${N[k].join(" ")}">${N[k][0]}</span>` : ""}</a>`).join("");
}
function render(keep) {
  if (!S.profile) return showProfile();
  if (window.API_BRIDGE?.hold) return; // saved work is still loading: drawing now would show numbers that change a moment later
  frame(); S.botc = S.botc || {}; botPanel(); document.body.classList.toggle("botopen", !!S.bot && !$("#bot").hidden); const fb = $("#fb"); fb.innerHTML = `${ic("msg", 18, 1.8)}<span>Góp ý</span>`; fb.classList.toggle("low", route()[0] === "bat-dau" || (S.role === "rm" && !window.BANKNAV));
  const [a, b, c] = route(), V = {"bat-dau": setupView, "hom-nay": home, viec: work, "don-hang": ordersView, kenh: channels, "ket-noi": connView, "he-thong": () => settings("sys"), "nhat-ky": () => settings("sys", "log"), "cai-dat": () => settings("acc"), don: () => detail(b)};
  const boardLeft = keep && a === "viec" && $(".work-board")?.scrollLeft;
  $("#main").innerHTML = a === "bat-dau" ? setupView() : S.role === "rm" ? bankView() : (V[a] || home)();
  if (boardLeft && $(".work-board")) $(".work-board").scrollLeft = boardLeft;
  if (!keep) scrollTo(0, 0);
  /* opened from a task: bring that action card into view */
  if (!keep && a === "don" && c) { const el = document.getElementById("act-" + c); if (el) { el.classList.add("focus"); el.scrollIntoView({block: "center"}); } }
  if (S.jump) { const j = document.getElementById(S.jump); S.jump = ""; if (j) j.scrollIntoView({block: "start"}); }
}
const open_ = h => { if (location.hash === h) render(); else location.hash = h; };

/* ---------- first-time setup ---------- */
const swLine = (k, on, dis) => `<div class="line"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]}</div><div class="sub small">${k === "bank" ? D.shops[S.shop].bank : SRC[k][2]}</div></div><span class="swt${on ? " on" : ""}">${on ? "Đã kết nối" : "Chưa kết nối"}</span><button class="sw" role="switch" aria-checked="${on}" aria-label="${SRC[k][0]}" data-src="${k}" ${dis ? "disabled" : ""}></button></div>`;
/* how each source is linked: sign in and grant read access, VPBank NEO consent, or a file export */
const isVP = () => D.shops[S.shop].bank === "VPBank";
const how = k => (S.how || {})[k];
const pick = k => (k === "bank" ? [D.shops[S.shop].bank] : SRC[k][2].split(", ").filter(x => !/Excel/.test(x)));
const RANGE = () => `${D.shops[S.shop].from.slice(0, 5)}–${D.cutoff.slice(0, 5)}`;
/* setup: one row per source, upload by file; API lives in its own window */
function srcStat(k) {
  const h = S.on[k] && how(k), ex = k === "bank" ? `${D.shops[S.shop].bank} · Excel, CSV` : SRC[k][2];
  const st = !S.on[k] ? `<button class="btn sm" data-do="upl" data-s="${k}">${ic("up", 16, 2)}Tải lên</button>`
    : `<span class="chip ${h && h.kind === "file" ? "s" : "g"}">${h && h.kind === "file" ? "File" : "API"}</span><span class="swt on">${h && h.kind === "file" ? RANGE() : h && h.kind === "neo" ? "VPBank NEO" : h && h.name ? h.name : "Dữ liệu mẫu"}</span><button class="link" data-do="unlink" data-s="${k}">Gỡ</button>`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]} · ${ex}</div></div><div class="srcact">${st}</div></div>`;
}
/* upload window: the per-source upload list, opened from one button on the setup screen */
function uplPick() {
  const L = used();
  sheet.classList.add("wide");
  sheet.innerHTML = `<header><h2>Tải file lên</h2><button class="link" data-x aria-label="Đóng">Đóng</button></header>
    <div class="body"><div class="gdrv">${GDRIVE}<div><b>Google Drive</b><small>${S.gdrive ? "Đã kết nối · chọn file trực tiếp từ Drive" : "Chọn file trực tiếp từ Drive, không cần tải về máy"}</small></div>${S.gdrive ? '<button class="link" data-gd="0">Ngắt</button>' : '<button class="btn sm" data-gd="1">Kết nối</button>'}</div><div class="box">${L.map(srcStat).join("")}</div><p class="sub small">Đã có dữ liệu ${L.filter(k => S.on[k]).length}/${L.length} nguồn · CSV, Excel, tối đa 20 MB</p>
    <div class="acts"><button class="btn p" data-done>Xong</button></div></div>`;
  const close = () => { sheet.close(); render(true); };
  $("[data-x]", sheet).onclick = close; $("[data-done]", sheet).onclick = close;
  sheet.querySelectorAll("[data-do]").forEach(b => b.onclick = e => { e.stopPropagation(); const k = b.dataset.s;
    if (b.dataset.do === "upl") wizard(k); else { S.on[k] = false; delete S.how[k]; uplPick(); } });
  const gd = $("[data-gd]", sheet); gd.onclick = () => { S.gdrive = gd.dataset.gd === "1"; if (S.gdrive) toast("Đã kết nối Google Drive."); uplPick(); };
  if (!sheet.open) sheet.showModal();
}
const GDRIVE = '<svg class="gdi" viewBox="0 0 87.3 78" width="28" height="25" aria-hidden="true"><path d="m6.6 66.85 3.85 6.65c.8 1.4 1.95 2.5 3.3 3.3l13.75-23.8h-27.5c0 1.55.4 3.1 1.2 4.5z" fill="#0066da"/><path d="m43.65 25-13.75-23.8c-1.35.8-2.5 1.9-3.3 3.3l-25.4 44a9.06 9.06 0 0 0 -1.2 4.5h27.5z" fill="#00ac47"/><path d="m73.55 76.8c1.35-.8 2.5-1.9 3.3-3.3l1.6-2.75 7.65-13.25c.8-1.4 1.2-2.95 1.2-4.5h-27.502l5.852 11.5z" fill="#ea4335"/><path d="m43.65 25 13.75-23.8c-1.35-.8-2.9-1.2-4.5-1.2h-18.5c-1.6 0-3.15.45-4.5 1.2z" fill="#00832d"/><path d="m59.8 53h-32.3l-13.75 23.8c1.35.8 2.9 1.2 4.5 1.2h50.8c1.6 0 3.15-.45 4.5-1.2z" fill="#2684fc"/><path d="m73.4 26.5-12.7-22c-.8-1.4-1.95-2.5-3.3-3.3l-13.75 23.8 16.15 28h27.45c0-1.55-.4-3.1-1.2-4.5z" fill="#ffba00"/></svg>';
/* API window: integration list grouped by source, like an app's "Integrations" page; read-only, bank API only through VPBank NEO */
const LOGO_BG = ["#e8f1ec", "#e9eefb", "#fbefe3", "#f1ebfa", "#e6f3f6", "#f7e9ee"];
const plogo = name => { const h = [...name].reduce((a, c) => a + c.charCodeAt(0), 0); return `<span class="plogo" style="background:${LOGO_BG[h % LOGO_BG.length]}">${esc(name.replace(/[^A-Za-zÀ-ỹ0-9&]/g, "").slice(0, 2).toUpperCase())}</span>`; };
function apiWin() {
  const L = used(), cur = k => { const h = S.on[k] && how(k); return h && h.kind !== "file" ? h : null; };
  const opts = k => k === "bank" ? (isVP() ? ["VPBank NEO"] : []) : k === "market" ? Object.keys(D.shops[S.shop].ch).filter(c => ["SHOPEE", "TIKTOK"].includes(c)).map(c => CH[c]) : pick(k);
  const group = k => { const c = cur(k), O = opts(k), f = S.on[k] && how(k) && how(k).kind === "file";
    const head = `<div class="ghd"><div><b>${SRC[k][0]}</b><small>${SRC[k][1]}</small></div>${c ? `<span class="chip g">${ic("ok", 14, 2.4)}Đã kết nối</span>` : f ? '<span class="chip s">Đang dùng file</span>' : ""}</div>`;
    const cards = !O.length ? `<div class="pcard off">${plogo(D.shops[S.shop].bank)}<div><b>${esc(D.shops[S.shop].bank)}</b><small>Chưa hỗ trợ kết nối API</small></div></div>`
      : O.map(name => { const on = c && (c.kind === "neo" ? name === "VPBank NEO" : c.name === name);
        return `<div class="pcard ${on ? "on" : c ? "dim" : ""}">${plogo(name)}<div><b>${esc(name)}</b><small>${on ? "Đồng bộ 23:59 02/12" : "Chỉ đọc"}</small></div>${on ? `<button class="link" data-wx="${k}">Ngắt</button>` : c ? "" : `<button class="btn sm" data-wc="${k}" data-wn="${esc(name)}">Kết nối</button>`}</div>`; }).join("");
    return `<section class="pgrp">${head}<div class="pgrid">${cards}</div></section>`; };
  const n = L.filter(cur).length;
  sheet.classList.add("wide", "api");
  sheet.innerHTML = `<header><div><h2>Kết nối API</h2></div><button class="link" data-x aria-label="Đóng">Đóng</button></header>
    <div class="body">${L.map(group).join("")}</div>
    <footer class="pfoot"><span class="sub small">${ic("lock", 15, 2)}Quyền chỉ đọc</span><span class="pcount">${n}/${L.length} nguồn</span><button class="btn ${n ? "p" : ""}" data-done>${n ? "Xong" : "Để sau"}</button></footer>`;
  const close = () => { sheet.close(); sheet.classList.remove("api"); render(true); };
  $("[data-x]", sheet).onclick = close; $("[data-done]", sheet).onclick = close;
  sheet.querySelectorAll("[data-wc]").forEach(b => b.onclick = () => { const k = b.dataset.wc; S.how = S.how || {}; linked(k, k === "bank" ? {kind: "neo"} : {kind: "api", name: b.dataset.wn}); apiWin(); });
  sheet.querySelectorAll("[data-wx]").forEach(b => b.onclick = () => { const k = b.dataset.wx; S.on[k] = false; delete S.how[k]; apiWin(); });
  if (!sheet.open) sheet.showModal();
}
function srcLine(k) {
  const h = S.on[k] && how(k), ex = k === "bank" ? `${D.shops[S.shop].bank} · ${isVP() ? "Kết nối trực tiếp" : "Tải sao kê Excel, CSV"}` : SRC[k][2];
  const st = !S.on[k] ? "" : h && h.kind === "file" ? `Đã tải file ${RANGE()}` : h && h.kind === "neo" ? "Đã kết nối qua VPBank NEO" : `Đã kết nối${h && h.name ? " " + h.name : ""}`;
  const acts = S.on[k] ? `<span class="swt on">${st}</span><button class="link" data-do="unlink" data-s="${k}">Gỡ</button>`
    : `${k !== "bank" ? `<button class="btn sm" data-do="link" data-s="${k}">Kết nối API</button>` : isVP() ? `<button class="btn sm" data-do="link" data-s="bank">Kết nối VPBank NEO</button>` : ""}<button class="btn sm${k === "bank" && !isVP() ? "" : " ghost"}" data-do="upl" data-s="${k}">${ic("up", 16, 2)}Tải file lên</button>`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]}</div><div class="sub small">${ex}</div></div><div class="srcact">${acts}</div></div>`;
}
/* a source got linked: in Settings it also clears a pause and goes to the log */
function linked(k, h) {
  S.on[k] = true; S.how[k] = h;
  if (route()[0] === "ket-noi") { delete offSrc()[k]; say("Kết nối nguồn dữ liệu", `${SRC[k][0]}: ${h.kind === "file" ? "tải file" : h.kind === "neo" ? "VPBank NEO" : h.name}`); toast("Đã lưu."); }
}
const RUNS = ["Tải dữ liệu", "Ẩn thông tin người mua", "Tính số tiền dự kiến nhận", "Đối chiếu sao kê", "Phân loại chênh lệch"];
const runList = () => `<ol class="run">${RUNS.map((t, i) => `<li><i>${i + 1}</i>${t}</li>`).join("")}</ol>`;
function setupView() {
  const n = S.step, all = used(), on = all.filter(k => S.on[k]), B = ["Hồ sơ", "Nhập dữ liệu", "Đối soát lần đầu"], step = Math.min(n + 2, B.length);
  const nApi = all.filter(k => S.on[k] && how(k) && how(k).kind !== "file").length;
  const body = n === 0 ? `<h1>Nhập dữ liệu</h1>
      <div class="apicta"><span class="apii">${ic("sync", 22, 2)}</span><div><b>${nApi ? `Đã kết nối API ${nApi}/${all.length} nguồn` : "Kết nối API"}</b><small>Tự đồng bộ hằng ngày</small></div><button class="btn p" data-do="apiwin">${nApi ? "Quản lý" : "Kết nối"}</button></div>
      <div class="apicta upcta"><span class="apii">${ic("up", 22, 2)}</span><div><b>Hoặc tải file lên</b><small>Đã có dữ liệu ${on.length}/${all.length} nguồn · CSV, Excel, tối đa 20 MB</small></div><button class="btn" data-do="uplpick">Tải file lên</button></div>
      <div class="acts"><button class="btn" data-do="prev">Quay lại</button>${on.length < all.length ? `<button class="btn ${on.length ? "" : "p"}" data-do="allon">Dùng dữ liệu mẫu</button>` : ""}${on.length ? `<button class="btn p" data-do="next">Tiếp tục</button>` : ""}</div>
      `
    : n === 1 ? `<h1>Đối soát lần đầu</h1><p class="sub">Tìm thấy ${cnt(whole())} đơn hàng từ ${D.shops[S.shop].from} đến ${D.cutoff}. Sau lần đầu, hệ thống tự đối soát hằng ngày.</p>
      <h2 class="runh">Hệ thống sẽ thực hiện</h2>${runList()}
      <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="first">Bắt đầu đối soát</button></div>`
    : "";
  return `<div class="setup"><div class="obar"><div class="obh"><b>Thiết lập cửa hàng</b><span>Bước ${step}/${B.length} · ${B[step - 1]}</span></div><div class="ckbar" role="progressbar" aria-valuemin="0" aria-valuemax="${B.length}" aria-valuenow="${step}"><i style="width:${(step) / B.length * 100}%"></i></div></div>
    <section class="card big">${body}</section></div>`;
}
/* ---------- home ---------- */

/* owner's setup checklist on the home screen, like Sapo's: one open item at a time, hidden when all done */
function checklist() {
  if (S.role !== "own") return "";
  const u = used(), on = u.filter(k => !offSrc()[k]).length;
  const L = [["first", "Đối soát lần đầu", `Đã đối soát ${cnt(whole())} đơn.`, true],
    ["src", "Kết nối đủ nguồn dữ liệu", `Đã kết nối ${on}/${u.length} nguồn.`, on === u.length, "Kết nối dữ liệu"],
    ["fee", "Kiểm tra biểu phí đối tác", "Đối chiếu với hợp đồng.", !!S.feeok[S.shop], "Xem biểu phí"],
    ["share", "Đồng ý chia sẻ doanh thu (tùy chọn)", "Chỉ khi bạn muốn VPBank xem doanh thu đã xác minh để xét vốn. Có thể ngừng bất cứ lúc nào.", !!S.fin[S.shop], "Xem chia sẻ dữ liệu"]];
  const done = L.filter(x => x[3]).length; if (done === L.length) return "";
  const cur = L.find(x => x[0] === S.ck && !x[3]) || L.find(x => !x[3]), shut = !S.ckshut[S.shop];
  return `<section class="card ck"><button class="ckh" data-do="ckfold" aria-expanded="${!shut}"><span><b>Hoàn tất thiết lập</b><small>Đã hoàn thành ${done}/${L.length} bước</small></span>${ic(shut ? "go" : "back", 18)}</button>
    <div class="ckbar"><i style="width:${done / L.length * 100}%"></i></div>
    ${shut ? "" : `<ol class="cklist">${L.map(([k, h, d, ok, b]) => `<li class="${ok ? "y" : ""}${k === cur[0] ? " open" : ""}"><button class="cki" data-do="ckopen" data-k="${k}" ${ok ? "disabled" : ""}><i>${ok ? ic("ok", 13, 3) : ""}</i><span>${h}</span></button>${k === cur[0] ? `<div class="ckd"><p class="sub small">${d}</p><button class="btn p sm" data-do="ckgo" data-k="${k}">${b}</button></div>` : ""}</li>`).join("")}</ol>`}</section>`;
}
// An order's open net exposure and the gross refund to its customer are distinct.
const actionable = o => o.state === "issue" && !noData(o) && !isShut(o);
const missingMoney = o => actionable(o) && openAmt(o) > 0;
/* Not in the bank is not the same as lost. "late": past due, nothing seen in the bank yet, so no conclusion; wallets and marketplaces may be holding it as a balance.
   Every other shortage has evidence that less was paid. o.wallet: the partner reports it paid out, so it only has to be withdrawn. */
const lateOnly = o => ["COD_NOT_REMITTED", "SETTLEMENT_LATE", "PROVIDER_HOLD"].includes(o.rc);
const hasWallet = o => o.src === "market" || ["MoMo", "ZaloPay"].includes(o.p);
const seeWallet = o => o.rc === "SETTLEMENT_LATE" && hasWallet(o);
const atWallet = a => a.type === "PROVIDER_REQUEST" && !!byId(a.oid) && seeWallet(byId(a.oid)); // the task is to look in the wallet, then withdraw; contacting the partner comes second
const gapName = o => o.rc === "PROVIDER_HOLD" ? "Đang bị giữ" : lateOnly(o) ? "Quá hạn chưa về" : "Còn thiếu";
const activeRefund = a => a.kind === "refund" && !END.includes(a.st);
const cashOrder = o => o.p === "Tiền mặt";
const atCounter = o => cashOrder(o) || (!o.p && o.src === "oms"); // never reaches the bank account
const sumOf = (rows, value) => rows.reduce((sum, row) => sum + value(row), 0);
const onlineScope = () => window.API_BRIDGE?.system?.online_only;
function scopeText() {
  if (onlineScope()) return S.shop === "MCH-015" ? "Chỉ minh họa đơn tại quầy ORD-00219" : "Chỉ đơn trực tuyến";
  return "";
}
/* A task is late when its due date, or the partner's reply date, is before the data cut-off (the demo's "today"). */
const lateTask = a => a.st === "ok" ? dueOf(a) < isoOf(D.cutoff) : ["track", "part", "no", "wait"].includes(a.st) && (a.esc > 0 || (!!a.rem && isoOf(a.rem) < isoOf(D.cutoff)));
/* Overview shows how far the work has got; the tasks themselves live in Việc cần làm. Dropped proposals are not counted. */
function progress() {
  const A = [...shopActs().filter(a => a.st !== "rej"), ...ownTasks()], of = (...st) => A.filter(a => st.includes(a.st)), n = A.length, me = todoN();
  const ask = of("p1", "p2", "back"), todo = of("ok"), wait = of("track", "part", "no", "wait"), done = of("closed", "cancel"), late = A.filter(lateTask), ap = mineN();
  const next = todo.map(dueOf).sort()[0], G = [["pg4", "Chờ duyệt", ask, "apv"], ["pg3", "Cần làm", todo, "lam"], ["pg2", "Chờ kết quả", wait, "cho"], ["pg1", "Đã xong", done, "xong"]];
  return `<section class="card prog"><header><h2>Tiến độ công việc</h2>${n ? `<span class="chip ${late.length ? "r" : "g"}">${late.length ? `${late.length} việc trễ hạn` : "Không có việc trễ hạn"}</span>` : ""}</header>
    ${n ? `<p class="pgt"><b class="num">${done.length}/${n}</b> việc đã xong${next ? ` · Hạn gần nhất ${dmy(next)}` : ""}</p>
    <div class="pgb" aria-hidden="true">${[...G].reverse().filter(g => g[2].length).map(g => `<i class="${g[0]}" style="flex:${g[2].length}"></i>`).join("")}</div>
    <div class="pgs">${G.map(([c, t, l, w]) => `<button class="${c}" data-${w === "apv" ? "tab" : "wt"}="${w}"><span>${t}</span><b class="num">${l.length}</b></button>`).join("")}</div>` : '<p class="sub">Chưa có việc nào.</p>'}
    <div class="pgf">${ap ? `<button class="btn p" data-tab="apv">Xem ${ap} đơn chờ bạn duyệt</button>${me ? `<a class="link" href="#/viec">${me} việc đang giao cho bạn →</a>` : ""}` : me ? `<a class="btn p" href="#/viec">Làm ${me} việc được giao</a>` : `<a class="btn" href="#/viec">Xem tiến độ từng việc</a><span class="sub small">Bạn không có việc nào đang chờ.</span>`}</div></section>`;
}
/* where the totals come from; each total opens its orders, and each order lists its source records */
function sourceNote() {
  const on = used().filter(k => !offSrc()[k]), all = cnt(whole()), miss = cnt(whole().filter(noData));
  return `<details class="srcn" ${folded("src", false)}><summary>Số liệu lấy từ ${on.length} nguồn · ${all - miss}/${all} đơn đủ dữ liệu</summary>
    ${kv([["Đã về ngân hàng", "Sao kê ngân hàng, bảng kê đối tác"], ["Chưa nhận đủ", "Đơn hàng trừ phí hợp đồng, so với tiền đã về ngân hàng"], ["Đang về", "Đơn hàng, hạn trả trong hợp đồng"], ["Hoàn tiền khách", "Giao dịch thu trùng, đơn hủy chưa hoàn"]])}
    <p class="sub small">Đang dùng: ${on.map(k => SRC[k][0]).join("; ")}. Ứng dụng này và app ngân hàng không đọc được số dư ví MoMo, ZaloPay hay ví sàn, cần mở ví để xem. Mở từng đơn để xem mã chứng từ gốc. <a class="link" href="#/ket-noi">Xem nguồn dữ liệu</a></p></details>`;
}
/* ageing report: money still owed per partner, split by days past the due date. Orders without a due date (chargeback, held money, customer debt) have their own column. */
const AGES = [["1–30 ngày", o => o.age > 0 && o.age <= 30], ["31–60 ngày", o => o.age > 30 && o.age <= 60], ["Trên 60 ngày", o => o.age > 60], ["Chưa có hạn", o => !(o.age > 0)]];
const owedRows = () => whole().filter(o => missingMoney(o) && !atCounter(o)), owerOf = o => o.cust ? "Khách chưa trả đủ" : o.p || "Chưa rõ đối tác";
function debtors() {
  const who = new Map(), all = owedRows(), amt = n => n ? f(n) : '<span class="sub">0</span>';
  for (const o of all) who.set(owerOf(o), [...(who.get(owerOf(o)) || []), o]);
  if (!who.size) return "";
  const ages = AGES.filter(([, fn], i) => i < 3 || all.some(fn)), split = r => ages.map(([, fn], i) => `<td class="num${i === 2 && r.some(fn) ? " neg" : ""}">${amt(sumOf(r.filter(fn), openAmt))}</td>`).join("");
  const kinds = r => [...new Set(r.map(o => seeWallet(o) ? "Quá hạn, xem ví trước" : lateOnly(o) ? gapName(o).replace(" chưa về", "") : o.rc ? "Có chênh lệch" : "Cần xác minh"))].join("; ");
  const rows = [...who].map(([k, r]) => ({k, r, p: r[0].cust ? "" : r[0].p, n: sumOf(r, openAmt)})).sort((a, b) => b.n - a.n);
  return `<section class="card agec"><header><div><h2>Tuổi nợ theo đối tác</h2><p class="sub small">Đến hết ${D.cutoff} · Đơn vị: VND</p></div><div class="lh"><button class="link" data-do="agecsv">Xuất CSV</button><button class="link" data-tab="short">Xem từng đơn →</button></div></header><div class="wrap"><table class="cht debt"><thead><tr><th>Đối tác</th><th class="num">Đơn</th><th class="num">Chưa nhận</th>${ages.map(([t]) => `<th class="num">${t}</th>`).join("")}</tr></thead><tbody>${rows.map(x => `<tr ${x.p ? `data-debtor="${esc(x.p)}"` : ""}><td>${x.p ? `<a href="#/don-hang" data-debtor="${esc(x.p)}">${esc(x.k)}</a>` : esc(x.k)}${x.p ? `<div class="sub small">${kinds(x.r)}</div>` : ""}</td><td class="num">${x.r.length}</td><td class="num"><b>${f(x.n)}</b></td>${split(x.r)}</tr>`).join("")}</tbody>
    <tfoot><tr><td>Tổng</td><td class="num">${all.length}</td><td class="num">${f(sumOf(all, openAmt))}</td>${split(all)}</tr></tfoot></table></div>
    <p class="sub small">Số ngày tính từ hạn trả trong hợp đồng. Quá hạn là chưa thấy tiền ở ngân hàng, chưa kết luận mất tiền.</p></section>`;
}
function saveCsv(name, rows) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + rows.map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n") + "\n"], {type: "text/csv"}));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
function home() {
  const all = whole(), L = live(), wait = all.filter(o => o.state === "wait" && !noData(o));
  const ok = cnt(all.filter(fine)), miss = cnt(all.filter(noData));
  const short = sumOf(L, o => Math.max(0,openAmt(o))), over = sumOf(L, o => Math.max(0,-openAmt(o)));
  const pending = shopActs().filter(a => !END.includes(a.st)).sort(arank);
  const refunds = pending.filter(activeRefund), totalRefund = sumOf(refunds,a=>a.amt);
  const hasReview = L.some(o => o.rc === "ORDER_MAPPING_ERROR" || o.rc === "TRANSFER_UNMATCHED");
  const summary = short ? "Chưa nhận đủ" : hasReview ? "Kiểm tra phân bổ" : "Đơn cần kiểm tra";
  const owedByCustomers = sumOf(L.filter(o=>o.cust),o=>Math.max(0,openAmt(o)));
  const owed = L.filter(missingMoney), notSeen = sumOf(owed.filter(lateOnly), openAmt), real = sumOf(owed.filter(o => o.rc && !lateOnly(o) && !o.cust), openAmt), unsure = short - notSeen - owedByCustomers - real, inWallet = wait.filter(o => o.wallet);
  const amount = short ? vnd(short) : cnt(L)+" đơn";
  const checked = all.filter(o=>!noData(o));
  const received = sumOf(checked.filter(o=>!atCounter(o)),gotNow), extra = nonSales(D.shops[S.shop]);
  const waiting = sumOf(wait,o=>o.net || 0);
  return `<div class="hi"><div><h1>Tổng quan</h1>${scopeText()?`<p class="sub">${scopeText()}</p>`:""}</div><div class="upd"><button class="btn sm" data-do="upd">${ic("sync",16,2)}Cập nhật dữ liệu</button><p class="sub small">Dữ liệu đến hết ${D.cutoff}</p></div></div>
    ${miss?`<div class="note w">${miss} đơn thiếu dữ liệu, chưa tính vào kết quả. <a class="link" href="#/ket-noi">Kiểm tra nguồn</a></div>`:""}
    <section class="card balance">
      <header><h2>${cnt(checked)} đơn đã đối soát</h2><button class="link" data-tab="all">Xem tất cả đơn →</button></header>
      <div class="tiles money-tiles">
        <div class="tile"><span>Đã về ngân hàng</span><b class="num">${vnd(received)}</b><small>Sau phí, không gồm tiền mặt</small></div>
        ${refunds.length?`<button class="tile refund" data-tab="refund"><span>Hoàn tiền khách</span><b class="num">${vnd(totalRefund)}</b><small>${refunds.length} yêu cầu chưa hoàn tất · Giữ thừa sau phí ${vnd(over)}</small></button>`:""}
        <button class="tile b" data-tab="${short ? "short" : "issue"}"><span>${summary}</span><b class="num">${amount}</b><small>${short?[real>0&&"Có chênh lệch "+vnd(real),notSeen&&"Quá hạn chưa về "+vnd(notSeen),owedByCustomers&&"Khách chưa trả đủ "+vnd(owedByCustomers),unsure>0&&"Cần xác minh "+vnd(unsure)].filter(Boolean).join("<br>"):hasReview?"Tiền đã về, cần kiểm tra mã đơn":"Xem chi tiết từng đơn"}</small></button>
        <button class="tile c" data-tab="wait"><span>Đang về trong hạn</span><b class="num">${vnd(waiting)}</b><small>${cnt(wait)} đơn · ${inWallet.length ? `${inWallet.length} đơn đang ở ví, cần rút` : "Chưa cần liên hệ"}</small></button>
        ${refunds.length?"":`<button class="tile" data-tab="ok"><span>Đã khớp</span><b class="num">${ok} đơn</b><small>Xem đơn đã kiểm tra xong</small></button>`}
      </div>
      <div class="review-links"><button class="link" data-tab="issue">Xem ${cnt(L)} đơn cần xử lý →</button>
        ${hasReview?'<button class="link" data-tab="mapping">Kiểm tra đơn ghép nhầm →</button>':""}</div>
      ${extra.length ? `<details class="breakdown"><summary>Tiền ra vào không phải từ bán hàng</summary>${kv(extra)}<p class="sub small">Không phải tiền bán hàng, không tính vào các số ở trên.</p></details>` : ""}
      ${sourceNote()}
    </section>
    ${progress()}
    ${debtors()}${chTable()}${checklist()}`;
}
/* per channel: money received, on the way and missing, match rate, payout time (fees are on Kênh bán); a row opens the orders of that channel */
function chTable() {
  const s = D.shops[S.shop], all = whole().filter(o => !noData(o));
  const rows = Object.entries(s.ch).map(([c, m]) => { const r = all.filter(o => o.ch === c), n = cnt(r), ok = cnt(r.filter(fine)), debt = r.filter(o => o.state === "issue" && !isShut(o) && openAmt(o) > 0).reduce((t, o) => t + openAmt(o), 0); return `<tr data-chf="${c}"><td><a href="#/don-hang" data-chf="${c}">${CH[c]}</a></td><td class="num">${f(sumOf(r.filter(o => !atCounter(o)), gotNow))}</td><td class="num">${f(sumOf(r.filter(o => o.state === "wait"), o => o.net || 0))}</td><td class="num${debt ? " neg" : ""}">${f(debt)}</td><td class="num">${n ? pct(ok / n) : "Chưa có"}</td><td class="num">${String(m.days).replace(".", ",")} ngày</td></tr>`; }).join("");
  return `<section class="card"><header><div><h2>Theo kênh bán</h2><p class="sub small">Đơn vị: VND</p></div><a class="link" href="#/kenh">Chi tiết</a></header><div class="wrap"><table class="cht"><thead><tr><th>Kênh</th><th class="num">Đã về</th><th class="num">Đang về</th><th class="num">Chưa nhận đủ</th><th class="num">Tỷ lệ khớp</th><th class="num">Tiền về sau</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}

/* ---------- work board ---------- */
const WORK_LANES = [
  {id: "duyet", title: "Chờ duyệt", states: ASK, icon: "todo", empty: "Chưa có đề xuất chờ duyệt."},
  {id: "lam", title: "Cần làm", states: ["ok"], icon: "list", empty: "Việc được duyệt sẽ xuất hiện ở đây."},
  {id: "cho", title: "Chờ kết quả", states: ["track", "part", "no", "wait"], icon: "clock", empty: "Các yêu cầu đã gửi sẽ xuất hiện ở đây."},
  {id: "xong", title: "Đã xong", states: ["closed", "cancel"], icon: "mark", empty: "Chưa có việc hoàn tất."}
];
const workDestination = a => a.st === "ok" && (asgOf(a) === S.role || S.role === "own") // the owner may also finish the accountant's task
  ? (["claim", "refund"].includes(a.kind) ? "cho" : "xong") : "";

/* person in charge, shown as initials; the full name is in the tooltip and for screen readers */
const pic = a => { const p = asgOf(a), t = esc(`Người làm: ${WHO[p].name} (${WHO[p].title.toLowerCase()})`); return `<i class="pic ${p}" role="img" title="${t}" aria-label="${t}">${esc(WHO[p].ini)}</i>`; };
/* sparkle in the corner: the reconciliation proposed this task. Tasks written by a person have none. */
const auto = a => a.kind !== "loss" && !a.mk, sparkle = a => auto(a) ? `<i class="auto" role="img" title="Hệ thống tự đề xuất" aria-label="Hệ thống tự đề xuất">${ic("spark", 15, 2)}</i>` : "";
function workCard(a, lane) {
  const o = byId(a.oid), key = esc(a.oid + a.id), next = workDestination(a);
  const flag = o.pr === "P0" && lane !== "xong" ? "Khẩn cấp" : "", state = ["no", "part"].includes(a.st) ? ST[a.st][0] : "";
  const date = lane === "cho" && a.rem ? "Nhắc " + a.rem : "Hạn " + dmy(dueOf(a));
  return `<article class="work-card" ${next ? `draggable="true" data-task="${key}"` : ""}>
    <a class="work-open" draggable="false" href="#/don/${o.id}/${a.id}">${sparkle(a)}
      ${flag ? `<span class="work-priority P0">${flag}</span>` : ""}<h3>${esc(a.tname || a.name)}</h3>
      <div class="work-foot"><div><span class="work-value num">${vnd(a.amt)}</span>
        <span class="work-meta">${lane === "xong" ? "" : `<span class="work-date ${lateTask(a) ? "late" : ""}">${lateTask(a) ? "Trễ hạn · " : ""}${esc(date)}</span>`}<span>${o.id}</span>${state ? `<span>${esc(state)}</span>` : ""}</span></div>${pic(a)}</div>
    </a>${next ? `<button class="work-record" data-act="did" data-k="${key}">Ghi nhận kết quả ${ic("go", 14)}</button>` : ""}
  </article>`;
}

/* ---------- the shop's own tasks ---------- */
const OWN_ST = {lam: "ok", cho: "track", xong: "closed"}, OWN_LANE = {ok: "lam", track: "cho", closed: "xong"}, OWN_KEY = "own:";
const laneName = id => WORK_LANES.find(l => l.id === id).title;
function ownCard(t) {
  const lane = OWN_LANE[t.st], late = lateTask(t);
  return `<article class="work-card own" draggable="true" data-task="${OWN_KEY + t.id}"><div class="work-open"><span class="work-priority">Tự tạo</span><h3>${esc(t.name)}</h3>
      <div class="work-foot"><span class="work-meta">${lane === "xong" ? "" : `<span class="work-date ${late ? "late" : ""}">${late ? "Trễ hạn · " : ""}Hạn ${dmy(t.due)}</span>`}${t.oid ? `<a href="#/don/${t.oid}" draggable="false">${t.oid}</a>` : ""}</span>${pic(t)}</div></div>
    <button class="work-record" data-do="ownopen" data-id="${t.id}">Đổi trạng thái ${ic("go", 14)}</button></article>`;
}
const ownForm = () => `<label>Tên việc<input class="in" name="t" maxlength="120" autocomplete="off" placeholder="Ví dụ: Gọi J&amp;T hỏi lịch trả tiền"></label>
  <label>Người làm<select class="in" name="w">${["own", "acc"].map(k => `<option value="${k}" ${k === S.role ? "selected" : ""}>${esc(WHO[k].name)} (${WHO[k].title.toLowerCase()})</option>`).join("")}</select></label>
  <label>Hạn<input class="in" type="date" name="d" min="${isoOf(D.cutoff)}" value="${plusDays(isoOf(D.cutoff), 2)}"></label>
  <label>Mã đơn (không bắt buộc)<input class="in" name="o" maxlength="12" autocomplete="off" placeholder="ORD-00047"></label>
  <p class="sub small">Việc tự tạo không cần duyệt và không đổi số tiền đối soát.</p>`;
/* returns an error, or "" when it can be saved. An order that already has an open task needs a second press. */
let ownWarned = "";
function ownCheck(q) {
  const t = q.get("t").trim(), d = q.get("d"), oid = q.get("o").trim().toUpperCase();
  if (t.length < 3) return "Nhập tên việc, ít nhất 3 ký tự.";
  if (!d || d < isoOf(D.cutoff)) return `Hạn từ ngày ${D.cutoff} trở đi.`;
  if (!oid) return "";
  if (!inShop().some(o => o.id === oid)) return `Shop không có đơn ${oid}.`;
  const same = shopActs().find(a => a.oid === oid && !END.includes(a.st));
  if (!same || ownWarned === oid) return "";
  ownWarned = oid;
  return `Đơn này đã có việc "${same.tname || same.name}". Bấm Thêm việc lần nữa nếu vẫn muốn thêm.`;
}
const ownValues = q => ({name: q.get("t").trim(), asg: q.get("w"), due: q.get("d"), oid: q.get("o").trim().toUpperCase()});
function moveOwn(id, lane) {
  const t = ownById(id); if (!t || t.st === OWN_ST[lane]) return;
  t.st = OWN_ST[lane]; say("Đổi trạng thái việc", `${t.name}: ${laneName(lane)}`, t.oid); toast(`Đã chuyển sang ${laneName(lane)}.`); render(true);
}
function removeOwn(id) {
  const t = ownById(id); if (!t) return;
  S.own[S.shop] = ownTasks().filter(x => x !== t); say("Xóa việc tự tạo", t.name, t.oid); toast("Đã xóa việc."); render(true);
}

function work() {
  const actions = shopActs().sort((a, b) => Number(lateTask(b)) - Number(lateTask(a)) || arank(a, b));
  const approvals = whole().filter(asking).length;
  const own = [...ownTasks()].sort((a, b) => a.due.localeCompare(b.due));
  return `<div class="hi work-heading"><h1>Việc cần làm</h1><div class="acts0">${approvals ? `<button class="btn sm" data-tab="apv">Xem ${approvals} đơn chờ duyệt ${ic("go", 14)}</button>` : ""}<button class="btn sm p" data-do="addtask">+ Thêm việc</button></div></div>
    <div class="work-board" role="region" aria-label="Bảng tiến độ công việc" tabindex="0">${WORK_LANES.map(lane => {
      const cards = [...actions.filter(a => lane.states.includes(a.st)).map(a => workCard(a, lane.id)), ...own.filter(t => OWN_LANE[t.st] === lane.id).map(ownCard)];
      return `<section class="work-lane" data-lane="${lane.id}" id="lane-${lane.id}" aria-labelledby="lane-title-${lane.id}">
        <header><span class="lane-icon">${ic(lane.icon, 16)}</span><h2 id="lane-title-${lane.id}">${lane.title}</h2><span class="lane-count">${cards.length}</span></header>
        ${cards.join("") || `<p class="lane-empty">${lane.empty}</p>`}</section>`;
    }).join("")}</div>`;
}

// Dropping opens the same confirmation as the button, including the live API validation.
let draggedTask = "";
/* lanes a card may be dropped on: an own task goes anywhere but Chờ duyệt, a proposed one only to its next step */
function dropLanes(key) {
  if (key.startsWith(OWN_KEY)) { const t = ownById(key.slice(OWN_KEY.length)); return t ? Object.keys(OWN_ST).filter(l => OWN_ST[l] !== t.st) : []; }
  const a = S.acts[key], to = a && byId(a.oid).shop === S.shop && workDestination(a);
  return to ? [to] : [];
}
function endWorkDrag() {
  draggedTask = "";
  document.querySelectorAll(".work-lane.drop-target").forEach(x => x.classList.remove("drop-target"));
  document.querySelector(".work-card.dragging")?.classList.remove("dragging");
}
document.addEventListener("dragstart", e => {
  const card = e.target.closest(".work-card[data-task]");
  if (!card || !dropLanes(card.dataset.task).length) return;
  draggedTask = card.dataset.task;
  e.dataTransfer.effectAllowed = "move";
  e.dataTransfer.setData("text/plain", draggedTask);
  card.classList.add("dragging");
  dropLanes(draggedTask).forEach(l => document.getElementById("lane-" + l).classList.add("drop-target"));
});
function validWorkDrop(target) {
  const lane = target.closest("[data-lane]");
  return !!lane && dropLanes(draggedTask).includes(lane.dataset.lane);
}
document.addEventListener("dragover", e => {
  if (validWorkDrop(e.target)) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; }
});
document.addEventListener("drop", e => {
  if (!validWorkDrop(e.target)) return;
  e.preventDefault();
  const key = draggedTask, a = S.acts[key], lane = e.target.closest("[data-lane]").dataset.lane;
  endWorkDrag();
  if (key.startsWith(OWN_KEY)) moveOwn(key.slice(OWN_KEY.length), lane); else DO.did(a, byId(a.oid));
});
document.addEventListener("dragend", endWorkDrag);

/* ---------- orders ---------- */
const TABS = {
  issue: ["Cần xử lý", actionable],
  apv: ["Chờ duyệt", asking],
  short: ["Chưa nhận đủ", missingMoney],
  mapping: ["Ghép đơn", o=>actionable(o) && ["ORDER_MAPPING_ERROR","TRANSFER_UNMATCHED"].includes(o.rc)],
  refund: ["Hoàn khách", o => actionable(o) && o.id && actsOf(o).some(activeRefund)],
  wait: ["Đang về", o => o.state === "wait" && !noData(o)],
  ok: ["Hoàn tất", fine], all: ["Tất cả", () => true]
};
/* in Chờ duyệt, the proposal to open is the one waiting for this user */
const leadOf = o => S.tab === "apv" && actsOf(o).find(mine) || lead(o);
/* order search: "-", spaces, letter case and leading zeros do not matter. The order itself comes first, then orders found by another code. */
const squash = s => String(s).toLowerCase().replace(/[^a-z0-9]/g, ""), short0 = s => squash(s).replace(/^([a-z]*)0+(?=\d)/, "$1");
const codesOf = o => [...new Set([...(o.chain || []).map(c => c[1]), ...(window.API_BRIDGE?.findings[o.id]?.evidence_refs || [])].join(" ").match(/\b[A-Z]{2,}-?\d[\w-]*/g))].filter(c => c !== o.id);
/* 0 the order code, 1 part of the order code, 2 another code, 3 other text, -1 no match */
function found(o) {
  const q = S.q.trim().toLowerCase(), a = squash(q), b = short0(q).replace(/^ord(?=\d)/, "");
  if (!q) return {at: 0};
  if (a && short0(o.id).replace(/^ord/, "") === b) return {at: 0};
  if (a && squash(o.id).includes(a)) return {at: 1};
  const ref = a && /\d/.test(a) && codesOf(o).find(c => squash(c).includes(a) || short0(c) === short0(q));
  if (ref) return {at: 2, ref};
  return {at: [o.title || "", o.p, ...(o.chain || []).map(c => c[1]), ...codesOf(o)].join(" ").toLowerCase().includes(q) ? 3 : -1};
}
const REFN = {ORD: "Đơn liên quan", TXN: "Mã giao dịch", PAY: "Mã thanh toán", SHP: "Mã vận đơn", STL: "Mã bảng kê", BNK: "Mã sao kê", JNL: "Mã bút toán", RFD: "Mã hoàn tiền"};
const refLine = o => { const r = S.q.trim() && found(o).ref; return r ? `${REFN[r.slice(0, 3)] || "Mã tham chiếu"}: ${esc(r)}` : ""; };
/* one wrong, missing, extra or swapped character */
function near1(a, b) {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0; while (a[i] && a[i] === b[i]) i++;
  const x = a.slice(i), y = b.slice(i);
  return x.slice(1) === y.slice(1) || x.slice(1) === y || x === y.slice(1) || x[0] === y[1] && x[1] === y[0] && x.slice(2) === y.slice(2);
}
function guesses() {
  const m = squash(S.q).match(/^(?:ord)?(\d{3,6})$/); if (!m) return [];
  const q = m[1].padStart(5, "0"), num = o => o.id.slice(4);
  const same = inShop().filter(o => o.id && num(o) === q); if (same.length) return same; // hidden by a filter
  return inShop().filter(o => o.id && near1(q, num(o))).sort((a, b) => Math.abs(num(a) - q) - Math.abs(num(b) - q)).slice(0, 3);
}
function rowsNow() {
  const at = new Map(inShop().map(o => [o, found(o).at]));
  return inShop().filter(o => TABS[S.tab][1](o) && (!S.ch || o.ch === S.ch) && (!S.p || o.p === S.p) && at.get(o) >= 0)
    .sort((a, b) => at.get(a) - at.get(b) || (S.tab === "apv" && Number(actsOf(b).some(mine)) - Number(actsOf(a).some(mine))) || (a.state === "issue" && b.state === "issue" ? rank(a, b) : a.state === "issue" ? -1 : b.state === "issue" ? 1 : b.id.localeCompare(a.id)));
}
function noRows() {
  const link = t => `<button class="link" data-do="clearOrders">${t}</button>`;
  if (!S.q.trim()) return `<div class="empty"><p>Không có đơn phù hợp với bộ lọc.</p>${link(S.ch || S.p ? "Xóa bộ lọc" : "Xem tất cả đơn")}</div>`;
  const g = guesses();
  return `<div class="nof"><b>Không tìm thấy đơn hàng</b>${g.length ? `<p>Có phải bạn muốn tìm:</p><div class="nofl">${g.map(o => `<button class="row" data-go="${o.id}">${logo(o.p)}<span class="t">${o.drawer ? `Thiếu quỹ ${o.drawer.day.slice(0, 5)}` : o.id}</span><span class="a num">${o.state === "issue" ? diff(o) : f(o.net || 0)}</span><span class="d">${CH[o.ch]} · ${o.p}</span><span class="e">${chip(status(o))}</span></button>`).join("")}</div>` : `<p>Kiểm tra lại mã đơn hoặc bỏ bớt bộ lọc.</p>${link("Xóa bộ lọc")}`}</div>`;
}
function listHtml() {
  const r = rowsNow();
  if (!r.length) return noRows();
  /* one fact per column; Vấn đề and Việc xử lý are left out when no order on this tab has one */
  const issue = o => o.state === "issue" && o.title || "", waits = o => o.state === "wait" && !noData(o);
  const todo = o => S.tab === "apv" ? leadOf(o).name : waits(o) ? o.wallet ? nextOf(o) : `${nextOf(o)}<div class="sub small">Ân hạn đến hết ${o.grace.slice(0, 5)}</div>` : o.state === "issue" ? nextOf(o) : "";
  const hasIssue = r.some(issue), hasTodo = r.some(todo);
  return `<div class="wrap list"><table class="ordt"><thead><tr><th>Mã đơn</th>${hasIssue ? "<th>Vấn đề</th>" : ""}<th>Kênh</th><th>Đối tác</th><th class="num">Phải về</th><th class="num">Đã về</th><th class="num">${S.tab==="refund"?"Đề xuất hoàn":"Chênh lệch"}</th>${hasTodo ? "<th>Việc xử lý</th>" : ""}<th>Trạng thái</th></tr></thead><tbody>
    ${r.map(o => `<tr data-go="${o.id}" ${(o.state === "issue" || S.tab === "apv") && lead(o) ? `data-a="${leadOf(o).id}"` : ""}><td><a href="#/don/${o.id}">${o.drawer ? `Thiếu quỹ ${o.drawer.day.slice(0, 5)}` : o.id}</a>${refLine(o) ? `<div class="sub small">${refLine(o)}</div>` : ""}</td>${hasIssue ? `<td>${issue(o)}</td>` : ""}<td>${CH[o.ch]}</td><td>${o.p}</td><td class="num">${o.net != null || o.got + o.exp ? f(o.net == null ? o.got + o.exp : o.net) : '<span class="sub">Chưa xác định</span>'}</td><td class="num">${cashOrder(o)?"Theo kiểm quỹ":sg(gotNow(o))}</td><td class="num">${o.state === "issue" ? diff(o) : '<span class="sub">0</span>'}</td>${hasTodo ? `<td>${todo(o)}</td>` : ""}<td>${chip(S.tab === "apv" ? ST[leadOf(o).st] : status(o))}</td></tr>`).join("")}</tbody></table></div>
    <div class="cards">${r.map(o => `<button class="row" data-go="${o.id}" ${S.tab === "apv" ? `data-a="${leadOf(o).id}"` : ""}>${logo(o.p)}<span class="t">${o.drawer ? `Thiếu quỹ ${o.drawer.day.slice(0, 5)}` : o.id}</span><span class="a num">${o.state === "issue" ? diff(o) : f(o.net || 0)}</span><span class="d">${refLine(o) || (o.state === "issue" ? (o.title || `${CH[o.ch]} · ${o.p}`) : o.wallet ? nextOf(o) : o.state === "wait" ? `Dự kiến ${o.due.slice(0, 5)} · Ân hạn đến hết ${o.grace.slice(0, 5)}` : `${CH[o.ch]} · ${o.p}`)}</span><span class="e">${chip(S.tab === "apv" ? ST[leadOf(o).st] : status(o))}</span></button>`).join("")}</div>`;
}
function ordersView() {
  const mine = inShop(), all = whole().filter(o => !S.ch || o.ch === S.ch), chs = Object.keys(D.shops[S.shop].ch), uniq = k => [...new Set(mine.map(o => o[k]))];
  const shown = mine.filter(o => TABS[S.tab][1](o) && (!S.ch || o.ch === S.ch)).length, tot = cnt(all.filter(TABS[S.tab][1]));
  return `<div class="hi"><h1>Đơn hàng</h1><span class="sub small">Đơn vị: VND</span></div><section class="card"><div class="tabs" role="tablist">${Object.entries(TABS).filter(([k])=>!["refund","short","mapping"].includes(k)||S.tab===k).map(([k, [t, fn]]) => `<button role="tab" aria-selected="${S.tab === k}" data-tab="${k}">${t}<em>${cnt(all.filter(fn))}</em></button>`).join("")}</div>
    <div class="filters"><input class="in" type="search" data-set="q" placeholder="Mã đơn, vận đơn, giao dịch" aria-label="Tìm đơn" value="${esc(S.q)}">
      <select class="in" data-set="ch" aria-label="Kênh"><option value="">Tất cả kênh</option>${chs.map(c => `<option value="${c}" ${S.ch === c ? "selected" : ""}>${CH[c]}</option>`).join("")}</select>
      <select class="in" data-set="p" aria-label="Đối tác"><option value="">Tất cả đối tác</option>${uniq("p").map(c => `<option ${S.p === c ? "selected" : ""}>${c}</option>`).join("")}</select></div>
    ${tot > shown ? `<p class="demo-n">Demo hiển thị ${shown}/${tot} đơn</p>` : ""}<div id="list">${listHtml()}</div></section>`;
}

/* ---------- one order ---------- */
const layer = (h, tag, cls, body) => `<section class="lay ${cls}"><header><h2>${h}</h2><span class="ltag">${cls === "ai" ? ic("spark", 13, 2) : ""}${tag}</span></header>${body}</section>`;
/* Only where records disagree, and only when asked: Investigator studies the records, Advisor writes this note. It changes no number and no status. */
const AIX = new Map();
function aiLayer(o) {
  if (!window.LIVE?.investigate || !window.API_BRIDGE?.findings[o.id]?.needs_ai) return "";
  if (!S.aiDown) LIVE.savedNote(o.id);
  const x = AIX.get(o.id), box = b => layer("AI xem giúp", "AI gợi ý", "ai", b);
  if (S.aiDown) return box('<p class="sub"><span class="chip">AI tạm ngừng</span> Các phần trên không dùng AI nên vẫn đầy đủ.</p>');
  if (x?.load) return box('<p class="sub">Đang mở…</p>');
  if (x?.wait) return box('<p class="sub adraft" role="status"><span class="spin g"></span>AI đang xem chứng từ, có thể mất hơn 1 phút. Bạn vẫn làm việc khác được.</p>');
  if (!x?.out) return box(`<p class="sub">${x?.err ? "AI chưa xem được đơn này." : "Chứng từ của đơn này chưa khớp nhau."}</p><div class="acts"><button class="btn sm" data-do="investigate" data-k="${o.id}">${ic("spark", 16, 2)}${x?.err ? "Thử lại" : "Nhờ AI xem"}</button></div>`);
  /* two things only: what happened, what to check next. The cause is named only when AI disagrees with the rules above. */
  const r = x.out, other = r.cause !== o.rc && RCN[r.cause] && rcName(o, r.cause);
  return box(`<p>${esc(money_(r.summary))}</p>${other ? `<p><b>AI nghĩ khác:</b> ${esc(other)}</p>` : ""}<p><b>Cần kiểm tra:</b> ${esc(money_(r.next_step))}</p>`);
}
const money_ = t => String(t || "").replace(/(\d{1,3}(?:\.\d{3})+)\s*₫/g, (_, n) => n.replace(/\./g, ",") + " VND");
/* records the numbers come from, then files people add. Demo: added files stay in this browser tab only. */
const DOCN = {ORD: "Đơn hàng", PAY: "Thanh toán", TXN: "Giao dịch cổng", SHP: "Vận đơn", STL: "Bảng kê đối tác", BNK: "Sao kê ngân hàng", JNL: "Bút toán sổ", RFD: "Hoàn tiền", CTR: "Hợp đồng", TKT: "Ghi chú hỗ trợ"};
const FILES = new Map(), FKIND = ["Vận đơn, biên bản giao hàng", "Bảng kê của đối tác", "Sao kê ngân hàng", "Ảnh số dư ví", "Hóa đơn", "Biên nhận giao dịch", "Biên lai máy POS", "Khác"], FTYPE = ["application/pdf", "image/png", "image/jpeg"], FMAX = 10;
/* demo: every order with a problem starts with sample files, filled from its own records so they never contradict the numbers */
const refOf = (o, p) => (window.API_BRIDGE?.findings[o.id]?.evidence_refs || []).find(r => r.startsWith(p + "-"));
function samples(o) {
  if (o.state !== "issue" || !o.id) return [];
  const gmv = window.API_BRIDGE?.findings[o.id]?.gmv_vnd, by = WHO.acc.name, base = [["Mã đơn", o.id], ["Ngày đặt", o.date]], out = [];
  const add = (name, kind, size, rows) => out.push({name: `${name}-${o.id}.pdf`, kind, size, by, mock: rows.filter(r => r[1])});
  add("hoa-don", "Hóa đơn", 118000, [...base, ["Kênh bán", CH[o.ch]], ["Giá trị đơn", gmv ? vnd(gmv) : ""]]);
  if (o.src === "carrier") add("van-don", "Vận đơn, biên bản giao hàng", 236000, [...base, ["Hãng giao hàng", o.p], ["Mã vận đơn", refOf(o, "SHP")], ["Tiền thu hộ", o.calc[0] ? vnd(o.calc[0][1]) : ""]]);
  else if (o.rc === "FALSE_PAYMENT_SUCCESS" && o.ch !== "POS") add("giao-dich", "Biên nhận giao dịch", 87000, [...base, ["Đối tác", o.p], ["Trạng thái ghi trên đơn", "Đã thanh toán"], ["Số tiền", o.exp > 0 ? vnd(o.exp) : ""]]);
  else if (o.rc === "FALSE_PAYMENT_SUCCESS") add("bien-lai-pos", "Biên lai máy POS", 92000, [...base, ["Cổng thanh toán", o.p], ["Trạng thái máy POS báo", "Thành công"], ["Số tiền", o.exp > 0 ? vnd(o.exp) : ""]]);
  else if (o.p && !cashOrder(o)) add("giao-dich", "Biên nhận giao dịch", 87000, [...base, ["Đối tác", o.p], ["Mã giao dịch", refOf(o, "TXN")], ["Hợp đồng", o.ct]]);
  return out;
}
const filesOf = o => { if (!FILES.has(o.id)) FILES.set(o.id, samples(o)); return FILES.get(o.id); };
const fsize = n => n < 1048576 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1).replace(".", ",")} MB`;
/* newest first by default; sorting never changes the stored order, so row buttons keep pointing at the right file */
const FSORT = {new: "Mới thêm trước", kind: "Theo loại", name: "Theo tên tệp"};
const fileRows = o => { const F = filesOf(o).map((x, i) => [x, i]), t = k => (a, b) => a[0][k].localeCompare(b[0][k], "vi", {numeric: true}), nw = (a, b) => (b[0].ts || 0) - (a[0].ts || 0) || a[1] - b[1];
  return F.sort(S.fsort === "kind" ? (a, b) => t("kind")(a, b) || nw(a, b) : S.fsort === "name" ? t("name") : nw); };
const fileRow = (o, x, i) => { const key = `data-k="${o.id}" data-i="${i}"`, img = x.url && x.type !== "application/pdf", see = x.mock ? `type="button" data-do="viewdoc" ${key}` : `href="${x.url}" target="_blank" rel="noopener"`, tag = x.mock ? "button" : "a";
  return `<li><${tag} class="fth${img ? "" : " pdf"}" ${see} tabindex="-1" aria-hidden="true">${img ? `<img src="${x.url}" alt="">` : "PDF"}</${tag}>
    <div>${x.mock ? `<b>${x.kind}<span class="chip">Tệp mẫu</span></b>` : `<select class="fkind" data-fkind ${key} aria-label="Loại chứng từ của ${esc(x.name)}">${FKIND.map(k => `<option ${k === x.kind ? "selected" : ""}>${k}</option>`).join("")}</select>`}
      <span class="sub small">${esc(x.name)}</span><span class="sub small">${fsize(x.size)}${x.mock ? "" : ` · ${esc(x.by)} thêm lúc ${x.at}`}</span></div>
    <${tag} class="btn sm" ${see} aria-label="Xem ${esc(x.name)}">Xem</${tag}><button class="fdel" data-do="detach" ${key} aria-label="Gỡ ${esc(x.name)}" title="Gỡ tệp">${ic("x", 18, 2)}</button></li>`; };
function docsCard(o, finding) {
  const by = new Map(); for (const r of finding.evidence_refs || []) { const n = DOCN[r.split("-")[0]] || "Khác"; by.set(n, [...(by.get(n) || []), r]); }
  const F = fileRows(o), n = (finding.evidence_refs || []).length;
  return `<section class="card evidence" id="chung-tu" data-drop="${o.id}"><details ${folded(o.id + ":docs", false)}><summary><h2>Chứng từ</h2><span class="sub">${F.length ? `${F.length} tệp` : "Chưa có tệp"}</span>${ic("go", 18, 2)}</summary>
    <div class="fbar"><label class="btn sm fadd">${ic("plus", 16, 2.2)}Thêm tệp<input type="file" data-files="${o.id}" multiple accept=".pdf,.png,.jpg,.jpeg" aria-label="Thêm tệp chứng từ"></label>${F.length > 1 ? `<label class="fsort"><span>Sắp xếp</span><select class="in" data-fsort>${Object.entries(FSORT).map(([k, t]) => `<option value="${k}" ${(S.fsort || "new") === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>` : ""}</div>
    <p class="ferr" role="alert">${esc((S.ferr || {})[o.id] || "")}</p>
    ${F.length ? `<ul class="files">${F.map(([x, i]) => fileRow(o, x, i)).join("")}</ul>` : ""}
    <p class="sub small fnote">PDF, PNG, JPG, tối đa ${FMAX} MB. Có thể kéo thả tệp vào khung này. Nhớ che số điện thoại và địa chỉ khách. Bản demo: tệp bạn thêm chỉ giữ đến khi tải lại trang.</p>
    <details class="fsrc" ${folded(o.id + ":src", false)}><summary>${n} bản ghi từ nguồn dữ liệu</summary>${by.size ? kv([...by].map(([k, r]) => [k, r.map(esc).join("<br>")])) : '<p class="sub">Chưa có mã nguồn.</p>'}<p class="sub small">Giá trị đơn ${vnd(finding.gmv_vnd)}. Dùng các mã này để tra trên phần mềm bán hàng và bảng kê.</p></details></details></section>`;
}
/* the file name gives a first guess of the kind; the person can change it on the row */
const guessKind = n => { const t = n.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase().replace(/[^a-z0-9]+/g, " ");
  return FKIND[[/van don|giao hang|bien ban/, /bang ke|doi soat/, /sao ke|ngan hang/, /so du|\bvi\b/, /hoa don|invoice/, /giao dich|bien nhan/, /\bpos\b|bien lai/].findIndex(r => r.test(t))] || "Khác"; };
function addFiles(oid, list) {
  const o = byId(oid), bad = [], had = filesOf(o), add = [], ts = Date.now();
  for (const x of list) {
    if (!FTYPE.includes(x.type)) bad.push(`${x.name}: chỉ nhận PDF, PNG hoặc JPG.`); else if (!x.size) bad.push(`${x.name}: tệp trống.`); else if (x.size > FMAX * 1048576) bad.push(`${x.name}: lớn hơn ${FMAX} MB.`);
    else if ([...had, ...add].some(y => y.name === x.name && y.size === x.size)) bad.push(`${x.name}: đã có trong danh sách.`);
    else add.push({name: x.name, size: x.size, type: x.type, kind: guessKind(x.name), by: WHO[S.role].name, at: now(), ts, url: URL.createObjectURL(x)});
  }
  (S.ferr = S.ferr || {})[oid] = bad.join(" "); FOLD.set(oid + ":docs", true);
  if (add.length) { FILES.set(oid, [...had, ...add]); for (const x of add) say("Đính kèm chứng từ", x.name, oid); toast(add.length > 1 ? `Đã thêm ${add.length} tệp.` : "Đã thêm 1 tệp."); }
  render(true);
}
/* dropping a file beside the box must not make the browser leave the page */
const hasFiles = e => [...(e.dataTransfer?.types || [])].includes("Files") && $("#chung-tu"), dropBox = e => e.target.closest?.("#chung-tu"), dropOn = el => $("#chung-tu")?.classList.toggle("on", !!el);
document.addEventListener("dragover", e => { if (!hasFiles(e)) return; e.preventDefault(); const d = dropBox(e); e.dataTransfer.dropEffect = d ? "copy" : "none"; dropOn(d); });
document.addEventListener("dragleave", e => { if (!e.relatedTarget) dropOn(); });
document.addEventListener("drop", e => { if (!hasFiles(e)) return; e.preventDefault(); dropOn(); const d = dropBox(e); if (d) addFiles(d.dataset.drop, e.dataTransfer.files); });
document.addEventListener("change", e => { const d = e.target.dataset;
  if (d.files) addFiles(d.files, [...e.target.files]);
  else if (d.fsort != null) { S.fsort = e.target.value; render(true); $("[data-fsort]")?.focus(); }
  else if (d.fkind != null) { const x = filesOf(byId(d.k))[+d.i]; if (x) { x.kind = e.target.value; render(true); } } });
const kv = r => `<dl class="kv">${r.map(([k, v, c]) => `<div class="${c || ""}"><dt>${k}</dt><dd class="num${/^-?[\d,]+ VND$/.test(v) ? " one" : ""}">${v}</dd></div>`).join("")}</dl>`;
const chain = o => `<ol class="chain">${o.chain.map(x => x[2] === "miss" && o.state === "issue" && (isShut(o) || (!openAmt(o) && S.rec[o.id])) ? [x[0], "Đã xử lý", "ok", ""] : x).map(x => OWED.includes(o.rc) && S.rec[o.id] && x[2] === "miss" ? [x[0], openAmt(o) ? "Đã nhận một phần" : "Đã nhận", openAmt(o) ? "wait" : "ok", ""] : x).map(x => / chuyển tiền$/.test(x[0]) && x[2] === "miss" && x[1] === "Chưa có" && o.age > 0 ? [x[0], `Trễ hạn ${o.age} ngày`, "miss", x[3]] : x).map(x => x[0] === "Ngân hàng" && x[2] !== "ok" ? [x[0], x[1] === "Chưa có" ? "Chưa có giao dịch" : x[1], "na", x[3]] : x).map(([k, t, s, d]) => `<li class="${s}"><i>${s === "ok" ? ic("ok", 13, 3) : s === "miss" ? ic("x", 13, 3) : ""}</i><div><b>${k}</b>${d ? `<time>${d}</time>` : ""}<span>${t}</span></div></li>`).join("")}</ol>`;
function detail(id) {
  const o = byId(id), back = `<button class="link back" data-do="back">${ic("back", 16, 2.2)} Quay lại</button>`;
  if (!o || o.shop !== S.shop) return `${back}<section class="card"><h1>Không tìm thấy đơn hàng</h1></section>`;
  if (noData(o)) return `${back}<section class="card"><h1>${id}</h1><p>Chưa đối soát. Nguồn dữ liệu đang tắt.</p><div class="acts"><a class="btn" href="#/ket-noi">Mở Kết nối dữ liệu</a></div></section>`;
  const v = openAmt(o), shut = o.state === "issue" && isShut(o), done = o.state === "ok" || shut;
  const paid = shut || (o.state === "issue" && v === 0 && !!S.rec[o.id]); // tiền đã về hoặc đã xử lý xong
  const updatedBalance = o.state === "issue" && OWED.includes(o.rc) && v < o.exp;
  const pend = actsOf(o).find(x => x.rcpt && !END.includes(x.st));
  const [lab, amt, col] = o.state === "ok" ? cashOrder(o) ? ["Tiền mặt đã khớp quỹ", o.net, "pos"] : ["Đã về ngân hàng", o.got, "pos"] : o.state === "wait" ? [o.wallet ? "Đang ở ví, chờ rút" : "Tiền đang về", o.net, "info"] : isShut(o) ? ["Hoàn tất", 0, "pos"] : v === 0 && pend ? ["Cần ghi sổ", pend.amt, ""] : v > 0 ? [gapName(o), v, "neg"] : v < 0 ? ["Thu thừa, sau phí", -v, "warn"] : [o.rc === "TRANSFER_UNMATCHED" || o.rc === "ORDER_MAPPING_ERROR" ? "Cần gắn lại đơn" : "Cần sửa sổ kế toán", o.acts.length ? o.acts[o.acts.length - 1].amt : host(o).acts[0].amt, ""];
  const requested = actsOf(o).find(activeRefund);
  const refundNote = requested ? `<p class="note w"><b>${requested.st==="wait"?"Đang xác minh hoàn tiền":"Đề xuất hoàn khách"} ${vnd(requested.amt)}</b>. Khoản giữ thừa ${vnd(Math.abs(v))} là tiền sau phí. Kiểm tra giao dịch hoàn trước khi thực hiện.</p>` : "";
  const guess = o.rc === "TRANSFER_UNMATCHED" ? '<p class="note w">Gợi ý theo số tiền và thời gian. Kiểm tra trước khi gắn.</p>' : "";
  /* evidence that disagrees: say what to look at, and that the amount counts once */
  const conflict = ["ORDER_MAPPING_ERROR", "TRANSFER_UNMATCHED"].includes(o.rc) && !shut, hamt = ((host(o).acts || [])[0] || {}).amt;
  const check = conflict ? `<p class="note w"><b>Cần kiểm tra.</b> Chứng từ chưa thống nhất. Cần xem: ${o.chain.filter(c => c[2] === "miss" || c[0] === "Ngân hàng").map(c => `${c[0].toLowerCase()} ${c[1].split(" · ")[0]}`).join("; ")}.${hamt ? ` Khoản ${f(hamt)} VND chỉ tính một lần.` : ""}</p>` : "";
  const plain = cashOrder(o) ? "<p>Đã đối chiếu với kiểm quỹ. Khoản này không đi qua ngân hàng.</p>" : "<p>Đơn hàng, sao kê và sổ kế toán đã khớp.</p>";
  const walletNote = o.state === "issue" && !shut && seeWallet(o) ? `<p class="note"><b>Ghi chú.</b> App ngân hàng không đọc được số dư ví, nên ở đây chỉ biết tiền chưa vào ngân hàng.</p>` : "";
  /* three layers, each labelled with where it comes from: records, reconciliation rules, AI. The first two never depend on AI. */
  const q = o.drawer, facts = q ? kv([["Tiền mặt theo máy POS", vnd(q.pos)], ["Kiểm quỹ thực tế", vnd(q.count)], ["Thiếu quỹ", vnd(Math.abs(v)), "sum"]]) : kv([...(o.net != null ? [[o.netName || "Phải nhận sau phí", vnd(o.net)]] : []), [cashOrder(o) ? "Thu tại quầy" : "Đã về ngân hàng", cashOrder(o) ? "Theo kiểm quỹ" : vnd(gotNow(o))],
    ...(updatedBalance ? [["Thiếu ban đầu", vnd(o.exp)]] : []), ...(o.state === "issue" && v ? [[v > 0 ? "Chưa nhận" : "Đang giữ thừa", vnd(Math.abs(v)), "sum"]] : []), ...(o.due ? [["Hạn đối tác trả", o.age > 0 && v > 0 ? `${o.due}, quá ${o.age} ngày` : o.due]] : [])]);
  const why = o.state === "ok" ? plain : layer("Số liệu", "Từ chứng từ", "", `${facts}<details class="calcx" ${folded(id + ":why", false)}><summary>Cách tính</summary>${o.calc.length ? kv(o.calc.map(([k, n], i) => [k, vnd(n), i === o.calc.length - 1 ? "sum" : ""])) : ""}${o.notes ? `<ul class="notes">${o.notes.map(t => `<li>${t}</li>`).join("")}</ul>` : `<p>${paid ? "<b>Lúc đối soát:</b> " : ""}${o.why}</p>`}</details>`)
    + layer("Nguyên nhân", paid ? "Lúc đối soát" : "Theo quy tắc đối soát", "", `${rcLine(o)}${check}`)
    + layer("Việc nên làm", "Theo quy tắc đối soát", "", `<p>${paid ? (pend ? "Tiền đã xử lý xong, còn việc ghi sổ." : "Đã xử lý xong, không cần làm thêm.") : o.todo}</p>${walletNote}${refundNote}${guess}`)
    + (shut ? "" : aiLayer(o));
  const amountLabel = updatedBalance && v > 0 ? "Còn phải thu" : lab;
  const top = `<section class="card case"><div class="ct">${logo(o.p)}<div><h1>${q ? `Thiếu quỹ ngày ${q.day}` : o.id}${conflict ? ' <span class="chip o">Cần kiểm tra</span>' : ""}</h1><p class="sub">${q ? `Chưa xác định đơn · ${CH[o.ch]} · mã tra cứu ${o.id}` : `${o.title || "Đã nhận đủ"} · ${CH[o.ch]} · đặt ${o.date}`}</p></div><div class="amt ${col}"><span>${amountLabel}</span><b class="num">${vnd(amt)}</b></div></div><div class="why">${why}</div></section>`;
  const finding = window.API_BRIDGE?.findings[id];
  const proof = finding && finding.merchant_id===S.shop ? docsCard(o, finding) : "";
  if (o.state === "ok") return `${back}${top}${proof}`;
  const calc = q ? `<section class="card"><h2>Đối chiếu quỹ</h2>${chain(o)}</section>` : `<section class="card"><h2>Lịch sử đơn hàng</h2>${chain(o)}</section>
    <section class="card cols">${o.calc.length ? `<div><h2>Số tiền</h2>${kv([...o.calc.map(([k, n], i) => [k, vnd(n), i === o.calc.length - 1 ? "sum" : ""]), [cashOrder(o)?"Thu tại quầy":"Đã về ngân hàng", cashOrder(o)?"Theo kiểm quỹ":vnd(gotNow(o))]])}</div>` : `<div><h2>Số tiền</h2><p class="sub">Không phát sinh phí.</p></div>`}
      <div><h2>Hạn thanh toán</h2>${o.dates.length ? kv(datesOf(o)) + (o.terms ? `<p class="sub small terms">${o.terms}</p>` : "") : '<p class="sub">Không có hạn thanh toán.</p>'}</div></section>`;
  const A = actsOf(o), side = o.state === "wait" && o.wallet ? `<section class="card"><h2>Tiền đang ở ví</h2><p>${o.p} đã ghi nhận trả tiền, ngân hàng chưa nhận. Rút từ ví về ngân hàng, không cần liên hệ ${o.p}.</p></section>${askBox(o)}` : o.state === "wait" ? `<section class="card"><h2>Tiền đang về</h2>${kv([["Dự kiến tiền về", o.due], ["Ân hạn", `Đến hết ${o.grace}`], ["Rủi ro", "0 VND"], ["Kiểm tra lại", o.review]])}<p class="sub small">Chưa quá hạn, không cần liên hệ ${o.p}.</p></section>${askBox(o)}`
    : `${taskPanel(A, o.same ? `<p class="note">Xử lý chung với đơn <a class="link" href="#/don/${o.same}">${o.same}</a>.</p>` : "")}${askBox(o)}`;
  return `${back}<div class="cg"><div class="g1">${top}</div><div class="g2">${side}</div><div class="g3">${proof}${calc}${feeCard(o)}</div></div>`;
}

/* due dates: expected date, then the grace period */
const datesOf = o => o.dates.flatMap(([label, value]) => {
  if (label === "Trễ hạn") return [[label, value, "sum"]];
  if (label !== "Hạn thanh toán") return [[label, value]];
  const rows = [[o.state === "wait" ? "Dự kiến tiền về" : label, value]];
  if (o.grace) rows.push(["Ân hạn", `Đến hết ${o.grace}`]);
  return rows;
});
/* fee by contract, fee the partner deducted, fee booked (account 642) */
function feeCard(o) {
  if (!o.fee3 || !o.calc.length) return "";
  const [c, d, b] = o.fee3, off = d != null && d !== c, bad = b !== c;
  const msg = off ? `${o.p} đã trừ ${f(d)} VND, ${d > c ? "nhiều" : "ít"} hơn hợp đồng ${f(Math.abs(d - c))} VND${o.rc === "DUPLICATE_CAPTURE" ? " (do tính phí 2 lần cho cùng một giao dịch)" : ""}.` : bad ? `Kế toán đang ghi nhận phí ${f(b)} VND, lệch hợp đồng ${f(Math.abs(b - c))} VND.` : d == null ? `Phí kế toán ghi nhận đúng hợp đồng. ${o.p} chưa trả tiền nên chưa biết họ trừ bao nhiêu, hãy so lại khi tiền về.` : `Phí ${o.p} trừ khớp với hợp đồng.`;
  return `<section class="card"><h2>Kiểm tra phí</h2>${kv([["Phí theo hợp đồng", vnd(c)], [`${o.p} thực trừ`, d == null ? '<span class="sub">Chưa có (chưa trả tiền)</span>' : `<span class="${off ? "warn" : ""}">${vnd(d)}</span>`], ["Kế toán đã ghi nhận", `<span class="${bad ? "warn" : ""}">${vnd(b)}</span>`]])}<p class="note${off || bad ? " w" : ""}">${msg}</p></section>`;
}
/* Ask AI: answers come from this order's records only; 5 questions per order per day */
const TURNS = 5;
const QS = o => [[openAmt(o) > 0 ? "Vì sao thiếu tiền?" : openAmt(o) < 0 ? "Vì sao thừa tiền?" : o.state === "wait" ? "Khi nào tiền về?" : "Vì sao cần xử lý?", o.state === "wait" ? "due" : "why"], ["Cần xem chứng từ nào?", "docs"], ["Ai duyệt?", "who"]];
function reply(o, k) {
  if (k === "why") return `${o.why}${o.calc.length ? " " + o.calc.map(([a, n]) => `${a}: ${vnd(n)}`).join(". ") + "." : ""}`;
  if (k === "docs") { const m = o.chain.filter(c => c[2] === "miss"); return `Chứng từ của đơn: ${o.chain.map(c => `${c[0]} ${c[1]}`).join("; ")}.${m.length ? ` Cần xem kỹ: ${m.map(c => c[0].toLowerCase()).join(", ")}.` : ""}`; }
  if (k === "who") return actsOf(o).length ? actsOf(o).map(a => { const r = rule(a); return `${a.name}: ${r.two ? free() ? "cần chủ shop và kế toán, ai duyệt trước cũng được" : "kế toán duyệt trước, chủ shop duyệt sau" : free() ? "kế toán hoặc chủ shop duyệt" : "kế toán duyệt"} (${r.why}).`; }).join(" ") : "Đơn chưa có việc cần duyệt.";
  if (k === "due") return o.dates.length ? datesOf(o).map(([a, v]) => `${a}: ${v}`).join(". ") + (o.state === "wait" ? ". Rủi ro hiện tại: 0 VND." : ".") : "Đơn không có hạn thanh toán.";
  if (k === "fee") { const [c, d, b] = o.fee3; return `Phí theo hợp đồng ${f(c)} VND. ${d == null ? `${o.p} chưa trả tiền nên chưa trừ phí.` : `${o.p} đã trừ ${f(d)} VND.`} Sổ kế toán ghi ${f(b)} VND.`; }
  return "Chỉ hỗ trợ câu hỏi về đơn này.";
}
const topic = (o, q) => { const s = q.toLowerCase(); return /phí/.test(s) && o.fee3 && o.calc.length ? "fee" : /chứng từ|giấy tờ|bằng chứng|hóa đơn/.test(s) ? "docs" : /duyệt/.test(s) ? "who" : /hạn|khi nào|bao giờ|ngày/.test(s) ? "due" : /thiếu|thừa|vì sao|tại sao|lý do/.test(s) ? "why" : ""; };
function askBox(o) {
  if (S.aiDown) return `<section class="card"><h2>Hỏi AI</h2><p class="aid"><span class="chip">AI tạm ngừng</span></p><div class="acts"><button class="btn sm" data-do="ai">Thử lại</button></div></section>`;
  const c = S.chat[o.id] || [], left = TURNS - c.length;
  return `<section class="card chat"><header><h2>Hỏi AI</h2><span class="sub small">Còn ${left}/${TURNS} lượt hôm nay</span></header>
    ${c.length ? `<ol class="thread">${c.map(x => `<li class="q">${esc(x.q)}</li><li class="a"><span class="sub small">Trợ lý AI</span><p>${esc(x.a)}</p></li>`).join("")}</ol>` : ''}
    ${left > 0 ? `<div class="asks">${QS(o).map(([q, k]) => `<button class="pill" data-ask="${k}">${q}</button>`).join("")}</div><form class="askf" data-oid="${o.id}"><input class="in" name="q" maxlength="200" placeholder="Nhập câu hỏi" aria-label="Câu hỏi" autocomplete="off"><button class="btn sm p">Gửi</button></form>`
      : `<p class="note">Đã dùng hết ${TURNS} lượt hỏi hôm nay. Mở lại lúc 00:00 ngày mai.</p><div class="acts"><button class="btn sm" data-do="sales">Liên hệ kinh doanh</button></div>`}</section>`;
}
const askAI = (o, q, k) => { (S.chat[o.id] = S.chat[o.id] || []).push({q, a: reply(o, k)}); render(true); };

/* chart tooltip: one floating box, fed by data-tip on hover or focus */
function tipAt(el, x, y) { let b = $("#ctip"); if (!b) { b = document.createElement("div"); b.id = "ctip"; b.className = "ctip"; b.setAttribute("role", "tooltip"); document.body.appendChild(b); }
  b.innerHTML = el.dataset.tip; b.hidden = false; const w = b.offsetWidth, h = b.offsetHeight; b.style.left = Math.min(innerWidth - w - 8, x + 14) + "px"; b.style.top = (y + h + 16 > innerHeight ? y - h - 12 : y + 14) + "px"; }
const tipOff = () => { const b = $("#ctip"); if (b) b.hidden = true; };
document.addEventListener("mousemove", e => { const el = e.target.closest && e.target.closest("[data-tip]"); el ? tipAt(el, e.clientX, e.clientY) : tipOff(); });
document.addEventListener("focusin", e => { const el = e.target.closest && e.target.closest("[data-tip]"); if (el) { const r = el.getBoundingClientRect(); tipAt(el, r.left + r.width / 2, r.bottom - 8); } else tipOff(); });
document.addEventListener("touchstart", e => { const el = e.target.closest && e.target.closest("[data-tip]"); if (el) { const r = el.getBoundingClientRect(); tipAt(el, r.left + 20, r.bottom - 8); } else tipOff(); }, {passive: true});
window.addEventListener("scroll", tipOff, {passive: true});

/* shop-wide assistant: answers from this shop's data only; reads, never approves or sends */
const BOTQ = [["Việc cần xử lý", "todo"], ["Tiền chưa nhận đủ", "short"], ["Phí theo kênh", "fee"], ["Tiền sắp về", "due"]];
const oLink = o => `<a href="#/don/${o.id}" data-go="${o.id}">${o.id}</a>`;
function botSay(k, txt) {
  const id = (txt.match(/ORD-\d{5}/i) || [""])[0].toUpperCase(), o = id && byId(id);
  if (id) return o && o.shop === S.shop ? `${oLink(o)}: ${esc(o.title || "Đã nhận đủ")}. ${esc(o.why || "")}` : `Không tìm thấy đơn ${esc(id)} trong ${esc(D.shops[S.shop].name)}.`;
  if (k === "todo") { const A = shopActs().filter(mine), L = live();
    return `${cnt(L)} đơn cần xử lý${A.length ? `, ${A.length} việc chờ bạn duyệt` : ""}.${A.length ? "<ul>" + A.slice(0, 3).map(a => `<li>${esc(a.name)}: ${f(a.amt)} VND · ${oLink(byId(a.oid))}</li>`).join("") + "</ul>" : ""} <a href="#/viec">Xem tất cả</a>`; }
  if (k === "short") { const L = live(), sh = L.filter(o => openAmt(o) > 0), tot = sh.reduce((t, o) => t + openAmt(o), 0), top = sh.filter(o => o.id).sort((a, b) => openAmt(b) - openAmt(a)).slice(0, 3);
    return `Chưa nhận đủ ${vnd(tot)} ở ${cnt(sh)} đơn, trong đó ${vnd(sumOf(sh.filter(lateOnly), openAmt))} là quá hạn chưa về ngân hàng, chưa kết luận mất.${top.length ? "<ul>" + top.map(o => `<li>${oLink(o)} · ${esc(o.title)}: ${f(openAmt(o))} VND</li>`).join("") + "</ul>" : ""}`; }
  if (k === "fee") { const R = Object.entries(D.shops[S.shop].ch).sort((a, b) => b[1].fee - a[1].fee);
    return `Phí theo kênh: ${R.map(([c, m]) => `${CH[c]} ${pct(m.fee)}`).join(", ")}. Cao nhất là ${CH[R[0][0]]}. <a href="#/kenh">Xem chi tiết</a>`; }
  if (k === "due") { const W = whole().filter(o => o.state === "wait" && !noData(o)), d = W.filter(o => o.id);
    return `${cnt(W)} đơn đang về, chưa đến hạn.${d.length ? "<ul>" + d.map(o => `<li>${oLink(o)}: dự kiến ${o.due}, ân hạn đến hết ${o.grace}</li>`).join("") + "</ul>" : ""}`; }
  return "Bạn có thể hỏi về việc cần xử lý, tiền chưa nhận đủ, phí theo kênh, tiền sắp về, hoặc nhập mã đơn (VD: ORD-00047).";
}
const botTopic = q => /ORD-\d/i.test(q) ? "ord" : /thiếu|nợ|chưa thu|mất/i.test(q) ? "short" : /phí|kênh/i.test(q) ? "fee" : /về|hạn|khi nào|bao giờ/i.test(q) ? "due" : /duyệt|việc|xử lý|làm gì/i.test(q) ? "todo" : "";
function botPanel() {
  let el = $("#bot"); if (!el) { el = document.createElement("div"); el.id = "bot"; document.body.appendChild(el); }
  const can = S.ready && route()[0] !== "bat-dau" && S.role !== "rm"; el.hidden = !can; if (!can) return;
  const c = (S.botc[S.shop] = S.botc[S.shop] || []);
  const launcher = `<button class="botl" data-do="bot" aria-expanded="${!!S.bot}" aria-label="${S.bot ? "Thu nhỏ trợ lý" : "Mở trợ lý AI"}">${ic("spark", 24, 1.8)}</button>`;
  if (!S.bot) { el.className = "botw"; el.innerHTML = launcher; return; }
  el.className = "botw on";
  el.innerHTML = `<section class="botc" aria-label="Trợ lý AI"><header><span class="bav">${ic("spark", 18, 1.9)}</span><div><b>Trợ lý AI</b><span>${S.aiDown ? "Tạm ngừng" : `Dữ liệu đến ${D.cutoff}`}</span></div><button class="bx" data-do="bot" aria-label="Thu nhỏ">${ic("x", 16, 2.2)}</button></header>
    <div class="botb">${S.aiDown ? `<p class="bsys">Trợ lý tạm ngừng. Vui lòng thử lại sau.</p><div class="bq"><button class="pill" data-do="ai">Thử lại</button></div>`
      : `<div class="bm a">Xin chào, bạn cần hỗ trợ gì?</div>${c.map(x => `<div class="bm q">${x.q}</div><div class="bm a">${x.a}</div>`).join("")}
      <div class="bq">${BOTQ.map(([q, k]) => `<button class="pill" data-bq="${k}">${q}</button>`).join("")}</div>`}</div>
    ${S.aiDown ? "" : `<form class="botf"><input name="q" maxlength="200" placeholder="Nhập tin nhắn" aria-label="Tin nhắn" autocomplete="off"><button aria-label="Gửi" disabled>${ic("send", 18, 2.2)}</button></form>`}</section>${launcher}`;
  const b = $(".botb", el); b.scrollTop = b.scrollHeight;
  el.querySelectorAll("[data-bq]").forEach(x => x.onclick = () => { c.push({q: x.textContent, a: botSay(x.dataset.bq, "")}); botPanel(); });
  const fm = $(".botf", el); if (fm) { const bt = $("button", fm); fm.elements.q.oninput = () => bt.disabled = !fm.elements.q.value.trim(); }
  if (fm) fm.onsubmit = e => { e.preventDefault(); const q = fm.elements.q.value.trim(); if (!q) return; c.push({q: esc(q), a: botSay(botTopic(q), q)}); botPanel(); $(".botf input", el).focus(); };
}

/* action card */
const toWho = a => a.to === "Cửa hàng" ? "ca thu ngân" : a.to === "Khách hàng" ? "khách" : a.to;
/* who a drafted message goes to, taken from the profiles the shop allowed */
const RCPT = (a, o) => a.kind === "refund" || a.to === "Khách hàng" ? [`Khách hàng đơn ${o.id}`, "Số điện thoại đã lưu (đã ẩn)", "Phần mềm bán hàng"] : a.to === "Cửa hàng" ? ["Ca thu ngân", "Nhóm Zalo cửa hàng", "Hồ sơ cửa hàng"] : [`${a.to}, bộ phận đối soát`, `Kênh hỗ trợ người bán theo hợp đồng ${o.ct}`, "Hồ sơ đối tác"];
const VERB = a => a.rcpt ? "ghi sổ" : a.kind === "claim" ? (a.to === "Cửa hàng" ? "kiểm tra" : `gửi yêu cầu cho ${a.to}`) : a.kind === "refund" ? "hoàn tiền" : a.kind === "link" ? "gắn lại đơn" : "sửa sổ kế toán";
/* one progress model for every task: 0 Tạo việc, 1 Thực hiện, 3 Hoàn thành. Waiting for a partner is still "Thực hiện". */
const stepOf = a => ({p1: 0, p2: 0, back: 0, ok: 1, track: 1, part: 1, no: 1, wait: 1, closed: 3, cancel: 3, rej: -1})[a.st];


/* contact channel for the message: options by recipient; the first is Trợ lý AI's pick */
const CHANS = (a, o) => a.kind === "refund" || a.to === "Khách hàng" ? [["Tin nhắn SMS", "số điện thoại khách đã lưu, đã ẩn"], ["Zalo", "nếu khách đã nhắn shop qua Zalo"], ["Email", "nếu khách để lại email"]]
  : a.to === "Cửa hàng" ? [["Nhóm Zalo cửa hàng", "ca thu ngân đọc trong ngày"], ["Gọi điện", "khi cần trả lời ngay"]]
  : [["Email bộ phận đối soát", `có văn bản làm bằng chứng, đúng kênh trong hợp đồng ${o.ct}`], ["Cổng hỗ trợ người bán", "có mã yêu cầu để theo dõi"], ["Zalo nhân viên phụ trách", "nhanh nhưng phụ thuộc một người, khó làm bằng chứng"], ["Điện thoại", "không để lại bằng chứng, chỉ dùng để nhắc"]];
const chanOf = (a, o) => a.chan || CHANS(a, o)[0][0];
/* The message is its own step after the task exists. A sample built from the reconciliation numbers is there at once; AI rewrites it only for partners, and only on request. */
const hasMsg = a => a.kind === "claim" || a.kind === "refund", byAI = a => a.kind === "claim" && !["Khách hàng", "Cửa hàng"].includes(a.to);
const sample = (a, o) => a.tpl || (byAI(a) ? `Kính gửi ${a.to || "Quý đối tác"},\n\nĐề nghị kiểm tra đơn ${o.id}, số tiền ${f(a.amt)} VND, và phản hồi cho cửa hàng.\n\nXin cảm ơn.`
  : a.kind === "refund" ? `Shop chào anh/chị, shop đã hoàn ${f(a.amt)} VND cho đơn ${o.id}${o.p ? ` qua ${o.p}` : ""}. Thời gian tiền về tài khoản tùy theo ngân hàng của anh/chị. Shop xin lỗi vì sự bất tiện.`
  : a.to === "Cửa hàng" ? `Nhờ ca thu ngân kiểm tra lại đơn ${o.id} ngày ${o.date}, lệch ${f(a.amt)} VND. Tìm biên lai và số tiền đã thu, rồi báo lại kế toán.`
  : `Shop chào anh/chị, đơn ${o.id} còn thiếu ${f(a.amt)} VND. Anh/chị vui lòng thanh toán phần còn lại giúp shop. Shop cảm ơn anh/chị.`);
/* what the box shows: the saved or edited text, else the sample. a.own: the user emptied or changed the box, so leave it alone. */
const msgOf = (a, o) => a.msg || (a.own ? "" : sample(a, o));
function msgStep(a, o, k) {
  const ch = chanOf(a, o), ai = byAI(a) && a.to && window.LIVE, msg = msgOf(a, o), wait = window.LIVE?.drafting?.has(k);
  return `<section class="msgs"><h4>Tin nhắn gửi ${toWho(a)}</h4><p class="sub small">Gửi tới: <b>${RCPT(a, o)[0]}</b>. Bạn tự gửi, ứng dụng không gửi thay.</p>
    <label class="fld">Kênh gửi<select class="in" data-chan="${k}">${CHANS(a, o).map(([c]) => `<option ${c === ch ? "selected" : ""}>${c}</option>`).join("")}</select></label>
    <label class="fld">Nội dung<textarea class="in" data-msg="${k}" rows="7" maxlength="2000" placeholder="Tự viết tin nhắn, hoặc bấm Dùng lại tin mẫu.">${esc(msg)}</textarea></label>
    <div class="acts">${ai && !S.aiDown && !wait ? `<button class="btn sm" data-act="draft" data-k="${k}">${ic("spark", 16, 2)}Nhờ AI viết lại</button>` : ""}${msg !== sample(a, o) && !wait ? `<button class="btn sm ln" data-act="sample" data-k="${k}">Dùng lại tin mẫu</button>` : ""}<button class="link copy" data-act="copy" data-k="${k}">${ic("copy", 15, 2)} Sao chép nội dung</button></div>
    ${filesOf(o).length ? `<p class="sub small">Nhớ gửi kèm: ${filesOf(o).map(x => esc(x.name)).join(", ")}.</p>` : ""}
    ${wait ? '<p class="sub small adraft" role="status"><span class="spin g"></span>AI đang viết lại, tối đa khoảng 30 giây. Bạn vẫn sửa và gửi tin này được.</p>' : ai && S.aiDown ? '<p class="sub small"><span class="chip">AI tạm ngừng</span> Bạn vẫn dùng được tin này.</p>' : a.msg || a.own ? "" : '<p class="sub small">Tin mẫu từ số liệu đối soát. Đọc lại trước khi gửi.</p>'}</section>`;
}
/* task fields: the system fills in suggested values by rule, without AI; whoever creates the task can change them */
const DAYS = {refund: 1, claim: 3, link: 1, book: 2, loss: 2};
const isoOf = s => s.split("/").reverse().join("-");
const plusDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const asgOf = a => a.asg || "acc", dueOf = a => a.due || plusDays(isoOf(D.cutoff), DAYS[a.kind] || 2);
function taskFields(a, k, edit, mf = "") {
  const sug = !a.asg && !a.due, who = asgOf(a), due = dueOf(a);
  if (!edit) return mf ? `<dl class="tf">${mf}</dl>` : "";
  return `<div class="tf edit">${sug ? '<p class="aih">Hệ thống điền sẵn, sửa được</p>' : ""}
    <label class="fld">Tên việc<input class="in" data-tname="${k}" value="${esc(a.tname || a.name)}"></label>
    <label class="fld">Người thực hiện<select class="in" data-asg="${k}">${["acc", "own"].map(p => `<option value="${p}" ${p === who ? "selected" : ""}>${WHO[p].title} ${WHO[p].name}</option>`).join("")}</select></label>
    <label class="fld">Hạn hoàn thành<input class="in" type="date" data-due="${k}" value="${due}"></label></div>`;
}
/* what the viewer opened or closed, kept across renders; anything untouched follows its default */
const FOLD = new Map();
document.addEventListener("click", e => { const d = e.target.closest("summary")?.parentElement; if (d?.dataset.fold) FOLD.set(d.dataset.fold, !d.open); });
/* a card you just acted on stays open, even when the task moves to another group */
document.addEventListener("click", e => { const d = e.target.closest("[data-act]")?.closest(".ptask"); if (d) FOLD.set(d.dataset.fold, true); });
const folded = (k, dflt) => `data-fold="${k}" ${FOLD.has(k) ? (FOLD.get(k) ? "open" : "") : dflt ? "open" : ""}`;
/* tasks of one order, grouped by who has to move next; one card per task */
const needsMe = a => mine(a) || (a.st === "ok" && asgOf(a) === S.role) || (a.st === "no" && S.role === "acc");
function taskPanel(A, note = "") {
  const G = [["Cần bạn làm", A.filter(needsMe), "user", "duyet"], ["Đang chờ", A.filter(a => !needsMe(a) && !END.includes(a.st)), "clock", "cho"], ["Đã xong", A.filter(a => !needsMe(a) && END.includes(a.st)), "mark", "xong"]].filter(g => g[1].length);
  return `<section class="tasks" aria-label="Việc cần làm">${A.length ? `<h2>${ic("todo", 20, 2)}Việc cần làm<span>${A.filter(a => END.includes(a.st)).length}/${A.length} đã xong</span></h2>` : ""}${note}${G.map(([t, l, i, c]) => `<div class="tlane" data-lane="${c}"><h3 class="tgh"><i class="lane-icon">${ic(i, 16, 2)}</i>${t}<span class="lane-count">${l.length}</span></h3>${l.map(a => prop(a)).join("")}</div>`).join("")}</section>`;
}
function prop(a) {
  const o = byId(a.oid), r = rule(a), k = a.oid + a.id, acc = S.role === "acc", own = S.role === "own", sign = canSign(a), B = (d, t, c = "") => `<button class="btn sm ${c}" data-act="${d}" data-k="${k}">${t}</button>`;
  let b = "", sim = "";
  const doer = asgOf(a), mineToDo = a.st === "ok" && (S.role === doer || own), edit = sign && a.st !== "back";
  const sent = !a.msg || mineToDo || edit ? "" : `<div><dt>Kênh gửi</dt><dd>${chanOf(a, o)}</dd></div><div class="full"><dt>Tin nhắn gửi ${toWho(a)}</dt><dd class="msgro">${esc(a.msg).replace(/\n+/g, "<br>")}</dd></div>`;
  const askNo = `${own && a.st !== "back" ? B("ask", "Hỏi lại", "ln") : ""}${B("no", "Bỏ", "ln")}`;
  if (a.st === "p1" && sign) b = `<div class="acts">${B("yes", r.two ? `Tạo việc, gửi ${own ? "kế toán" : "chủ shop"}` : "Tạo việc", "p")}${askNo}</div>`;
  else if (a.st === "p1" && own && a.mk !== "own") b = `<div class="acts">${askNo}</div>`;
  else if (a.st === "p2" && sign) b = `<div class="acts">${B("yes", "Đồng ý tạo việc", "p")}${askNo}</div>`;
  else if (a.st === "back" && own && sign) b = `<div class="acts">${B("yes", r.two ? "Tạo việc, gửi kế toán" : "Tạo việc")}${askNo}</div>`;
  else if (a.st === "back" && acc) b = `<label class="fld">Nội dung bổ sung<textarea class="in" data-ans="${k}" rows="6">${esc(S.aiDown ? "" : answer(o))}</textarea></label><p class="sub small">${S.aiDown ? "Nhập nội dung." : "Kiểm tra trước khi gửi."}</p><div class="acts">${B("reply", r.two ? "Trả lời, gửi chủ shop đồng ý" : "Trả lời và tạo việc", "p")}</div>`;
  else if (mineToDo && atWallet(a)) b = `<ol class="steps small"><li>Mở ví ${o.p}, tìm khoản ${f(a.amt)} VND của đơn ${o.id}.</li><li>Có tiền: rút về ngân hàng rồi bấm Đã rút tiền.</li></ol><div class="acts">${B("drawn", "Đã rút tiền", "p")}</div>
    <details class="pmore" ${folded(k + ":w")}><summary>Ví chưa có tiền? Liên hệ ${o.p}</summary>${msgStep(a, o, k)}<div class="acts">${B("asked", "Đã gửi tin")}</div></details>`;
  else if (mineToDo) b = (hasMsg(a) ? msgStep(a, o, k) : "") + (a.kind === "claim" ? `<p class="small">Gửi tin cho ${toWho(a)}, sau đó bấm Hoàn thành việc và nhập mã yêu cầu.</p>` : a.kind === "refund" ? `<p class="small">Hoàn ${f(a.amt)} VND trên trang quản lý ${o.p}, báo cho khách, sau đó nhập mã hoàn tiền.</p>` : `<p class="small">${a.entry ? "Ứng dụng không ghi sổ. Kế toán kiểm tra gợi ý, tự ghi vào phần mềm kế toán" : `Thực hiện trên ${a.kind === "link" ? "phần mềm bán hàng" : "sổ kế toán"}`}, sau đó nhập số chứng từ.</p>`) + `<div class="acts">${B("did", "Hoàn thành việc", "p")}</div>`;
  else if (["no", "part"].includes(a.st) && (acc || own) && !S.acts[a.oid + "L1"]) b = `<div class="acts">${B("loss", `Ghi lỗ ${vnd(openAmt(o))}`)}</div><p class="sub small">Áp dụng khi không thể thu hồi.</p>`;
  if (a.st === "track" || a.st === "part") sim = a.to === "Cửa hàng" ? B("full", "Đã tìm ra", "ln") + B("deny", "Không tìm ra", "ln") : B("full", atWallet(a) ? "Tiền đã về ngân hàng" : "Trả đủ", "ln") + (a.st === "track" ? B("half", "Trả một phần", "ln") + B("deny", "Từ chối", "ln") : "") + B("mute", "Không phản hồi", "ln");
  if (a.st === "wait") sim = B("full", `${o.p} xác nhận đã hoàn`, "ln");
  const up = ["chủ shop", "cán bộ VPBank", "bộ phận hỗ trợ của " + a.to];
  /* reading order: status and task, labelled facts, details on demand, then the one thing the viewer has to do */
  const cur = stOf(a), live = !END.includes(a.st);
  const both = r.two && stepOf(a) === 0, late = live && lateTask(a);
  const fi = (i, t) => `${ic(i, 16)}${t}`;
  const facts = a.st === "rej" ? [[fi("user", "Người bỏ"), WHO[a.rejBy || "acc"].name], [fi("msg", "Lý do"), esc(a.why2 || "")]] : [[fi("user", "Người làm"), `${WHO[doer].name} (${WHO[doer].title.toLowerCase()})`],
    ...(a.ref ? [[fi("hash", atWallet(a) ? "Mã giao dịch" : a.kind === "claim" ? "Mã yêu cầu" : "Mã chứng từ"), esc(a.ref)], ...(a.sent !== a.amt ? [[fi("cash", "Số tiền đã gửi"), vnd(a.sent)]] : [])] : []), ...(a.ref && a.rem && live ? [[fi("bell", "Nhắc lại"), a.rem]] : [])];
  const signed = WHO[a.by[0]]?.name, todo = sign && a.st === "p1" ? `Kiểm tra rồi tạo việc.${r.two ? ` ${own ? "Kế toán" : "Chủ shop"} sẽ đồng ý sau.` : ""}` : sign && a.st === "p2" ? `${signed ? `${signed} đã đồng ý, còn chờ bạn.` : "Còn chờ bạn đồng ý."}`
    : a.st === "back" ? (own && sign ? "Chờ kế toán trả lời. Bạn vẫn có thể tạo việc ngay." : acc ? "Trả lời câu hỏi của chủ shop." : "") : a.st === "no" && a.to !== "Cửa hàng" && b ? "Bổ sung chứng từ hoặc ghi lỗ." : "";
  const more = [a.note ? ["Nguồn", a.note] : 0, both ? ["Cần 2 người đồng ý", `${r.why.startsWith("trên") ? `Khoản này ${r.why}` : r.why[0].toUpperCase() + r.why.slice(1)} nên cần thêm một người kiểm tra lại, để tránh nhầm.${free() && (!a.mk || a.kind === "loss") ? " Chủ shop hay kế toán đồng ý trước đều được." : ""}`] : 0, a.esc && live ? ["Đã báo", up.slice(0, a.esc).join(", ")] : 0].filter(Boolean);
  const open_t = a.entry ? `Xem gợi ý bút toán${edit ? ", sửa việc" : ""}` : edit ? "Xem và sửa chi tiết" : sent ? `Xem tin gửi ${toWho(a)}` : "Xem chi tiết";
  const body = a.st === "rej" ? "" : `${more.length ? kv(more) : ""}${entry(a)}${taskFields(a, k, edit, sent)}`;
  return `<article class="prop card" id="act-${a.id}"><details class="ptask" ${folded(k + ":t", needsMe(a) || route()[2] === a.id)}><summary>${sparkle(a)}<span class="ph"><h3>${esc(a.tname || a.name)}</h3><b class="num">${f(a.amt)} <small>VND</small></b></span>
      <span class="pmeta">${live ? `<span class="${late ? "late" : ""}">${ic("cal", 14, 2)}${late ? "Trễ hạn" : `Hạn ${dmy(dueOf(a))}`}</span>` : ""}<span>${cur[0]}</span>${pic(a)}</span></summary>
    ${kv(facts)}
    ${a.st === "cancel" ? '<p class="sub small">Tiền đã về trước khi gửi. Yêu cầu đã tự hủy.</p>' : ""}
    ${body ? `<details class="pmore" ${folded(k)}><summary>${open_t}</summary>${body}</details>` : ""}
    ${a.ques ? `<div class="qa"><p><b>Chủ shop:</b> ${esc(a.ques)}</p>${a.ans ? `<p><b>Kế toán:</b> ${esc(a.ans).replace(/\n+/g, "<br>")}</p>` : ""}</div>` : ""}
    ${b ? `<div class="todo">${todo ? `<p class="small">${todo}</p>` : ""}${b}</div>` : ""}${sim ? `<details class="sim"><summary>Demo: giả lập phản hồi</summary>${sim}</details>` : ""}</details></article>`;
}
/* journal entry drafted from the books and the bank line */
const entryText = a => a.entry.map(([s, c, , id, n]) => `${s} ${c} (${id}): ${f(n)} VND`).join("\n") + (a.later ? "\n" + a.later : "");
const entry = a => !a.entry ? "" : `<div class="msg ent"><div class="mh"><b>Gợi ý bút toán cho kế toán</b>${a.st === "ok" && ["acc", "own"].includes(S.role) ? `<button class="link" data-act="copy" data-k="${a.oid + a.id}">${ic("copy", 15, 2)} Sao chép</button>` : ""}</div>
  <table><tbody>${a.entry.map(([s, c, t, id, n]) => `<tr class="${s === "Có" ? "cr" : ""}"><th scope="row">${s} ${c}</th><td>${t}<small>${id}</small></td><td class="num">${f(n)} VND</td></tr>`).join("")}</tbody></table>${a.later ? `<p class="small">${a.later}</p>` : ""}</div>`;
/* evidence summary drafted for the accountant when the owner asks back */
const answer = o => `${o.why}\n\nChứng từ: ${o.chain.map(c => `${c[0]}: ${c[1]}`).join("; ")}.`;

/* ---------- channels ---------- */
/* channel measures, shared by the comparison chart and the channel cards */
function chStat(c, m, all) {
  const r = all.filter(o => o.ch === c), is = r.filter(o => o.state === "issue" && !isShut(o)), t = y => y.reduce((q, o) => q + Math.abs(openAmt(o)), 0), sh = is.filter(o => openAmt(o) > 0), ov = is.filter(o => openAmt(o) < 0);
  return {n: cnt(r), ok: cnt(r.filter(fine)), wait: cnt(r.filter(o => o.state === "wait")), iss: cnt(is), debt: t(sh), late: t(sh.filter(o => o.age > 60)), cust: t(sh.filter(o => o.cust)), over: t(ov), gmv: m.gmv, ded: m.ded, paid: m.paid || 0, fee: m.fee, days: m.days};
}
const mil = n => (n / 1e6).toFixed(1).replace(".", ",") + " tr";
const dd = n => String(n).replace(".", ",");
/* one ring: parts = [value, colour, tooltip] */
function donut(parts, big, small) {
  const L = parts.filter(p => p[0] > 0), sum = L.reduce((q, p) => q + p[0], 0), C = 2 * Math.PI * 46, gap = L.length > 1 ? 3 : 0; let at = 0;
  return `<div class="donut"><svg viewBox="0 0 112 112" aria-hidden="true"><g transform="rotate(-90 56 56)">${L.map(([v, col, tip]) => { const w = v / sum * C, h = `<circle cx="56" cy="56" r="46" fill="none" stroke="${col}" stroke-width="14" stroke-dasharray="${Math.max(w - gap, 1)} ${C}" stroke-dashoffset="${-at}" data-tip="${tip}"/>`; at += w; return h; }).join("")}</g></svg><p><b>${big}</b><small>${small}</small></p></div>`;
}
const CHC = {WEB: "#1d4f9f", POS: "#12a594", SHOPEE: "#8b5cf6", TIKTOK: "#c2417f"};
/* channel page: four charts, then one row per channel that opens to its problems and advice */
function channels() {
  const s = D.shops[S.shop], all = whole().filter(o => !noData(o)), adv = ADVICE[S.shop] || {}, own = S.role === "own", tab = S.kt === "phi" ? "phi" : "kenh";
  const R = Object.entries(s.ch).map(([c, m]) => [c, chStat(c, m, all)]), T = k => R.reduce((q, [, x]) => q + x[k], 0), N = T("n"), G = T("gmv");
  const tip = (c, x) => { const a = adv[c]; return esc(`<b>${CH[c]}</b><dl><dt>Doanh thu</dt><dd>${f(x.gmv)} VND</dd><dt>Đã khớp</dt><dd>${x.ok}/${x.n} đơn</dd><dt>Đang về</dt><dd>${x.wait} đơn</dd><dt>Cần xử lý</dt><dd>${x.iss} đơn</dd><dt>Chưa nhận đủ</dt><dd>${f(x.debt)} VND</dd>${x.over ? `<dt>Thu thừa</dt><dd>${f(x.over)} VND</dd>` : ""}<dt>Phí</dt><dd>${f(x.ded)} VND (${pct(x.fee)})</dd><dt>Tiền về sau</dt><dd>${dd(x.days)} ngày</dd></dl><p>${recFor(c, all, a).t}</p>`); };
  const lg = r => `<ul class="vlg">${r.map(([col, l, v, w]) => `<li><i style="background:${col}"></i><span>${l}</span><b class="num">${v}</b><em>${w}</em></li>`).join("")}</ul>`, share = (a, b) => (b ? Math.round(a / b * 100) : 0) + "%";
  const bar = (l, v, segs, max, tp) => `<li data-tip="${tp}"><span>${l}</span><i class="trk"><i style="width:${max ? Math.max(segs.reduce((q, y) => q + y[0], 0) / max * 100, 1.5) : 0}%">${segs.filter(y => y[0]).map(([n, col]) => `<i style="flex:${n};background:${col}"></i>`).join("")}</i></i><b class="num">${v}</b></li>`;
  const card = (h, n, sub, inner) => `<article class="vz"><header><h2>${h}</h2><p><b class="num">${n}</b>${sub ? ` <span class="sub small">${sub}</span>` : ""}</p></header>${inner}</article>`;
  const ST3 = [["#00a14b", "Đã khớp", T("ok")], ["#4a9fd8", "Đang về", T("wait")], ["#e0892b", "Cần xử lý", T("iss")]], top = [...R].sort((a, b) => b[1].gmv - a[1].gmv)[0];
  const owe = new Map(); for (const o of all) if (actionable(o) && openAmt(o) > 0) { const w = o.cust ? "Khách chưa trả đủ" : cashOrder(o) ? "Lệch quỹ" : o.p || "Cần xác minh", q = owe.get(w) || [0, 0, 0]; q[o.age > 60 ? 1 : 0] += openAmt(o); q[2] += cnt([o]); owe.set(w, q); }
  const OW = [...owe].sort((a, b) => b[1][0] + b[1][1] - a[1][0] - a[1][1]), omax = OW.length ? OW[0][1][0] + OW[0][1][1] : 0, fmax = Math.max(...R.map(([, x]) => x.fee));
  const BY = [...R].sort((a, b) => b[1].gmv - a[1].gmv), viz = `<div class="vzs">
    ${card("Doanh thu", vnd(G), "", `<div class="vzd">${donut(BY.map(([c, x]) => [x.gmv, CHC[c], tip(c, x)]), top ? share(top[1].gmv, G) : "0%", top ? CH[top[0]] : "")}${lg(BY.map(([c, x]) => [CHC[c], CH[c], f(x.gmv), share(x.gmv, G)]))}</div>`)}
    ${card("Đơn hàng", N, "", `<div class="vzd">${donut(ST3.map(([col, l, v]) => [v, col, esc(`<b>${l}</b><p>${v}/${N} đơn</p>`)]), share(T("ok"), N), "đã khớp")}${lg(ST3.map(([col, l, v]) => [col, l, v, share(v, N)]))}</div>`)}
    ${card("Phí", vnd(T("ded")), `${pct(T("paid") ? T("ded") / T("paid") : G ? T("ded") / G : 0)} số tiền khách trả`, `<ul class="vbs">${[...R].sort((a, b) => b[1].fee - a[1].fee).map(([c, x]) => bar(CH[c], pct(x.fee), [[x.fee * 1000, CHC[c]]], fmax * 1000, tip(c, x))).join("")}</ul>`)}
    ${card("Tiền chưa nhận đủ", vnd(T("debt")), "", OW.length ? `<ul class="vbs">${OW.map(([w, [a, b, n]]) => bar(esc(w), f(a + b), [[a, "#f0a37a"], [b, "#c81410"]], omax, esc(`<b>${esc(w)}</b><dl><dt>Số đơn</dt><dd>${n}</dd><dt>Đến 60 ngày</dt><dd>${f(a)} VND</dd><dt>Trên 60 ngày</dt><dd>${f(b)} VND</dd></dl>`))).join("")}</ul><p class="vkey"><span class="a1">Đến 60 ngày</span><span class="a2">Trên 60 ngày</span></p>` : '<p class="sub small">Không có khoản quá hạn.</p>')}
  </div>`;
  const RULES = esc(`<b>Cách tính</b><ul><li>Doanh thu: tổng giá trị đơn hàng.</li><li>Tiền chưa nhận đủ: gồm khoản có chênh lệch và khoản quá hạn chưa thấy ở ngân hàng, theo đối tác, khách chưa trả đủ hoặc quỹ tiền mặt. Đơn còn trong hạn được tách riêng.</li><li>Phí: phí thanh toán, hoa hồng sàn, phí thu hộ, trên tổng tiền trước phí.</li><li>COD: 7 ngày làm việc từ ngày đặt, ân hạn 1 ngày.</li><li>Tiền đối tác đã ghi trả nhưng còn ở ví (MoMo, ZaloPay, ví sàn): không tính là thiếu.</li></ul>`);
  const body = tab === "phi" ? feeBlock(own)
    : `${viz}
      ${recCards(BY, adv, all)}`;
  return `<div class="hi"><div><h1>Kênh bán</h1><p class="sub">Đến hết ${D.cutoff} · VND</p></div><div class="acts0"><button class="btn sm p" data-do="chadd">${ic("plus", 16, 2.2)}Thêm kênh bán</button></div></div>
    <section class="card dash"><div class="dtop"><div class="tabs" role="tablist">${[["kenh", "Hiệu quả"], ["phi", "Biểu phí"]].map(([k, l]) => `<button role="tab" aria-selected="${tab === k}" data-kt="${k}">${l}</button>`).join("")}</div>
      ${tab === "phi" ? `<button class="btn sm" data-do="feeedit">Sửa biểu phí</button>` : tab === "kenh" ? `<button class="info" data-tip="${RULES}" aria-label="Cách tính">${ic("info", 18, 1.8)}</button>` : ""}</div>${body}</section>`;
}
/* the sentence opens with the decision itself; change and drop come from the backend, the next step comes from the orders still open */
const COD = ["J&T", "GHN", "GHTK"];
function recFor(c, all, a) {
  if (a && (a.kind === "CHANGE" || a.kind === "DROP")) return {t: esc(a.rec), w: a.why};
  const r = all.filter(o => o.ch === c), is = r.filter(actionable), rc = (...k) => is.filter(o => k.includes(o.rc)), sum = l => f(l.reduce((q, o) => q + openAmt(o), 0));
  const dup = rc("DUPLICATE_CAPTURE"), link = r.filter(o => o.state === "issue" && !isShut(o) && ["TRANSFER_UNMATCHED", "ORDER_MAPPING_ERROR"].includes(o.rc)), cod = r.filter(o => COD.includes(o.p)), late = cod.filter(o => actionable(o) && openAmt(o) > 0);
  if (dup.length) return {t: "Giữ kênh, chặn thanh toán trùng", w: `${cnt(dup)} đơn ${[...new Set(dup.map(o => o.p))].join(", ")} trừ tiền khách 2 lần`};
  if (link.length) return {t: "Giữ kênh, tạo mã QR riêng cho từng đơn", w: `${cnt(link)} đơn chuyển khoản chưa khớp đúng mã đơn`};
  if (late.length) return {t: "Giữ kênh, khuyến khích khách thanh toán trước", w: `${cnt(cod)}/${cnt(r)} đơn thu COD, ${cnt(late)} đơn quá hạn ${sum(late)} VND`};
  return {t: "Giữ kênh", w: (is.length ? `${cnt(is)} đơn cần xử lý` : "Không có đơn cần xử lý") + (c === "SHOPEE" || c === "TIKTOK" ? ". Sàn tự thanh toán theo lịch" : "")};
}
/* nearest VPBank service beside the ones in use. What it accepts: organisers' snapshot of VPBank's public pages, read 07/12/2026. No fee or payout time is published there, so none is shown. */
const VPB = {
  MerchantQR: {h: "Phương thức chuyển khoản", use: ["VietQR"], when: "cần mã QR riêng cho từng đơn", get: "VietQR, Visa, Mastercard, UnionPay"},
  SmartPOS: {h: "Máy thanh toán thẻ", use: ["Thẻ nội địa", "Thẻ quốc tế"], when: "phí thấp hơn, báo cáo có đủ mã đơn", get: "Thẻ, mã QR theo từng đơn"},
  EcomPay: {h: "Cổng thanh toán", use: ["VNPAY", "Thẻ nội địa", "Thẻ quốc tế", "MoMo", "ZaloPay"], when: "phí, thời gian tiền về và hoàn tiền tốt hơn cổng đang dùng", get: "Thẻ, ví điện tử"}};
function altRow(vp, k) {
  const v = VPB[vp]; if (!v) return "";
  const now = v.use.map(p => D.shops[S.shop].fees.find(r => r.p === p)).filter(Boolean), clean = x => x === "Không mất phí" ? "Miễn phí" : x.replace(/^Phí /, "");
  const on = !!(S.chalt || {})[k];
  return `<div class="alt"><p class="sub">Tham khảo thêm: <b>VPBank ${vp}</b> · Phù hợp khi ${v.when} <button class="link" data-do="chalt" data-k="${k}" aria-expanded="${on}">${on ? "Thu gọn" : "Xem chi tiết"}</button></p>${on ? `
    <table><thead><tr><th scope="col">${v.h}</th><th scope="col">Phí</th><th scope="col">Tiền về</th></tr></thead><tbody>
      ${now.map(r => `<tr><th scope="row">${r.p.startsWith("Thẻ") ? `OnePay, ${r.p.toLowerCase()}` : esc(r.p)}<small>Đang dùng</small></th><td>${esc(clean(r.fee))}</td><td>${esc(r.pay.replace(/^Về (sau )?/, "").replace(/, chốt.*/, ""))}</td></tr>`).join("")}
      <tr><th scope="row">VPBank ${vp}<small>${v.get}</small></th><td class="sub">Chưa có biểu phí</td><td class="sub">Chưa có số liệu</td></tr></tbody></table>
    <p class="sub src">Nguồn: thông tin VPBank công bố, 07/12/2026</p>` : ""}</div>`;
}
/* one row per channel: verdict and advice; open it for the problems found (only checks that are not good), the reason and the nearest VPBank service */
function recCards(R, adv, all) {
  return `<div class="dpad hl"><h2>Đề xuất theo kênh</h2><ul class="chl">${R.map(([c, x]) => {
    const K = checks(x), w = Math.max(...K.map(k => k[1])), a = adv[c], bad = K.filter(k => k[1]).sort((p, q) => q[1] - p[1]), rec = recFor(c, all, a), k = S.shop + c, on = !!(S.chop || {})[k];
    return `<li class="${on ? "on" : ""}"><button class="chr" data-do="chop" data-k="${k}" aria-expanded="${on}"><span class="chn"><b>${CH[c]}</b><small>${x.n} đơn · khớp ${x.n ? Math.round(x.ok / x.n * 100) : 0}%</small></span><span class="cht1">${rec.t}</span><span class="chip ${HL[w][0]}">${HL[w][1]}</span>${ic("go", 16, 2)}</button>
      ${on ? `<div class="chp"><div><span class="hsub">Vấn đề</span>${bad.length ? `<ul class="hck">${bad.map(([n, l, v, rule]) => `<li class="h${l}" data-tip="${esc(rule)}"><i></i><span><b>${n}:</b> ${v}</span></li>`).join("")}</ul>` : '<p class="sub small">Không có</p>'}<button class="link" data-chf="${c}">Xem đơn ${CH[c]} →</button></div>
      <div class="hrec"><span class="hsub">Đề xuất</span><p><b>${rec.t}</b></p><p class="sub">${rec.w}</p>${altRow(a && a.vp, k)}</div></div>` : ""}</li>`;
  }).join("")}${(S.newch[S.shop] || []).map(y => `<li><div class="chr"><span class="chn"><b>${esc(y.c)}</b><small>${esc(y.s)}</small></span><span class="cht1"><a class="link" href="#/ket-noi">Kết nối dữ liệu</a></span><span class="chip o">Chưa có dữ liệu</span></div></li>`).join("")}</ul></div>`;
}
/* channel health: four checks with stated thresholds, the worst one sets the verdict; the advice follows from the problems found */
const HL = [["g", "Tốt"], ["o", "Cần chú ý"], ["r", "Có vấn đề"]];
const lvl = (v, a, b) => v <= a ? 0 : v <= b ? 1 : 2; // lower is better
function checks(x) {
  const miss = x.n ? x.iss / x.n : 0, owe = x.gmv ? x.debt / x.gmv : 0;
  return [
    ["Đối soát", lvl(miss, .05, .15), `${x.ok}/${x.n} đơn khớp (${x.n ? Math.round(x.ok / x.n * 100) : 0}%)${x.iss ? `, ${x.iss} đơn cần xử lý` : ""}`, "Tính theo đơn cần xử lý; đơn đang về trong hạn không tính. Tốt khi đến 5% số đơn, có vấn đề khi trên 15%."],
    ["Tiền chưa nhận đủ", x.late ? 2 : lvl(owe, 0, .05), x.debt ? `${f(x.debt)} VND, bằng ${pct(owe)} doanh thu${x.late ? `; ${f(x.late)} VND quá hạn hơn 60 ngày` : ""}` : "Không có", "Có vấn đề khi bằng hơn 5% doanh thu hoặc có khoản quá hạn hơn 60 ngày."],
    ["Phí", lvl(x.fee, .015, .03), `${pct(x.fee)} số tiền khách trả (${f(x.ded)} VND)`, "Tốt khi đến 1,5%, có vấn đề khi trên 3%."],
    ["Tốc độ tiền về", lvl(x.days, 2, 5), `Trung bình ${dd(x.days)} ngày làm việc`, "Tốt khi đến 2 ngày, có vấn đề khi trên 5 ngày."]];
}
/* money in the bank that is not sales: shown apart so it never counts as revenue */
const NONSALE = {interest: "Lãi tiền gửi", owner_or_related_topup: "Chủ hoặc người liên quan nạp thêm", bank_fee: "Phí ngân hàng"};
const nonSales = s => Object.entries(s.other || {}).filter(([k, v]) => NONSALE[k] && v) // direct transfers, chargebacks and negative payouts belong to orders, already in "Đã về"
  .map(([k, v]) => [`${NONSALE[k]}${k === "owner_or_related_topup" ? ' <span class="chip o">Cần phân loại</span>' : ""}`, vnd(v)]);
/* orders of one partner in a date range, for the impact of a fee change */
const aff = (p, a, b) => (D.days[S.shop] || []).filter(d => d[2] === p && d[0] >= a && (!b || d[0] <= b)).length;
function feeBlock(own) {
  const rows = [...D.shops[S.shop].fees, ...(S.fee[S.shop] || [])], G = [...new Set(rows.map(r => r.g))];
  const hist = [...(S.fh[S.shop] || []).slice().reverse(), ...D.shops[S.shop].fees.filter(r => r.hist).map(r => ({p: r.p, old: r.hist.old, new: r.hist.new, from: r.hist.from, src: `Hợp đồng ${r.hist.ct}`, n: aff(r.p, r.hist.from)}))];
  return `<div class="dpad">${S.feeok[S.shop] ? `<p class="sub small">Đã xác nhận ${S.feeok[S.shop]}</p>` : own ? '<div class="fok"><button class="btn p sm" data-do="feeok">Xác nhận biểu phí</button></div>' : ""}
    ${G.map(g => `<h3 class="grp">${g}</h3><div class="box">${rows.filter(r => r.g === g).map(r => `<div class="line fee"><div><b>${esc(r.p)}</b>${r.chg ? ` <span class="chip ${r.next ? "s" : ""}">${esc(r.chg)}</span>` : ""}<div class="sub small">${r.pay}</div></div><span class="num">${esc(r.fee)}</span></div>`).join("")}</div>`).join("")}
    <h3 class="grp">Lịch sử thay đổi</h3><ol class="hist">${hist.map(h => `<li><b>${esc(h.p)}</b>: ${esc(h.old)} → ${esc(h.new)}<small>Từ ${dmy(h.from)}${h.to ? ` đến ${dmy(h.to)}` : ""} · Nguồn: ${esc(h.src)} · Ảnh hưởng ${h.n} đơn${h.who ? ` · ${esc(h.who)}, ${h.t}` : ""}</small></li>`).join("")}</ol></div>`;
}

/* ---------- log, settings, bank ---------- */
const LCAT = [["all", "Tất cả"], ["imp", "Nhập dữ liệu"], ["fee", "Biểu phí"], ["run", "Đối soát"], ["apv", "Duyệt"], ["res", "Kết quả"], ["etc", "Khác"]];
const catOf = w => /Nhập file|Đồng bộ|nguồn dữ liệu|Kết nối nguồn/.test(w) ? "imp" : /biểu phí/i.test(w) ? "fee" : /^Đối soát/.test(w) ? "run" : /^(Duyệt|Từ chối|Yêu cầu bổ sung|Bổ sung thông tin|Đề xuất ghi lỗ)/.test(w) ? "apv"
  : /^(Đã |Tiền đã về|Hủy yêu cầu|Khách đã nhận|Chưa tìm ra|Quá hạn|Gợi ý bút toán|Kiểm tra trước)| từ chối$/.test(w) ? "res" : "etc";
function logTab() {
  const l = S.log.filter(x => x.shop === S.shop && (S.lf === "all" || catOf(x.what) === S.lf));
  return `${head("Nhật ký", "")}<div class="tabs lft" role="tablist">${LCAT.map(([k, v]) => `<button role="tab" aria-selected="${S.lf === k}" data-lf="${k}">${v}</button>`).join("")}</div>
    ${l.length ? `<ol class="logs">${l.map(x => `<li><time>${x.t}<small>${x.d || ""}</small></time><div><b>${x.who.name}</b> <span class="sub small">${x.who.title}</span><p>${x.what}${x.detail ? `: ${esc(x.detail)}` : ""}</p>${x.basis ? `<p class="sub small">Căn cứ: ${esc(x.basis)}</p>` : ""}</div>${x.oid ? `<a class="link" href="#/don/${x.oid}">${x.oid}</a>` : ""}</li>`).join("")}</ol>` : '<div class="empty"><p>Chưa có hoạt động.</p></div>'}`;
}
/* ---------- settings: account (per user) and store (owner edits) ---------- */
/* Account (each user, from the avatar) and System (the shop: store, staff and approval, data sharing, log) */
/* Hidden, not deleted: "security" (2FA, devices) and "noti" (email/Zalo) are not in the brief and send nothing; add them back here to show them. */
const ACC_NAV = [["Tài khoản", [["profile", "Hồ sơ"]]]];
const SYS_NAV = [["Cửa hàng", [["store", "Thông tin cửa hàng"], ["mem", "Nhân viên và phân quyền"], ["share", "Chia sẻ dữ liệu"]]], ["Hoạt động", [["log", "Nhật ký"]]]];
const head = (h, sub, btn) => `<header><div><h2>${h}</h2>${sub ? `<p class="sub small">${sub}</p>` : ""}</div>${btn || ""}</header>`;
const ro = own => own ? "" : '<p class="ro">Chỉ chủ shop được chỉnh sửa.</p>';
const lastSync = k => ((S.sync[S.shop] || {})[k]) || `23:59 ${D.cutoff}`;
function srcState(k) {
  const h = how(k), fr = (S.fresh[S.shop] || {})[k];
  if (offSrc()[k] && !h) return {c: "", chip: "Chưa kết nối", t: "Chưa đối soát đơn từ nguồn này"};
  if (offSrc()[k]) return {c: "", chip: "Tạm dừng", t: "Không đối soát đơn từ nguồn này"};
  if (!h) return {c: "g", chip: "Đang dùng", t: `Dữ liệu mẫu · Đến ${D.cutoff}`};
  if (h.kind === "file") return fr ? {c: "g", chip: "Đang dùng", t: `File · Tải lên lúc ${fr}`} : {c: "o", chip: "Cần file mới", t: `File · Dữ liệu ${RANGE()}`};
  return {c: "g", chip: "Đang dùng", t: `${h.kind === "neo" ? "VPBank NEO" : h.name} · Đồng bộ lần cuối ${lastSync(k)}`};
}
function srcRow(k, own) {
  const st = srcState(k), off = offSrc()[k], h = how(k), canApi = k !== "bank" || isVP();
  const acts = off && !h ? (own ? `${canApi ? `<button class="btn sm" data-do="link" data-s="${k}">${k === "bank" ? "Kết nối VPBank NEO" : "Kết nối API"}</button>` : ""}<button class="btn sm${canApi ? " ghost" : ""}" data-do="upl" data-s="${k}">${ic("up", 16, 2)}Tải file lên</button>` : "")
    : off ? (own ? `<button class="btn sm" data-do="resume" data-s="${k}">Bật lại</button>` : "")
    : `<button class="btn sm" data-do="add" data-s="${k}">Thêm dữ liệu</button>${own ? `<button class="link" data-do="pause" data-s="${k}">Tạm dừng</button>` : ""}`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b> <span class="chip ${st.c}">${st.chip}</span><div class="sub small">${esc(st.t)}</div></div>${acts ? `<div class="srcact">${acts}</div>` : ""}</div>`;
}
function connView() {
  return `<div class="hi"><div><h1>Kết nối dữ liệu</h1><p class="sub">Quyền chỉ đọc <button class="info sm" data-tip="${esc("<b>Quy tắc nhập dữ liệu</b><ul><li>API chỉ lấy dữ liệu mới từ lần đồng bộ trước.</li><li>Mỗi giao dịch chỉ ghi nhận một lần, dòng trùng bị bỏ qua.</li></ul>")}" aria-label="Quy tắc nhập dữ liệu">${ic("info", 16, 1.8)}</button></p></div><div class="acts0">${S.role === "own" ? `<button class="btn sm" data-do="apiwin">${ic("plug", 16, 2)}Kết nối API</button>` : ""}<button class="btn sm" data-do="run">${ic("run", 16, 2)}Đối soát lại</button><button class="btn sm p" data-do="uplwin">${ic("up", 16, 2)}Tải file lên</button></div></div>
    <section class="card srcs"><div class="box">${used().map(k => srcRow(k, S.role === "own")).join("")}</div></section>`;
}
const MEMS = () => [{ini: "HN", name: "Hoàng Nam", role: "Chủ shop", note: "Toàn quyền", chip: "Chủ sở hữu"},
  {ini: "LP", name: "Lan Phương", role: "Kế toán", note: "Lập yêu cầu, duyệt trong hạn mức"},
  ...(S.mem[S.shop] || []).map(m => ({ini: m.name.split(" ").slice(-2).map(x => x[0]).join("").toUpperCase(), name: m.name, role: m.role === "acc" ? "Kế toán" : m.role === "mgr" ? "Quản lý" : "Người xem", note: m.role === "acc" ? "Lập yêu cầu, duyệt trong hạn mức" : m.role === "mgr" ? "Duyệt lần 2 khi được chỉ định" : "Chỉ xem", chip: "Chờ chấp nhận", wait: true}))];
function memTab(own) {
  return `${head("Nhân viên và phân quyền", "", own ? '<button class="btn sm" data-do="invite">Mời nhân viên</button>' : "")}${ro(own)}
    <div class="box">${MEMS().map(m => `<div class="line"><i class="av">${esc(m.ini)}</i><div><b>${esc(m.name)}</b>${m.chip ? ` <span class="chip ${m.wait ? "o" : ""}">${m.chip}</span>` : ""}<div class="sub small">${m.role} · ${m.note}</div></div></div>`).join("")}</div>
    <h3 class="grp">Quy tắc duyệt</h3><div class="box">
    ${ordPick(ord(), !own)}
    <label class="line"><div><b>Hạn mức một người duyệt (VND)</b><div class="sub small">Vượt hạn mức cần thêm người thứ hai. Tối đa ${f(MAX)} VND</div></div><input class="in num" data-set="lim" inputmode="numeric" value="${f(limit())}" ${own ? "" : "disabled"}></label>
    <div class="line"><div><b>Vượt hạn mức hoặc sửa sổ kế toán</b><div class="sub small">${free() ? "Cần cả kế toán và chủ shop" : "Kế toán duyệt trước, chủ shop duyệt sau"}</div></div><span class="swt on">Bắt buộc</span></div>
    <label class="line"><div><b>Khi không có kế toán</b><div class="sub small">Chủ shop duyệt trước, người được chỉ định duyệt sau${(S.mem[S.shop] || []).length ? "" : ". Mời nhân viên để chỉ định"}</div></div><select class="in" data-set="alt" ${own ? "" : "disabled"}><option value="">Chưa chỉ định</option>${(S.mem[S.shop] || []).map(m => `<option ${S.alt[S.shop] === m.name ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</select></label></div>`;
}
const NOTI = [["daily", "Tóm tắt hằng ngày", "8:00 mỗi sáng"], ["wait", "Việc chờ duyệt", "Yêu cầu cần bạn duyệt"], ["late", "Khoản quá hạn", "Đối tác chưa trả sau hạn thanh toán"], ["diff", "Tiền về khác dự kiến", "Số tiền nhận khác số tính theo biểu phí"]];
const VIA = [["app", "Ứng dụng", "Luôn bật"], ["email", "Email", ""], ["zalo", "Zalo", ""]];
const notiOf = () => S.noti[S.role] = S.noti[S.role] || {daily: true, wait: true, late: true, diff: S.role === "acc", app: true, email: true, zalo: false};
const swRow = (k, t, d, on, lock, act) => `<div class="line"><div><b>${t}</b>${d ? `<div class="sub small">${d}</div>` : ""}</div><button class="sw" role="switch" aria-checked="${!!on}" aria-label="${t}" data-do="${act}" data-n="${k}" ${lock ? "disabled" : ""}></button></div>`;
function notiTab() {
  const n = notiOf();
  return `${head("Thông báo", "")}<div class="box">${NOTI.map(([k, t, d]) => swRow(k, t, d, n[k], false, "noti")).join("")}</div>
    <h3 class="grp">Kênh nhận</h3><div class="box">${VIA.map(([k, t, d]) => swRow(k, t, d, n[k], k === "app", "noti")).join("")}</div>`;
}
const CONTACT = {acc: ["lan.phuong@•••••.vn", "09•• ••• 218"], own: ["hoang.nam@•••••.vn", "09•• ••• 547"]};
function profileTab() {
  const w = displayUser(), c = CONTACT[S.role] || ["", ""];
  return `${head("Hồ sơ")}<div class="prof"><i class="av lg">${w.ini}</i><div><b>${w.name}</b><div class="sub small">${w.title} · ${esc(S.profile.companyName)}</div></div></div>
    ${kv([["Họ tên", w.name], ["Vai trò", w.title], ["Email", w.email || c[0]], ["Số điện thoại", w.phone || c[1]]])}`;
}
const devs = () => S.dev[S.role] = S.dev[S.role] || [{id: 1, d: "Chrome · macOS", t: "Thiết bị này", cur: true}, {id: 2, d: "Ứng dụng di động · iPhone", t: "Hoạt động 2 giờ trước"}, {id: 3, d: "Safari · iPad", t: "Hoạt động 28/11/2026"}];
function securityTab() {
  const l = devs(), other = l.filter(x => !x.cur).length;
  return `${head("Bảo mật đăng nhập")}<div class="box">${swRow("mfa", "Xác thực 2 bước", "Nhập mã OTP khi đăng nhập trên thiết bị mới", S.mfa[S.role], false, "mfa")}</div>
    <h3 class="grp">Thiết bị đang đăng nhập</h3><div class="box">${l.map(x => `<div class="line"><div><b>${x.d}</b>${x.cur ? ' <span class="chip g">Hiện tại</span>' : ""}<div class="sub small">${x.t}</div></div>${x.cur ? "" : `<button class="link" data-do="devout" data-n="${x.id}">Đăng xuất</button>`}</div>`).join("")}</div>
    ${other ? '<div class="acts"><button class="btn sm" data-do="devall">Đăng xuất thiết bị khác</button></div>' : ""}`;
}
function storeTab(own) {
  const s = D.shops[S.shop];
  return `${head("Thông tin cửa hàng")}${ro(own)}${kv([["Tên cửa hàng", esc(s.name)], ["Loại hình", s.type], ["Mã cửa hàng", S.shop], ["Ngân hàng nhận tiền", s.bank], ["Kênh bán", Object.keys(s.ch).map(c => `<span class="chip">${CH[c]}</span>`).join(" ")]])}
    <h3 class="grp">Đối soát</h3>${kv([["Bắt đầu từ", s.from], ["Giờ chốt dữ liệu", "23:59 hằng ngày"], ["Ngày làm việc", "Thứ 2 đến thứ 6, trừ ngày lễ"], ["Múi giờ", "GMT+7"], ["Đơn vị tiền", "VND"]])}`;
}
function shareTab(own) {
  const fin = S.fin[S.shop];
  return `${head("Chia sẻ dữ liệu", "")}${ro(own)}
    <h3 class="grp">Doanh thu với VPBank</h3>${fin ? `${kv([["Trạng thái", '<span class="chip g">Đang chia sẻ</span>'], ["Mục đích", esc(fin.purpose)], ["Phạm vi", "Doanh thu đã xác minh theo kênh"], ["Ngày đồng ý", fin.at], ["Hết hạn", fin.exp]])}${own ? '<div class="acts"><button class="btn sm x" data-do="unshare">Ngừng chia sẻ</button></div>' : ""}`
      : `${kv([["Trạng thái", '<span class="chip">Chưa chia sẻ</span>'], ["VPBank đang xem", "Không có số liệu nào"]])}${own ? '<div class="acts"><button class="btn sm" data-do="share">Chia sẻ doanh thu</button></div>' : ""}`}
    <h3 class="grp">Dữ liệu người mua</h3><div class="box"><div class="line"><div><b>Ẩn thông tin người mua</b><div class="sub small">Tên, số điện thoại, địa chỉ</div></div><span class="swt on">Luôn bật</span></div></div>`;
}
function settings(kind, force) {
  const own = S.role === "own", nav = kind === "acc" ? ACC_NAV : SYS_NAV, key = kind === "acc" ? "st" : "sy", tabs = Object.fromEntries(nav.flatMap(g => g[1]));
  if (force) S[key] = force;
  const t = tabs[S[key]] ? S[key] : nav[0][1][0][0];
  const body = {profile: profileTab, security: securityTab, noti: notiTab, store: storeTab, mem: memTab, share: shareTab, log: logTab}[t](own);
  return `<div class="hi"><h1>${kind === "acc" ? "Tài khoản" : "Thiết lập"}</h1></div><div class="setl"><nav class="snav card" aria-label="${kind === "acc" ? "Tài khoản" : "Thiết lập"}">${nav.map(([g, l]) => `<h3 class="grp">${g}</h3>${l.map(([k, v]) => `<button data-do="stab" data-g="${key}" data-t="${k}" ${t === k ? 'aria-current="page"' : ""}>${v}</button>`).join("")}`).join("")}</nav><section class="card stab">${body}</section></div>`;
}
function bankView() {
  const s = D.shops[S.shop], all = whole(), ok = all.filter(o => o.state === "ok" && !noData(o)), fin = S.fin[S.shop], t = y => y.reduce((q, o) => q + o.got, 0);
  return `<div class="hi"><div><h1>${esc(s.name)}</h1><p class="sub">Dữ liệu đến hết ngày ${D.cutoff}</p></div></div>${!fin ? "" : `<section class="card"><div class="tiles"><div class="tile c"><span>Tổng đơn</span><b>${cnt(all)}</b></div><div class="tile"><span>Đơn đã khớp</span><b>${cnt(ok)}</b></div><div class="tile b"><span>Doanh thu đã xác minh</span><b class="num">${vnd(t(ok))}</b></div></div></section>`}
    <section class="card">${fin ? `<h2>Doanh thu đã xác minh theo kênh</h2>${kv(Object.keys(s.ch).map(c => [CH[c], vnd(t(ok.filter(o => o.ch === c)))]))}<p class="note g">Mục đích: ${esc(fin.purpose).toLowerCase()}. Hết hạn: ${fin.exp}. Chỉ gồm tiền đã nhận của các đơn đã khớp.</p>`
      : '<h2>Shop chưa đồng ý chia sẻ</h2><p class="sub">Cán bộ VPBank chưa xem được số liệu nào của shop này.</p>'}</section>`;
}

/* ---------- dialogs ---------- */
const sheet = $("#sheet");
function ask(title, body, label, done) {
  sheet.classList.remove("wide"); sheet.innerHTML = `<header><h2>${title}</h2><button class="link" data-x>Đóng</button></header><form class="body" novalidate>${body}<p class="err" role="alert" hidden></p><button class="btn p">${label}</button></form>`;
  $("[data-x]", sheet).onclick = () => sheet.close();
  const ok = $("input[type=checkbox][name=c]", sheet); // chưa xác nhận người nhận thì nút mờ, kèm câu nhắc
  if (ok) { const btn = $("form > .btn", sheet), hint = document.createElement("p"); hint.className = "sub small"; hint.textContent = "Đánh dấu ô kiểm tra người nhận để bấm nút."; btn.before(hint); const sync = () => { btn.disabled = !ok.checked; hint.hidden = ok.checked; }; ok.onchange = sync; sync(); }
  const fill = $("[data-fill]", sheet); if (fill) fill.onclick = () => { $("[name=r]", sheet).value = fill.dataset.fill; };
  $("form", sheet).onsubmit = e => { e.preventDefault(); const bad = done(new FormData(e.target)); if (bad) { const p = $(".err", sheet); p.textContent = bad; p.hidden = false; } else { sheet.close(); render(true); } };
  sheet.showModal();
}
let tt;
function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("on"); clearTimeout(tt); tt = setTimeout(() => t.classList.remove("on"), 4200); }
const recover = (o, n) => { S.rec[o.id] = Math.min(Math.abs(o.exp), (S.rec[o.id] || 0) + n); };
/* money from a partner still has to be recorded in the books: drafted entry, two approvers like any book entry */
const OWED = ["COD_NOT_REMITTED", "SETTLEMENT_LATE"];
function receipt(o, n) {
  if (!OWED.includes(o.rc) || n <= 0) return false;
  const i = actsOf(o).filter(x => x.rcpt).length + 1, id = "R" + i;
  S.acts[o.id + id] = {id, oid: o.id, kind: "book", rcpt: true, name: i > 1 ? `Nhờ kế toán ghi sổ tiền ${o.p} trả, lần ${i}` : `Nhờ kế toán ghi sổ tiền ${o.p} trả`, amt: n, to: "Sổ kế toán", note: `Báo Có ngân hàng, đơn ${o.id}`, msg: "",
    entry: [["Nợ", "112", "Tiền gửi ngân hàng", o.id, n], ["Có", "131", "Phải thu khách hàng", o.id, n]], st: "p1", by: []};
  say("Gợi ý bút toán ghi sổ", `${f(n)} VND`, o.id, BOT, "Báo Có ngân hàng"); return true;
}
const DO = {
  yes(a, o) {
    const r = rule(a), me = WHO[S.role], last = a.by.length > 0, other = S.role === "own" ? "Kế toán" : "Chủ shop";
    ask(last ? "Đồng ý tạo việc" : "Tạo việc", `<p class="note">Tạo việc chỉ giao việc cho người thực hiện. Người đó vẫn phải tự làm và bấm Hoàn thành việc.</p><div><span class="sub">${esc(a.tname || a.name)}</span><div class="amt num">${vnd(a.amt)}</div></div>${kv([["Đơn hàng", o.id], ["Người tạo", `${me.name}, ${me.title.toLowerCase()}`], ["Người thực hiện", `${WHO[asgOf(a)].title} ${WHO[asgOf(a)].name}`], ["Hạn hoàn thành", dmy(dueOf(a))], ...(r.two ? [["Cần đồng ý", `${a.by.length + 1}/2 người`]] : [])])}<p class="sub small">${r.two && !last ? `${other} cần đồng ý thì việc mới được giao.` : ""}</p>`, last ? "Đồng ý tạo việc" : "Tạo việc", d => {
      a.by.push(S.role); Object.assign(a, {two: r.two, why: r.why});
      say(`Duyệt ${r.two ? `lần ${a.by.length}` : ""}`.trim(), `${a.name}, ${f(a.amt)} VND`, o.id, null, `Quy tắc duyệt: ${r.why}`);
      if (r.two && a.by.length < 2) { a.st = "p2"; toast(`Đã gửi ${other.toLowerCase()}. Việc sẽ vào Việc cần làm khi ${other.toLowerCase()} đồng ý.`); return; }
      if (a.early) { const m = openAmt(o); a.st = "cancel"; recover(o, Math.abs(o.exp)); say("Hủy yêu cầu", "tiền đã về", o.id, BOT, "Sao kê ngân hàng"); toast(receipt(o, m) ? "Tiền đã về, yêu cầu đã tự hủy. Cần ghi sổ khoản đã nhận." : "Tiền đã về, yêu cầu đã tự hủy."); return; }
      a.st = "ok"; a.made = new Date().toTimeString().slice(0, 5); say("Kiểm tra trước khi thực hiện", "chênh lệch chưa thay đổi", o.id, BOT, "Đối soát lại với sao kê mới nhất"); toast(`Đã thêm vào Việc cần làm. Giao cho ${WHO[asgOf(a)].name}, hạn ${dmy(dueOf(a))}.`);
    });
  },
  no(a, o) {
    ask("Từ chối yêu cầu", `<p>${a.name}, <b class="num">${vnd(a.amt)}</b></p><label>Lý do<textarea class="in" name="w" maxlength="300" placeholder="Ví dụ: đã thỏa thuận với đối tác"></textarea></label>`, "Từ chối", d => {
      const w = d.get("w").trim(); if (!w) return "Nhập lý do.";
      Object.assign(a, {st: "rej", rejBy: S.role, why2: w, two: rule(a).two, why: rule(a).why}); say("Từ chối", `${a.name}. Lý do: ${w}`, o.id); toast("Đã từ chối.");
    });
  },
  ask(a, o) {
    ask("Yêu cầu bổ sung", `<label>Nội dung cần bổ sung<textarea class="in" name="w" maxlength="300" placeholder="Ví dụ: chứng từ J&amp;T đã thu tiền"></textarea></label>`, "Gửi kế toán", d => {
      const w = d.get("w").trim(); if (!w) return "Nhập nội dung cần bổ sung.";
      Object.assign(a, {st: "back", ques: w, ans: "", by: []}); say("Yêu cầu bổ sung", `${a.name}. ${w}`, o.id); toast("Đã gửi kế toán.");
    });
  },
  reply(a, o) {
    const w = $(`[data-ans="${a.oid + a.id}"]`).value.trim(); if (!w) return toast("Nhập nội dung bổ sung.");
    const r = rule(a); Object.assign(a, {st: r.two ? "p2" : "ok", ans: w, by: ["acc"], two: r.two, why: r.why}); say("Bổ sung thông tin", a.name, o.id); toast(r.two ? "Đã gửi chủ shop." : "Đã trả lời và tạo việc."); render(true);
  },
  draft() { toast("AI chưa sẵn sàng. Bạn vẫn dùng được tin mẫu."); }, // live.js calls the real AI
  sample(a, o) { a.msg = sample(a, o); a.own = false; toast("Đã dùng lại tin mẫu."); render(true); },
  copy(a) {
    const box = $(`[data-msg="${a.oid + a.id}"]`), text = box ? box.value : entryText(a);
    if (!text.trim()) return toast("Chưa có nội dung để sao chép.");
    const bad = () => { const t = document.createElement("textarea"); t.value = text; document.body.append(t); t.select(); const y = document.execCommand("copy"); t.remove(); toast(y ? "Đã sao chép." : "Không sao chép được."); };
    navigator.clipboard ? navigator.clipboard.writeText(text).then(() => toast("Đã sao chép."), bad) : bad();
  },
  drawn(a, o) { a.drawn = true; DO.did(a, o); }, // the money was in the wallet: nothing was sent to the partner
  asked(a, o) { a.drawn = false; DO.did(a, o); },
  did(a, o) {
    const out = a.kind === "claim" || a.kind === "refund", firm = out && !a.drawn && !["Khách hàng", "Cửa hàng"].includes(a.kind === "refund" ? o.p : a.to), p = a.kind === "refund" ? o.p : a.to, rc = hasMsg(a) && !a.drawn && a.msg.trim() ? RCPT(a, o) : null;
    ask(a.drawn ? "Xác nhận đã rút tiền" : a.kind === "claim" ? "Xác nhận đã gửi" : a.kind === "refund" ? "Xác nhận đã hoàn" : a.rcpt ? "Xác nhận đã ghi sổ" : "Xác nhận đã sửa", `<label>Số tiền (VND)<input class="in num" name="m" inputmode="numeric" value="${f(a.amt)}"></label>
      <label><span class="lh">${a.drawn ? "Mã giao dịch rút tiền" : a.kind === "claim" ? "Mã yêu cầu" : a.kind === "refund" ? "Mã hoàn tiền" : "Số chứng từ"}${firm ? `<button type="button" class="link" data-fill="${a.kind === "refund" ? "HT" : "YC"}-${o.id.slice(4)}">Lấy mã từ ${p} (mô phỏng)</button>` : ""}</span><input class="in" name="r" maxlength="40" placeholder="${firm || a.drawn ? "Nhập mã" : a.kind === "claim" ? "Ví dụ: Zalo 10:00" : "Ví dụ: BT-0123"}"></label>${out ? `<label>Ngày nhắc<input class="in" type="date" name="d" value="${NEXT}" min="2026-12-03"></label>` : ""}${rc ? `<label class="chk"><input type="checkbox" name="c"> Đã kiểm tra người nhận: ${rc[0]} (${rc[2].toLowerCase()})</label>` : ""}`, "Lưu", d => {
      if (rc && !d.get("c")) return "Kiểm tra người nhận tin nhắn trước khi lưu.";
      const m = int(d.get("m")), r = d.get("r").trim(), rem = d.get("d");
      if (!m || m > a.amt) return `Số tiền từ 1 đến ${f(a.amt)} VND.`; if (!r) return "Nhập mã."; if (out && (!rem || rem < "2026-12-03")) return "Ngày nhắc phải sau 02/12/2026.";
      if (a.drawn) a.msg = "";
      Object.assign(a, {sent: m, ref: r, rem: out ? dmy(rem) : "", st: a.kind === "claim" ? "track" : a.kind === "refund" ? "wait" : "closed"});
      if (a.kind === "loss") { recover(o, a.amt); S.acts[a.of].st = "closed"; }
      say(a.drawn ? "Đã rút tiền từ ví" : a.kind === "claim" ? "Đã gửi" : a.kind === "refund" ? "Đã hoàn tiền" : a.rcpt ? "Đã ghi sổ" : "Đã sửa", `${a.name}, ${f(m)} VND, mã ${r}`, o.id); toast(a.st === "closed" ? "Đã lưu." : `Đã lưu. Nhắc ngày ${a.rem}.`);
    });
  },
  full(a, o) {
    const m = a.kind === "claim" ? openAmt(o) : 0;
    if (a.kind === "claim" || openAmt(o) < 0) recover(o, Math.abs(o.exp));
    a.st = "closed"; if (a.kind === "claim" && receipt(o, m)) { say("Tiền đã về ngân hàng", a.name, o.id, BOT, "Sao kê ngân hàng"); toast("Đã lưu. Cần ghi sổ khoản đã nhận."); render(true); return; } say(a.kind === "refund" ? "Khách đã nhận tiền hoàn" : a.to === "Cửa hàng" ? "Đã tìm ra khoản thiếu" : "Tiền đã về ngân hàng", a.name, o.id, BOT, a.kind === "refund" ? `Xác nhận của ${o.p}` : "Sao kê ngân hàng");
    toast(ended(o) ? "Đơn đã hoàn tất." : "Đã lưu. Đơn còn việc chưa xong."); render(true);
  },
  half(a, o) {
    ask(`${a.to} trả một phần`, `<label>Số tiền đã nhận (VND)<input class="in num" name="m" inputmode="numeric" value="${f(Math.max(1, Math.round(openAmt(o) / 2000) * 1000))}"></label>`, "Lưu", d => {
      const m = int(d.get("m")); if (!m || m >= openAmt(o)) return `Số tiền phải nhỏ hơn ${f(openAmt(o))} VND.`;
      recover(o, m); Object.assign(a, {st: "part", esc: 0}); say("Đã thu một phần", `${f(m)} VND, còn thiếu ${f(openAmt(o))} VND`, o.id, BOT, "Sao kê ngân hàng"); receipt(o, m); toast(`Đã lưu. Còn thiếu ${f(openAmt(o))} VND.`);
    });
  },
  deny(a, o) { a.st = "no"; a.esc = 0; say(a.to === "Cửa hàng" ? "Chưa tìm ra khoản thiếu" : `${a.to} từ chối`, a.name, o.id, BOT); render(true); },
  mute(a, o) { a.esc = Math.min((a.esc || 0) + 1, 3); say("Quá hạn phản hồi", "báo " + ["chủ shop", "cán bộ VPBank", "bộ phận hỗ trợ của " + a.to][a.esc - 1], o.id, BOT); render(true); },
  loss(a, o) {
    S.acts[o.id + "L1"] = {id: "L1", oid: o.id, of: o.id + a.id, kind: "loss", name: "Ghi lỗ phần không thu được", amt: openAmt(o), to: "Sổ kế toán", note: "", msg: "", st: "p1", by: []};
    say("Đề xuất ghi lỗ", `${f(openAmt(o))} VND`, o.id); toast("Đã tạo yêu cầu ghi lỗ."); render(true);
  }};

function run(done) {
  const li = [...document.querySelectorAll(".run li")], now = x => { if (x) { x.className = "now"; $("i", x).innerHTML = '<span class="spin g"></span>'; } }; let i = 0; now(li[0]);
  const t = setInterval(() => { if (i < li.length) { li[i].className = "y"; $("i", li[i]).innerHTML = ic("ok", 12, 3); now(li[i + 1]); i++; } else { clearInterval(t); done(); } }, 420);
}
/* re-run preview: new, unmatched and changed orders by default; changed = matched orders hit by a fee change */
function scope(a, b, all) {
  const r = (D.days[S.shop] || []).filter(d => d[0] >= a && d[0] <= b), open = r.filter(d => d[1] !== "ok").length;
  const chg = r.filter(d => d[1] === "ok" && (S.fh[S.shop] || []).some(h => !h.done && d[2] === h.p && d[0] >= h.from && (!h.to || d[0] <= h.to))).length;
  return {n: r.length, open, chg, go: all ? r.length : open + chg};
}
function rerun() {
  if (offSrc().oms || offSrc().bank) return toast("Cần bật nguồn phần mềm bán hàng và ngân hàng.");
  const lo = iso(D.shops[S.shop].from), hi = iso(D.cutoff);
  ask("Đối soát lại", `<div class="fg2"><label>Từ ngày<input class="in" type="date" name="a" value="${lo}" min="${lo}" max="${hi}"></label><label>Đến ngày<input class="in" type="date" name="b" value="${hi}" min="${lo}" max="${hi}"></label></div>
    <fieldset class="pick"><legend>Phạm vi</legend><label><input type="radio" name="s" value="chg" checked> Đơn mới, đơn chưa khớp và đơn có thay đổi</label><label><input type="radio" name="s" value="all"> Tất cả đơn trong khoảng ngày</label></fieldset><p class="note" id="rprev"></p>`, "Bắt đầu đối soát", q => {
    const a = q.get("a"), b = q.get("b"), all = q.get("s") === "all"; if (!a || !b || a > b) return "Khoảng ngày không hợp lệ.";
    const x = scope(a, b, all); if (!x.go) return "Không có đơn cần đối soát trong khoảng này.";
    setTimeout(() => rerunGo(x, a, b, all), 0);
  });
  const fm = $("form", sheet), upd = () => { const e = fm.elements, a = e.a.value, b = e.b.value, all = fm.querySelector("[name=s]:checked").value === "all";
    $("#rprev").textContent = !a || !b || a > b ? "Chọn khoảng ngày hợp lệ." : (x => all ? `Sẽ đối soát ${x.n} đơn trong khoảng ngày.` : `Sẽ đối soát ${x.go} đơn: ${x.open} đơn chưa khớp${x.chg ? `, ${x.chg} đơn có thay đổi biểu phí` : ""}. Bỏ qua ${x.n - x.go} đơn đã khớp.`)(scope(a, b, all)); };
  fm.addEventListener("input", upd); fm.addEventListener("change", upd); upd();
}
/* new data in (sync or file) -> reconcile new and unmatched orders automatically */
function autoRun(what) {
  const x = scope(iso(D.shops[S.shop].from), iso(D.cutoff), false), n = cnt(live());
  say("Đối soát tự động", `${x.go} đơn, ${n} đơn cần xử lý`, "", null, `Sau khi ${what}. Đơn mới và đơn chưa khớp`);
  return `Đã đối soát lại ${x.go} đơn.`;
}
function rerunGo(x, a, b, all) {
  sheet.classList.remove("wide"); sheet.innerHTML = `<header><h2>Đang đối soát ${x.go} đơn</h2></header><div class="body">${runList()}</div>`; sheet.showModal();
  run(() => { if (sheet.open) sheet.close(); (S.fh[S.shop] || []).forEach(h => h.done = true); const n = cnt(live()); say("Đối soát lại", `${x.go} đơn, ${n} đơn cần xử lý`, "", null, `${dmy(a)} đến ${dmy(b)}, ${all ? "tất cả đơn" : "đơn chưa khớp và đơn có thay đổi"}`); render(true); toast(`Đã đối soát ${x.go} đơn, ${n} đơn cần xử lý.`); });
}
/* file import: template, column mapping, preview with duplicate and error rows, confirm */
const TPL = {oms: ["Mã đơn", "Ngày đặt", "Kênh", "Tổng tiền", "Phương thức thanh toán", "Trạng thái"], bank: ["Ngày giao dịch", "Số tiền vào", "Số tiền ra", "Nội dung", "Mã giao dịch"],
  books: ["Số chứng từ", "Ngày ghi sổ", "Tài khoản", "Nợ", "Có", "Mã đơn"], gateway: ["Mã giao dịch", "Mã đơn", "Ngày thanh toán", "Số tiền", "Phí", "Thực nhận"],
  carrier: ["Mã vận đơn", "Mã đơn", "Ngày giao", "Tiền thu hộ", "Phí", "Ngày trả tiền"], market: ["Mã đơn sàn", "Ngày đặt", "Doanh thu", "Hoa hồng", "Phí thanh toán", "Thực nhận"]};
/* column names as a typical export writes them */
const ALIAS = {"Mã đơn": "Order ID", "Ngày đặt": "Ngày tạo đơn", "Tổng tiền": "Thành tiền", "Phương thức thanh toán": "Hình thức TT", "Trạng thái": "Tình trạng", "Ngày giao dịch": "Ngày GD", "Số tiền vào": "Ghi có",
  "Số tiền ra": "Ghi nợ", "Nội dung": "Diễn giải", "Mã giao dịch": "Số tham chiếu", "Số chứng từ": "Số CT", "Ngày ghi sổ": "Ngày hạch toán", "Tài khoản": "TK", "Nợ": "PS Nợ", "Có": "PS Có", "Ngày thanh toán": "Thời gian TT",
  "Số tiền": "Giá trị GD", "Phí": "Phí dịch vụ", "Thực nhận": "Số tiền nhận", "Mã vận đơn": "Tracking", "Ngày giao": "Ngày giao thành công", "Tiền thu hộ": "COD", "Ngày trả tiền": "Ngày đối soát", "Mã đơn sàn": "Order SN", "Doanh thu": "Giá trị đơn", "Hoa hồng": "Phí cố định sàn"};
const kindOf = c => /^Ngày/.test(c) ? "date" : /tiền|Nợ$|Có$|Phí|Doanh thu|Hoa hồng|Thực nhận|Thu hộ/i.test(c) && c !== "Mã giao dịch" ? "money" : "text";
const SAMPLE = {date: ["03/09/2026", "2026-09-03"], money: ["1.845.614", "1845614"]};
/* pressing Nhập is the confirmation, so the line sits right above that button */
const FILE_OK = '<p class="sub small fileok">Bấm "Nhập" là bạn xác nhận file này của shop và cho phép dùng để đối soát.</p>';
function wizard(k0, choose) {
  const W = {k: k0, step: 1, name: "", map: TPL[k0].map((_, i) => i), fix: ""}, base = cnt(whole());
  const draw = () => {
    const k = W.k, T = TPL[k], src = k === "bank" ? "ngân hàng " + D.shops[S.shop].bank : SRC[k][2], N = k === "books" ? base * 3 : base + 6, again = route()[0] !== "bat-dau" && how(k) && how(k).kind === "file";
    const bar = `<p class="wz">Bước ${W.step}/3 · ${["Chọn file", "Ghép cột", "Xem trước"][W.step - 1]}</p>`;
    const err = '<p class="err" role="alert" hidden></p>';
    const body = W.step === 1 ? `${bar}${choose ? `<label>Nguồn dữ liệu<select class="in" data-src-pick>${used().map(x => `<option value="${x}" ${x === k ? "selected" : ""}>${SRC[x][0]}${S.on[x] ? " (đã có dữ liệu)" : ""}</option>`).join("")}</select></label>` : ""}<label>File CSV hoặc Excel<input class="in" type="file" name="f" accept=".csv,.xlsx,.xls"></label>
        <p class="sub small">Xuất file từ ${esc(src)}. Dùng file mẫu để không phải ghép cột.</p><div><button type="button" class="link" data-tpl>${ic("copy", 15, 2)} Tải file mẫu (.csv)</button></div>
        ${err}<div class="acts"><button class="btn p" data-nx>Tiếp tục</button></div>`
      : W.step === 2 ? `${bar}<p class="sub small">File có ${T.length} cột khác tên với file mẫu. Hệ thống đã gợi ý cột tương ứng, kiểm tra trước khi tiếp tục.</p>
        <div class="wrap"><table class="mapt"><thead><tr><th>Cột trong file</th><th>Trường dữ liệu</th></tr></thead><tbody>${T.map((c, i) => { const s = SAMPLE[kindOf(c)]; return `<tr><td><b>${ALIAS[c] || c}</b>${s ? `<small>${s[0]} → ${s[1]}</small>` : ""}</td><td><select class="in" data-m="${i}">${T.map((x, j) => `<option value="${j}" ${W.map[i] === j ? "selected" : ""}>${x}</option>`).join("")}<option value="-1" ${W.map[i] === -1 ? "selected" : ""}>Bỏ qua cột này</option></select></td></tr>`; }).join("")}</tbody></table></div>
        ${err}<div class="acts"><button class="btn" data-bk>Quay lại</button><button class="btn p" data-nx>Tiếp tục</button></div>`
      : (() => { const ok = N - 3 + (W.fix ? 1 : 0); return `${bar}${kv([["File", esc(W.name)], ["Số dòng", f(N)], ["Hợp lệ", f(ok)], ["Trùng dữ liệu đã có, bỏ qua", "2"], ["Lỗi", W.fix ? "0" : "1"]])}
        <h3 class="grp">Dòng cần xem</h3><div class="box"><div class="line"><div><b>Dòng 17</b><div class="sub small">Trùng mã giao dịch đã nhập</div></div><span class="chip">Bỏ qua</span></div>
        <div class="line"><div><b>Dòng 33</b><div class="sub small">Trùng mã giao dịch đã nhập</div></div><span class="chip">Bỏ qua</span></div>
        <div class="line"><div><b>Dòng 42</b><div class="sub small">Thiếu ${T.find(c => kindOf(c) === "money") ? T.find(c => kindOf(c) === "money").toLowerCase() : "dữ liệu"}</div></div><input class="in num" data-fix inputmode="numeric" placeholder="Nhập để sửa" value="${esc(W.fix)}" aria-label="Sửa dòng 42"></div></div>
        ${err}${FILE_OK}<div class="acts"><button class="btn" data-bk>Quay lại</button><button class="btn p" data-nx>Nhập ${f(ok)} dòng</button></div>`; })();
    sheet.innerHTML = `<header><h2>${choose ? "Tải file lên" : `${again ? "Tải file mới" : "Tải file lên"}: ${SRC[k][0].toLowerCase()}`}</h2><button class="link" data-x>Đóng</button></header><div class="body">${body}</div>`;
    const bad = m => { const p = $(".err", sheet); p.textContent = m; p.hidden = false; };
    $("[data-x]", sheet).onclick = () => { sheet.close(); render(true); };
    const tpl = $("[data-tpl]", sheet); if (tpl) tpl.onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + T.join(",") + "\n"], {type: "text/csv"})); a.download = `mau-${k}.csv`; a.click(); };
    const sp = $("[data-src-pick]", sheet); if (sp) sp.onchange = () => { W.k = sp.value; W.map = TPL[W.k].map((_, i) => i); draw(); };
    sheet.querySelectorAll("[data-m]").forEach(x => x.onchange = () => { W.map[+x.dataset.m] = +x.value; });
    const fx = $("[data-fix]", sheet); if (fx) fx.oninput = () => { W.fix = int(fx.value) ? fx.value : ""; };
    const bk = $("[data-bk]", sheet); if (bk) bk.onclick = () => { W.step--; draw(); };
    $("[data-nx]", sheet).onclick = () => {
      if (W.step === 1) { const fl = $("[name=f]", sheet).files[0]; W.name = fl ? fl.name : `${k}-${D.cutoff.replace(/\//g, "")}.csv`; W.step = 2; return draw(); }
      if (W.step === 2) { const m = W.map.filter(x => x >= 0); if (new Set(m).size < m.length) return bad("Mỗi trường chỉ ghép với một cột."); const miss = T.filter((_, j) => !m.includes(j)); if (miss.length) return bad(`Chưa ghép cột: ${miss.join(", ").toLowerCase()}.`); W.step = 3; return draw(); }
      const ok = N - 3 + (W.fix ? 1 : 0); sheet.close();
      linked(k, {kind: "file", name: W.name}); if (again) (S.fresh[S.shop] = S.fresh[S.shop] || {})[k] = now() + " hôm nay";
      say("Nhập file", `${SRC[k][0]}: ${f(ok)} dòng`, "", route()[0] === "bat-dau" ? WHO.own : null, `${W.name}. Bỏ qua 2 dòng trùng${W.fix ? "" : ", 1 dòng lỗi"}`);
      render(true); toast(`Đã nhập ${f(ok)} dòng.${S.ready && route()[0] !== "bat-dau" ? " " + autoRun("nhập file " + SRC[k][0].toLowerCase()) : ""}`);
    };
  };
  draw(); sheet.classList.add("wide"); if (!sheet.open) sheet.showModal();
}
const CMD = {
  reset() { FMSOnboarding.clearProfile(); reset(); open_("#/bat-dau"); }, run: rerun, ai() { S.aiDown = false; render(true); }, back() { history.length > 1 ? history.back() : open_("#/hom-nay"); },
  allon() { S.how = S.how || {}; used().forEach(k => { if (!S.on[k]) { S.on[k] = true; S.how[k] = k === "bank" ? {kind: isVP() ? "neo" : "file"} : {kind: "api", name: pick(k)[0]}; } }); render(true); },
  link(el) {
    const k = el.dataset.s; S.how = S.how || {};
    if (k === "bank") return ask("Kết nối VPBank", `<p>Chủ tài khoản xác nhận chia sẻ sao kê trong ứng dụng VPBank NEO.</p>${kv([["Dữ liệu", "Giao dịch tiền vào, tiền ra"], ["Quyền", "Chỉ đọc"]])}`, "Xác nhận", () => linked("bank", {kind: "neo"}));
    if (k === "market") {
      const mine = Object.keys(D.shops[S.shop].ch).map(c => CH[c]), opts = ["Shopee", "TikTok Shop", "Lazada"];
      return ask("Kết nối sàn thương mại điện tử", `<fieldset class="pick"><legend>Tài khoản người bán</legend>${opts.map(x => `<label><input type="checkbox" name="v" value="${x}" ${mine.includes(x) ? "checked" : ""}> ${x}</label>`).join("")}</fieldset>${kv([["Dữ liệu", SRC[k][1]], ["Quyền", "Chỉ đọc"]])}`, "Cấp quyền", d => { const v = d.getAll("v"); if (!v.length) return "Chọn ít nhất một sàn."; linked(k, {kind: "api", name: v.join(", ")}); });
    }
    ask(`Kết nối ${SRC[k][0].toLowerCase()}`, `<label>Phần mềm<select class="in" name="v">${pick(k).map(x => `<option>${x}</option>`).join("")}</select></label>${kv([["Dữ liệu", SRC[k][1]], ["Quyền", "Chỉ đọc"]])}`, "Cấp quyền", d => linked(k, {kind: "api", name: d.get("v")}));
  },
  upl(el) { S.how = S.how || {}; wizard(el.dataset.s); },
  upd() {
    const L = used(), row = k => { const h = S.on[k] && how(k), api = h && h.kind !== "file";
      const st = api ? `Tự đồng bộ · lần cuối ${lastSync(k)}` : h ? `File ${RANGE()}${(S.fresh[S.shop] || {})[k] ? ` · tải lúc ${S.fresh[S.shop][k]}` : ""}` : "Chưa có dữ liệu";
      const b = api ? `<button class="btn sm" data-us="${k}">${ic("sync", 15, 2)}Đồng bộ ngay</button>` : `<button class="btn sm" data-uf="${k}">${ic("up", 15, 2)}${h ? "Tải file mới" : "Tải lên"}</button>`;
      return `<div class="line src"><div><b>${SRC[k][0]}</b>${api ? ' <span class="chip g">API</span>' : h ? ' <span class="chip s">File</span>' : ""}<div class="sub small">${st}</div></div><div class="srcact">${b}</div></div>`; };
    sheet.classList.add("wide"); sheet.classList.remove("api");
    sheet.innerHTML = `<header><div><h2>Cập nhật dữ liệu</h2></div><button class="link" data-x>Đóng</button></header>
      <div class="body"><div class="box">${L.map(row).join("")}</div></div>`;
    $("[data-x]", sheet).onclick = () => sheet.close();
    sheet.querySelectorAll("[data-uf]").forEach(b => b.onclick = () => wizard(b.dataset.uf));
    sheet.querySelectorAll("[data-us]").forEach(b => b.onclick = () => { const k = b.dataset.us, h = how(k); (S.sync[S.shop] = S.sync[S.shop] || {})[k] = now() + " hôm nay";
      say("Đồng bộ dữ liệu", SRC[k][0], "", null, `API ${h.kind === "neo" ? "VPBank NEO" : h.name}, không có dòng mới`); toast(`${SRC[k][0]}: không có dữ liệu mới.`); render(true); CMD.upd(); });
    if (!sheet.open) sheet.showModal();
  },
  bot() { S.bot = !S.bot; S.botc = S.botc || {}; render(true); },
  limedit() {
    sheet.classList.remove("wide", "api");
    sheet.innerHTML = `<header><h2>Quy tắc duyệt</h2><button class="link" data-x>Đóng</button></header><div class="body">
      <label>Hạn mức một người duyệt (VND)<input class="in num" data-lim inputmode="numeric" value="${f(limit())}"></label><p class="sub small">Tối đa ${f(MAX)} VND. Khoản trên hạn mức và mọi lần sửa sổ kế toán cần hai người duyệt.</p>
      <div class="acts"><button class="btn" data-x2>Hủy</button><button class="btn p" data-save>Lưu</button></div></div>`;
    const close = () => sheet.close();
    $("[data-x]", sheet).onclick = close; $("[data-x2]", sheet).onclick = close;
    $("[data-save]", sheet).onclick = () => { const n = int($("[data-lim]", sheet).value); if (!n || n > MAX) return toast(`Hạn mức từ 1 đến ${f(MAX)} VND.`);
      if (n !== limit()) { S.lim[S.shop] = n; say("Đổi hạn mức một người duyệt", `${f(n)} VND`, "", WHO.own, "Quy tắc duyệt của cửa hàng"); toast("Đã lưu."); } close(); render(true); };
    if (!sheet.open) sheet.showModal();
  },
  addtask() {
    ownWarned = "";
    ask("Thêm việc", ownForm(), "Thêm việc", q => {
      const bad = ownCheck(q); if (bad) return bad;
      const t = {id: "T" + Date.now(), st: "ok", ...ownValues(q)}; t.rem = dmy(t.due);
      (S.own[S.shop] = S.own[S.shop] || []).push(t); say("Thêm việc", t.name, t.oid); toast("Đã thêm việc.");
    });
  },
  ownopen(el) {
    const t = ownById(el.dataset.id); if (!t) return;
    ask("Đổi trạng thái", `<p><b>${esc(t.name)}</b></p><label>Trạng thái<select class="in" name="s">${Object.keys(OWN_ST).map(l => `<option value="${l}" ${OWN_ST[l] === t.st ? "selected" : ""}>${laneName(l)}</option>`).join("")}</select></label><div><button type="button" class="link" data-rm>Xóa việc này</button></div>`, "Lưu", q => { moveOwn(t.id, q.get("s")); });
    $("[data-rm]", sheet).onclick = e => { const b = e.target; if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = "Bấm lần nữa để xóa"; return; } sheet.close(); removeOwn(t.id); };
  },
  uplpick() { S.how = S.how || {}; uplPick(); },
  apiwin() { S.how = S.how || {}; apiWin(); },
  uplwin() { S.how = S.how || {}; wizard(used().find(k => !S.on[k]) || used()[0], true); },
  /* add data to a linked source: sync now through the API, or upload a file for a missing period */
  add(el) {
    const k = el.dataset.s, h = how(k), api = h && h.kind !== "file", canApi = k !== "bank" || isVP();
    sheet.classList.remove("wide");
    sheet.innerHTML = `<header><h2>Thêm dữ liệu: ${SRC[k][0].toLowerCase()}</h2><button class="link" data-x>Đóng</button></header><div class="body opts">
      ${canApi ? `<button class="opt" data-o="api">${ic("plug", 22)}<span><b>${api ? "Đồng bộ ngay" : k === "bank" ? "Kết nối VPBank NEO" : "Kết nối API"}</b><small>${api ? `Chỉ lấy dữ liệu mới sau ${lastSync(k)}` : "Tự đồng bộ hằng ngày"}</small></span></button>` : ""}
      <button class="opt" data-o="file">${ic("up", 22)}<span><b>Tải file lên</b><small>CSV, Excel</small></span></button></div>`;
    $("[data-x]", sheet).onclick = () => sheet.close();
    sheet.querySelectorAll(".opt").forEach(b => b.onclick = () => { if (b.dataset.o === "file") return wizard(k); sheet.close(); if (!api) return CMD.link({dataset: {s: k}});
      (S.sync[S.shop] = S.sync[S.shop] || {})[k] = now() + " hôm nay"; say("Đồng bộ dữ liệu", SRC[k][0], "", null, `API ${h.kind === "neo" ? "VPBank NEO" : h.name}, không có dòng mới`); toast("Đã đồng bộ. Không có dữ liệu mới."); render(true); });
    sheet.showModal();
  },
  fb() {
    const [r, id] = route(), name = r === "bat-dau" ? "Thiết lập ban đầu" : r === "don" ? `Đơn ${id}` : r === "cai-dat" ? "Tài khoản" : r === "nhat-ky" ? "Nhật ký" : (NAV.find(x => x[0] === r) || [, , "Tổng quan"])[2];
    sheet.innerHTML = `<header><h2>Góp ý &amp; báo lỗi</h2><button class="link" data-x>Đóng</button></header><form class="body" novalidate>
      ${kv([["Màn hình", name], ["Shop", D.shops[S.shop].name], ...(r === "bat-dau" ? [] : [["Vai trò", WHO[S.role].title]])])}
      <div class="pills">${[["ai", "AI trả lời sai"], ["bug", "Lỗi ứng dụng"], ["idea", "Ý tưởng"], ["other", "Khác"]].map(([v, t], i) => `<label class="pill"><input type="radio" name="t" value="${t}" ${i ? "" : "checked"}><span>${t}</span></label>`).join("")}</div>
      <label>Nội dung<textarea class="in" name="m" maxlength="1970" placeholder="Chuyện gì đã xảy ra, bạn mong đợi điều gì"></textarea></label>
      <label>Tên của bạn (không bắt buộc)<input class="in" name="n" maxlength="60" autocomplete="name"></label>
      <p class="err" role="alert" hidden></p><button class="btn p">Gửi góp ý</button></form>`;
    $("[data-x]", sheet).onclick = () => sheet.close();
    $("form", sheet).onsubmit = async e => {
      e.preventDefault(); const f = new FormData(e.target), m = f.get("m").trim(), err = $(".err", sheet), b = $("form .btn", sheet);
      if (m.length < 3) { err.textContent = "Nhập nội dung góp ý."; err.hidden = false; return; }
      b.disabled = true; b.textContent = "Đang gửi…"; err.hidden = true;
      try {
        const res = await fetch("/api/feedback", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({screen: r, shop: S.shop, role: S.role, order: r === "don" && /^ORD-\d{5}$/.test(id || "") ? id : null, name: f.get("n").trim(), message: `[${f.get("t")}] ${m}`})});
        if (!res.ok) throw new Error(res.status);
        sheet.close(); toast("Đã gửi góp ý. Cảm ơn bạn.");
      } catch { b.disabled = false; b.textContent = "Gửi góp ý"; err.textContent = "Chưa gửi được. Kiểm tra mạng rồi thử lại."; err.hidden = false; }
    };
    sheet.showModal(); $("textarea", sheet).focus();
  },
  unlink(el) { const k = el.dataset.s; S.on[k] = false; if (S.how) delete S.how[k]; render(true); }, next() { S.step++; render(); }, prev() { if (!S.step) return showProfile(); S.step--; render(); },
  agecsv() {
    const due = o => o.due || ((o.dates || []).find(d => d[0] === "Hạn thanh toán") || [])[1] || "";
    saveCsv(`tuoi-no-${S.shop}-${isoOf(D.cutoff)}.csv`, [["Đối tác", "Mã đơn", "Ngày đặt", "Hạn trả", "Số ngày quá hạn", "Nhóm tuổi nợ", "Chưa nhận (VND)"],
      ...owedRows().sort((a, b) => owerOf(a).localeCompare(owerOf(b), "vi") || (b.age || 0) - (a.age || 0)).map(o => [owerOf(o), o.id, o.date, due(o), o.age > 0 ? o.age : "", AGES.find(([, fn]) => fn(o))[0], openAmt(o)])]);
    toast("Đã tải báo cáo tuổi nợ.");
  },
  clearOrders() { S.q = S.ch = S.p = ""; S.tab = "all"; render(true); },
  skip() { S.ready = true; open_("#/hom-nay"); },
  first() {
    document.querySelectorAll(".setup button").forEach(b => b.disabled = true);
    const go = $('[data-do="first"]'); go.classList.add("busy"); go.innerHTML = `<span class="spin" aria-hidden="true"></span>Đang đối soát…`;
    run(() => { const x = {}; used().forEach(k => { if (!S.on[k]) x[k] = true; }); S.off[S.shop] = x; say("Đồng ý nguồn dữ liệu", used().filter(k => S.on[k]).map(k => SRC[k][0]).join(", "), "", WHO.own); say("Đối soát lần đầu", `${cnt(whole())} đơn, ${cnt(live())} đơn cần xử lý`, "", BOT, `Dữ liệu ${D.shops[S.shop].from} đến ${D.cutoff}`); S.ready = true; open_("#/hom-nay"); toast(`Đã đối soát ${cnt(whole())} đơn, ${cnt(live())} đơn cần xử lý.`); });
  },
  finish() { S.ready = true; open_("#/hom-nay"); toast("Đã hoàn thành thiết lập."); },
  sales() { toast("Chưa hỗ trợ trong bản demo."); },
  srcall() { S.off[S.shop] = {}; say("Đồng ý tất cả nguồn dữ liệu", ""); render(true); },
  share() {
    ask("Chia sẻ doanh thu với VPBank", `<label>Mục đích<select class="in" name="p"><option>Xem xét hạn mức thấu chi</option><option>Xem xét ứng tiền trước</option></select></label><label>Ngày hết hạn<input class="in" type="date" name="x" value="2027-03-02" min="2026-12-03"></label><p class="sub small">VPBank xem được doanh thu đã xác minh theo kênh, không xem được chi tiết đơn hàng và người mua.</p>`, "Đồng ý chia sẻ", q => {
      const x = q.get("x"); if (!x || x < "2026-12-03") return "Ngày hết hạn phải sau 02/12/2026.";
      S.fin[S.shop] = {purpose: q.get("p"), exp: dmy(x), at: D.cutoff}; say("Đồng ý chia sẻ doanh thu", `${q.get("p")}, tới ${dmy(x)}`); toast("Đã lưu.");
    });
  },
  chop(el) { const d = el.dataset; (S.chop = S.chop || {})[d.k] = !S.chop[d.k]; render(true); },
  chalt(el) { const d = el.dataset; (S.chalt = S.chalt || {})[d.k] = !S.chalt[d.k]; render(true); },
  ckfold() { S.ckshut[S.shop] = !S.ckshut[S.shop]; render(true); },  /* ckshut now means "expanded"; collapsed by default */
  ckopen(el) { S.ck = el.dataset.k; render(true); },
  investigate(el) { window.LIVE?.investigate(el.dataset.k); },
  viewdoc(el) {
    const x = filesOf(byId(el.dataset.k))[+el.dataset.i]; if (!x) return;
    ask(x.kind, `<div class="docv"><span class="chip o">Tệp mẫu</span><h3>${x.kind}</h3>${kv(x.mock.map(([k, v]) => [k, esc(v)]))}<p class="sub small">Tạo từ số liệu của đơn để minh họa, không phải chứng từ thật.</p></div>`, "Đóng", () => {});
  },
  detach(el) {
    const o = byId(el.dataset.k), F = filesOf(o), x = F[+el.dataset.i]; if (!x) return;
    if (x.url) URL.revokeObjectURL(x.url); FILES.set(o.id, F.filter(y => y !== x)); say("Gỡ chứng từ", x.name, o.id); toast("Đã gỡ tệp."); render(true);
  },
  ckgo(el) { const k = el.dataset.k; if (k === "src") return open_("#/ket-noi"); if (k === "fee") { S.jump = "fees"; return open_("#/kenh"); } if (k === "share") { S.sy = "share"; return open_("#/he-thong"); } S.st = k; open_("#/cai-dat"); },
  feeok() { S.feeok[S.shop] = D.cutoff; say("Xác nhận biểu phí đối tác", "", "", null, "Đối chiếu với hợp đồng"); toast("Đã xác nhận biểu phí."); render(true); },
  stab(el) { S[el.dataset.g] = el.dataset.t; route()[0] === "nhat-ky" ? open_("#/he-thong") : render(true); },
  shopsw(el) { if (el.dataset.s !== S.shop) { setShop(el.dataset.s); toast(`Đã chuyển sang ${D.shops[S.shop].name}`); } else $("details.who").open = false; },
  goset() { $("details.who").open = false; open_("#/cai-dat"); },
  mfa() { S.mfa[S.role] = !S.mfa[S.role]; say(S.mfa[S.role] ? "Bật xác thực 2 bước" : "Tắt xác thực 2 bước", ""); render(true); },
  devout(el) { S.dev[S.role] = devs().filter(x => x.id !== +el.dataset.n); say("Đăng xuất thiết bị", ""); toast("Đã đăng xuất thiết bị."); render(true); },
  devall() { S.dev[S.role] = devs().filter(x => x.cur); say("Đăng xuất thiết bị khác", ""); toast("Đã đăng xuất các thiết bị khác."); render(true); },
  pause(el) { const k = el.dataset.s; (S.off[S.shop] = S.off[S.shop] || {})[k] = true; say("Tạm dừng nguồn dữ liệu", SRC[k][0]); toast("Đã tạm dừng."); render(true); },
  resume(el) { const k = el.dataset.s; delete offSrc()[k]; say("Tiếp tục nguồn dữ liệu", SRC[k][0]); toast("Đã bật lại."); render(true); },
  noti(el) { const n = notiOf(), k = el.dataset.n; n[k] = !n[k]; render(true); const b = $(`[data-n="${k}"]`); if (b) b.focus(); },
  feeedit() {
    const rows = D.shops[S.shop].fees, cur = p => ((S.fee[S.shop] || []).filter(x => x.p === p).slice(-1)[0] || rows.find(x => x.p === p)).fee, lo = iso(D.shops[S.shop].from);
    ask("Sửa biểu phí", `<label>Đối tác<select class="in" name="p">${rows.map((r, i) => `<option value="${i}">${r.p}</option>`).join("")}</select></label><p class="sub small" id="fcur"></p>
      <div class="fg2"><label>Phí theo % giá trị đơn<input class="in num" name="r" inputmode="decimal" placeholder="1,5"></label><label>Phí cố định (VND/đơn)<input class="in num" name="x" inputmode="numeric" placeholder="0"></label></div>
      <div class="fg2"><label>Áp dụng từ ngày<input class="in" type="date" name="d" value="2026-12-03" min="${lo}"></label><label>Đến ngày (không bắt buộc)<input class="in" type="date" name="e" min="${lo}"></label></div>
      <label>Nguồn<select class="in" name="s"><option>Hợp đồng</option><option>Thông báo của đối tác</option><option>Nhập tay</option></select></label><p class="note" id="faff"></p>`, "Lưu", q => {
      const r = parseFloat(String(q.get("r")).replace(",", ".")), x = int(q.get("x")), d = q.get("d"), e = q.get("e"), b = rows[+q.get("p")];
      if (!(r >= 0 && r < 30)) return "Nhập phí % từ 0 đến 30."; if (!d) return "Chọn ngày áp dụng."; if (e && e < d) return "Ngày kết thúc phải sau ngày áp dụng.";
      const fee = [`Phí ${String(r).replace(".", ",")}%`, x ? `${f(x)} VND/đơn` : ""].filter(Boolean).join(", "), n = aff(b.p, d, e), src = q.get("s"), old = cur(b.p);
      (S.fh[S.shop] = S.fh[S.shop] || []).push({p: b.p, old, new: fee, from: d, to: e, src, n, who: WHO[S.role].name, t: now()});
      (S.fee[S.shop] = S.fee[S.shop] || []).push({...b, fee, chg: `Áp dụng từ ${dmy(d)}${e ? ` đến ${dmy(e)}` : ""}`, next: d > iso(D.cutoff)});
      say("Sửa biểu phí", `${b.p}: ${old} → ${fee}, từ ${dmy(d)}${e ? ` đến ${dmy(e)}` : ""}`, "", null, `${src}. Ảnh hưởng ${n} đơn`); toast(n ? `Đã lưu. ${n} đơn cần đối soát lại.` : "Đã lưu biểu phí.");
    });
    const fm = $("form", sheet), upd = () => { const e = fm.elements, b = rows[+e.p.value], n = e.d.value ? aff(b.p, e.d.value, e.e.value) : 0;
      $("#fcur").textContent = `Hiện tại: ${cur(b.p)}`; $("#faff").textContent = n ? `Ảnh hưởng ${n} đơn đã có. Đối soát lại sau khi lưu.` : "Chưa có đơn trong khoảng ngày này. Áp dụng cho đơn mới."; };
    fm.addEventListener("input", upd); fm.addEventListener("change", upd); upd();
  },
  chadd() {
    const have = [...Object.keys(D.shops[S.shop].ch).map(c => CH[c]), ...(S.newch[S.shop] || []).map(y => y.c)], opts = ["Website", "Tại quầy", "Shopee", "TikTok Shop", "Lazada", "Facebook"].filter(y => !have.includes(y));
    ask("Thêm kênh bán", `<label>Kênh<select class="in" name="c">${opts.map(y => `<option>${y}</option>`).join("")}</select></label><label>Nguồn dữ liệu đơn hàng<select class="in" name="s"><option>Phần mềm bán hàng</option><option>Sàn thương mại điện tử</option><option>Tải file lên</option></select></label>`, "Thêm kênh", q => {
      (S.newch[S.shop] = S.newch[S.shop] || []).push({c: q.get("c"), s: q.get("s")}); say("Thêm kênh bán", `${q.get("c")}, nguồn ${q.get("s").toLowerCase()}`); toast("Đã thêm kênh bán.");
    });
  },
  invite() {
    ask("Mời nhân viên", `<label>Họ tên<input class="in" name="n" maxlength="60" autocomplete="off"></label><label>Số điện thoại hoặc email<input class="in" name="c" maxlength="80" autocomplete="off"></label>
      <label>Vai trò<select class="in" name="r"><option value="acc">Kế toán</option><option value="mgr">Quản lý</option><option value="view">Người xem</option></select></label>`, "Gửi lời mời", q => {
      const n = q.get("n").trim(), c = q.get("c").trim();
      if (n.length < 2) return "Nhập họ tên."; if (!/^(\+?\d[\d ]{8,}|[^@\s]+@[^@\s]+\.[^@\s]+)$/.test(c)) return "Nhập số điện thoại hoặc email hợp lệ.";
      (S.mem[S.shop] = S.mem[S.shop] || []).push({name: n, role: q.get("r")}); say("Mời nhân viên", `${n}, ${{acc: "Kế toán", mgr: "Quản lý", view: "Người xem"}[q.get("r")]}`); toast("Đã gửi lời mời.");
    });
  },
  unshare() { delete S.fin[S.shop]; say("Ngừng chia sẻ doanh thu", ""); render(true); }};

function setShop(v) { S.shop = v; keepView(); S.tab = "issue"; S.q = S.ch = S.p = ""; S.on = {}; S.how = {}; S.step = 0; route()[0] === "don" ? open_("#/hom-nay") : render(); }
document.addEventListener("submit", e => {
  if (e.target.classList.contains("askf")) { e.preventDefault(); const q = e.target.elements.q.value.trim(), o = byId(e.target.dataset.oid); if (q) askAI(o, q, topic(o, q)); return; }
});
/* ---------- events ---------- */
document.addEventListener("click", e => { const m = $("details.who[open]"); if (m && (!m.contains(e.target) || e.target.closest(".menu [role^=menuitem]"))) m.open = false; });
document.addEventListener("click", e => {
  const el = e.target.closest("[data-act],[data-do],[data-src],[data-tab],[data-wt],[data-ask],[data-go],[data-chf],[data-debtor],[data-lf],[data-kt]"); if (!el || sheet.contains(el)) return;
  if (el.dataset.kt) { S.kt = el.dataset.kt; return render(true); }
  const d = el.dataset;
  if (d.act) { const a = S.acts[d.k], m = $(`[data-msg="${d.k}"]`); if (m) a.msg = m.value;
    if (d.act === "yes") { const q = x => $(`[data-${x}="${d.k}"]`); if (q("asg")) { a.asg = q("asg").value; a.due = q("due").value || dueOf(a); a.tname = q("tname").value.trim() || a.name; if (q("chan")) a.chan = q("chan").value; } } DO[d.act](a, byId(a.oid)); }
  else if (d.do) {
    if (d.do === "reset" && !confirm("Đặt lại dữ liệu demo của " + D.shops[S.shop].name + "? Thao tác này sẽ xóa các thay đổi đã thử.")) return;
    CMD[d.do](el);
  }
  else if (d.src) {
    if (route()[0] === "bat-dau") S.on[d.src] = !S.on[d.src];
    else { const s = S.off[S.shop] = S.off[S.shop] || {}; s[d.src] = !s[d.src]; say(s[d.src] ? "Tắt nguồn dữ liệu" : "Đồng ý nguồn dữ liệu", SRC[d.src][0]); }
    render(true); const b = $(`[data-src="${d.src}"]`); if (b) b.focus();
  }
  else if (d.wt) { S.jump = "lane-" + d.wt; open_("#/viec"); }
  else if (d.ask) { const o = byId(route()[1]); askAI(o, QS(o).find(x => x[1] === d.ask)[0], d.ask); }
  else if (d.chf) { e.preventDefault(); S.ch = d.chf; S.tab = "all"; S.q = S.p = ""; open_("#/don-hang"); }
  else if (d.debtor) { e.preventDefault(); S.p = d.debtor; S.tab = "short"; S.q = S.ch = ""; open_("#/don-hang"); }
  else if (d.lf) { S.lf = d.lf; render(true); }
  else if (d.tab) { S.tab = d.tab; if (route()[0] !== "don-hang") { S.q = S.ch = S.p = ""; open_("#/don-hang"); } else render(true); }
  else if (d.go && !e.target.closest("a")) location.hash = "#/don/" + d.go + (d.a ? "/" + d.a : "");
});
document.addEventListener("input", e => { if (e.target.dataset.set === "q") { S.q = e.target.value;
    if (S.q.trim() && S.tab !== "all") {
      S.tab = "all";
      document.querySelectorAll("[data-tab]").forEach(b => {
        if (["refund","short","mapping"].includes(b.dataset.tab)) b.remove();
        else b.setAttribute("aria-selected", String(b.dataset.tab==="all"));
      });
    }
    $("#list").innerHTML = listHtml(); } });
document.addEventListener("change", e => {
  const d = e.target.dataset, v = e.target.value;
  if (d.early) { S.acts[d.early].early = e.target.checked; return; }
  if (d.msg) { Object.assign(S.acts[d.msg], {msg: v, own: true}); return; }
  if (!d.set || d.set === "q") return;
  if (d.set === "ai") { S.aiDown = e.target.checked; render(true); }
  else if (d.set === "role") { S.role = v; keepView(); render(true); }
  else if (d.set === "shop") setShop(v);
  else if (d.set === "alt") { S.alt[S.shop] = v; say("Chỉ định người duyệt thứ hai", v || "Bỏ chỉ định", "", null, "Áp dụng khi shop không có kế toán"); toast("Đã lưu."); render(true); }
  else if (d.set === "ord") { S.ord[S.shop] = v; say("Đổi quy tắc duyệt", ORD[v][0], "", WHO.own, "Quy tắc duyệt của cửa hàng"); toast("Đã lưu."); render(true); }
  else if (d.set === "ch") { S.ch = v; render(true); }
  else if (d.set === "lim") { const n = int(v); if (!n || n > MAX) toast(`Hạn mức từ 1 đến ${f(MAX)} VND.`); else if (n !== limit()) { S.lim[S.shop] = n; say("Đổi hạn mức một người duyệt", `${f(n)} VND`, "", WHO.own, "Quy tắc duyệt của cửa hàng"); toast("Đã lưu."); } render(true); }
  else { S[d.set] = v; $("#list").innerHTML = listHtml(); }
});
addEventListener("hashchange", () => { if (route()[0] !== "bat-dau") S.ready = true; render(); $("#main").focus({preventScroll: true}); });
if (route()[0] !== "bat-dau") S.ready = true;
render();
