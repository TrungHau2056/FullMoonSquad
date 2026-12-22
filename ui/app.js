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
const RCN = {"IN_TRANSIT":["Tiền đang về, còn trong hạn","in_transit",""],"FEE_NOT_ACCRUED":["Sổ chưa ghi phí cổng thanh toán","accounting","merchant_finance"],"FEE_OVERCHARGE":["Đối tác thu phí cao hơn hợp đồng","at_risk","payment_ops"],"STALE_FEE_SCHEDULE":["Sổ đang dùng biểu phí cũ","accounting","merchant_finance"],"SETTLEMENT_LATE":["Đối tác trả tiền trễ hạn","at_risk","payment_ops"],"REFUND_NOT_SYNCED":["Đã hoàn tiền cho khách nhưng sổ chưa ghi","accounting","merchant_finance"],"COD_NOT_REMITTED":["Hãng vận chuyển đã thu tiền nhưng chưa trả shop","at_risk","carrier_ops"],"TRANSFER_UNMATCHED":["Tiền đã vào tài khoản nhưng chưa biết của đơn nào","unapplied","bank_recon"],"DUPLICATE_CAPTURE":["Khách bị trừ tiền 2 lần cho 1 đơn","excess","payment_ops"],"PARTIAL_PAYMENT":["Khách mới trả một phần","at_risk","merchant_finance"],"PLATFORM_SUBSIDY_MISSING":["Sổ chưa ghi tiền sàn trợ giá","accounting","merchant_finance"],"COMMISSION_NOT_ACCRUED":["Sổ chưa ghi hoa hồng sàn","accounting","merchant_finance"],"PROVIDER_HOLD":["Đối tác đang giữ tiền, chưa trả","at_risk","payment_ops"],"SHIPPING_OMITTED":["Đối tác trả thiếu tiền ship khách đã trả","at_risk","payment_ops"],"CHARGEBACK":["Khách khiếu nại thẻ, ngân hàng đã trừ tiền","realized","payment_ops"],"CANCEL_NOT_REFUNDED":["Đơn đã hủy nhưng chưa hoàn tiền cho khách","excess","merchant_finance"],"ORDER_MAPPING_ERROR":["Tiền bị ghi vào nhầm đơn","allocation","payment_ops"],"FALSE_PAYMENT_SUCCESS":["Máy POS báo đã thu nhưng tiền không về","at_risk","payment_ops"],"CASH_DRAWER_SHORT":["Tiền mặt cuối ca bị thiếu","realized","store_ops"],"WITHHOLDING_NOT_ACCRUED":["Sổ chưa ghi khoản sàn khấu trừ","accounting","merchant_finance"],"PAYOUT_NETTING":["Sàn phạt giao trễ dù đơn giao đúng hạn","at_risk","marketplace_ops"]};
const LOSS = {in_transit: "Chưa mất tiền, chỉ cần chờ", accounting: "Không mất tiền, chỉ cần sửa sổ", at_risk: "Có thể mất tiền nếu không đòi", unapplied: "Tiền đã về, chỉ cần gắn đúng đơn", excess: "Shop đang giữ tiền của khách", realized: "Tiền đã bị trừ", allocation: "Tổng tiền đúng nhưng ghi sai đơn"};
const OWNR = {merchant_finance: "kế toán", payment_ops: "kế toán, làm việc với cổng thanh toán", carrier_ops: "kế toán, làm việc với hãng vận chuyển", bank_recon: "kế toán, đối chiếu sao kê ngân hàng", store_ops: "quản lý cửa hàng", marketplace_ops: "kế toán, khiếu nại với sàn"};
const rcLine = o => { const n = o.rc && RCN[o.rc]; return n ? `<p class="rcl small">Nguyên nhân: <b>${n[0]}</b> <code title="Mã theo danh mục nguyên nhân của đề">${o.rc}</code><br>${LOSS[n[1]]}${n[2] ? `. Người xử lý: ${OWNR[n[2]]}.` : "."}</p>` : ""; };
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
  mark: '<circle cx="12" cy="12" r="9"/><path d="M8 12.300l2.800 2.800L16 9.500"/>', clock: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>'};
const ic = (n, s = 20, w = 1.8) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]}</svg>`;
const logo = p => `<i class="pt" aria-hidden="true">${p === "Tiền mặt" ? ic("cash") : p === "Chuyển khoản" ? ic("bank") : p === "TikTok Shop" ? "TikTok" : p}</i>`;

/* ---------- state ---------- */
let S;
function reset() {
  S = {role: "own", shop: "MCH-018", ready: false, step: 0, on: {}, aiDown: false, tab: "issue", wt: "", q: "", ch: "", p: "", log: [], off: {}, fin: {}, acts: {}, rec: {}, lim: {}, ask: {}, how: {}, st: "profile", fresh: {}, fee: {}, mem: {}, noti: {}, auth: true, mfa: {}, dev: {}, feeok: {}, ck: "", ckshut: {}, sy: "store", chat: {}, sync: {}, fh: {}, newch: {}, alt: {}, ord: {}, pick: {}, lf: "all", chg: {}, jump: ""};
  for (const o of D.orders) for (const a of o.acts || []) S.acts[o.id + a.id] = {...a, oid: o.id, st: "p1", by: []};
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
const END = ["rej", "cancel", "closed"];
const offSrc = () => S.off[S.shop] || {};
const limit = () => S.lim[S.shop] || MAX;
const used = () => Object.keys(SRC).filter(k => ["oms", "bank", "books"].includes(k) || whole().some(o => o.src === k));
const noData = o => { const x = offSrc(); return !!(x.oms || x.bank || x[o.src] || (x.books && o.state === "issue" && o.exp === 0)); };
/* money still open: rule result minus what was recovered or written off */
const openAmt = o => { const r = S.rec[o.id] || 0; return o.exp >= 0 ? o.exp - r : o.exp + r; };
const ended = o => { const a = actsOf(o); return a.length > 0 && a.every(x => END.includes(x.st)); };
const isShut = o => ended(o) && actsOf(o).some(x => x.st !== "rej");
const isDrop = o => ended(o) && !isShut(o);
const live = () => whole().filter(o => o.state === "issue" && !noData(o) && !ended(o));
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
  if (a.kind === "book" || a.kind === "loss") return {two: true, why: "áp dụng cho mọi việc liên quan đến sổ kế toán"};
  const single = a.kind !== "claim" || ["Khách hàng", "Cửa hàng"].includes(a.to), shop = byId(a.oid).shop;
  const sum = single ? a.amt : Object.values(S.acts).filter(x => byId(x.oid).shop === shop && x.kind === "claim" && x.to === a.to && !["rej", "cancel"].includes(x.st)).reduce((t, x) => t + x.amt, 0);
  if (a.amt > limit()) return {two: true, why: `trên ${f(limit())} VND`};
  if (sum > limit()) return {two: true, why: `tổng yêu cầu gửi ${a.to} là ${f(sum)}, trên ${f(limit())} VND`};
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
const stOf = a => third(a) ? ["Chờ người duyệt thay đồng ý", "o"] : a.st === "p2" && a.by.includes("own") ? ["Chờ kế toán đồng ý", "o"] : a.st === "p1" && free() ? ["Chờ tạo việc", "o"] : ST[a.st];
const ordPick = (v, dis, inForm) => Object.entries(ORD).map(([k, [t, d]]) => `<label class="line ordp"><input type="radio" name="ord" ${inForm ? "" : 'data-set="ord"'} value="${k}" ${k === v ? "checked" : ""} ${dis ? "disabled" : ""}><div><b>${t}</b><div class="sub small">${d}</div></div></label>`).join("");
const ST = {p1: ["Chờ kế toán tạo việc", "o"], p2: ["Chờ chủ shop đồng ý", "o"], back: ["Chờ kế toán trả lời", "o"], ok: ["Chưa làm", "s"], track: ["Đã gửi, chờ phản hồi", "s"], part: ["Đã thu một phần", "o"],
  no: ["Đối tác từ chối", "r"], wait: ["Chờ xác nhận hoàn tiền", "s"], rej: ["Đã bỏ đề xuất", "n"], cancel: ["Tiền đã về", "g"], closed: ["Hoàn tất", "g"]};
const chip = ([t, c]) => `<span class="chip ${c}">${t}</span>`;
const lead = o => ["p2", "back", "no", "part", "p1", "ok", "track", "wait"].map(s => actsOf(o).find(x => x.st === s)).find(Boolean);
function status(o) {
  if (noData(o)) return ["Thiếu dữ liệu", "n"];
  if (o.state === "ok") return ["Đã khớp", "g"];
  if (o.state === "wait") return ["Đang về", "s"];
  return isShut(o) ? ["Hoàn tất", "g"] : isDrop(o) ? ["Đã từ chối", "n"] : stOf(lead(o));
}
const diff = o => {
  if (noData(o)) return "—";
  if (S.tab === "refund") return "Hoàn " + f(sumOf(actsOf(o).filter(activeRefund),a=>a.amt));
  if (o.rc === "ORDER_MAPPING_ERROR" && !ended(o)) return "Kiểm tra mã đơn";
  const v = openAmt(o); return v > 0 ? `<span class="neg">Thiếu ${f(v)}</span>` : v < 0 ? `<span class="warn">Thừa ${f(v)}</span>` : '<span class="sub">0</span>'; };
const nextOf = o => noData(o) || o.state === "ok" || ended(o) ? "" : o.state === "wait" ? `Dự kiến ${o.due.slice(0, 5)}` : lead(o).name;

/* Keep demo identity separate from the fixture actors, orders and merchant IDs. */
const profileRole = profile => profile.role === "owner" ? "own" : "acc";
const enter = profile => { S.profile = profile; S.role = profileRole(profile); };
function showProfile() {
  FMSOnboarding.mount({
    force: !!S.profile,
    initialProfile: S.profile,
    onFeedback() { sheet.inert = false; CMD.fb(); }, // the onboarding overlay makes the page inert; keep the feedback sheet usable
    onLogin() { open_("#/dang-nhap"); },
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
const NAV = [["hom-nay", "home", "Tổng quan"], ["don-hang", "list", "Đơn hàng", "Đơn"], ["viec", "todo", "Việc cần làm", "Việc"], ["kenh", "shop", "Kênh bán", "Kênh"], ["dong-tien", "cash", "Dòng tiền"], ["ket-noi", "plug", "Kết nối dữ liệu", "Kết nối"], ["he-thong", "set", "Hệ thống"]];
const route = () => { const [a, b, c] = location.hash.replace(/^#\/?/, "").split("/"); return [a || (S.ready ? "hom-nay" : "bat-dau"), b, c]; };
const queue = () => shopActs().filter(mine).sort(arank);
const todoN = () => shopActs().filter(a => a.st === "ok" && S.role === asgOf(a)).length;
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
    <label>Shop <select data-set="shop">${Object.entries(D.shops).map(([k, s]) => opt(k, s.name, S.shop)).join("")}</select></label>
    ${setup || route()[0] === "dang-nhap" ? "" : `<label><input type="checkbox" data-set="ai" ${S.aiDown ? "checked" : ""}> Giả lập AI lỗi</label>`}${early()}
    ${setup ? '<button data-do="skip">Bỏ qua thiết lập</button>' : ""}<button data-do="reset">Đặt lại demo</button>`;
  const login = !S.auth || route()[0] === "dang-nhap", w = displayUser(), s = D.shops[S.shop], cur = route()[0], N = {viec: [todoN(), "việc"], "don-hang": [mineN(), "đơn chờ bạn duyệt"]}, bare = setup || login || S.role === "rm";
  $("#head").innerHTML = `<a class="brand" href="#/${login ? "dang-nhap" : setup ? "bat-dau" : "hom-nay"}">${ic("mark", 28, 2)}<span>Đối soát doanh thu</span></a>${login ? "" : `<div class="shop"><b>${esc(S.profile.companyName)}</b><span>Mẫu · ${esc(s.name)} · ${S.shop}</span></div>`}
    ${login ? "" : `<details class="who"><summary aria-label="Tài khoản"><i>${w.ini}</i><div><b>${w.name}</b><span>${w.title}</span></div></summary><div class="menu" role="menu">
      <div class="mhead"><i class="av">${w.ini}</i><div><b>${w.name}</b><span>${w.title}</span></div></div>
      ${S.role === "rm" && !setup ? "" : `<div class="msec"><span class="mlab">Cửa hàng</span>${Object.entries(D.shops).map(([k, x]) => `<button role="menuitemradio" aria-checked="${k === S.shop}" data-do="shopsw" data-s="${k}"><i class="sav">${esc(x.name[0])}</i><span><b>${esc(x.name)}</b><small>${x.type} · ${k}</small></span>${k === S.shop ? ic("ok", 16, 2.4) : ""}</button>`).join("")}</div>`}
      <div class="msec">${setup || S.role === "rm" ? "" : `<button role="menuitem" data-do="goset">${ic("user", 18)}Tài khoản</button><a role="menuitem" href="#/he-thong">${ic("set", 18)}Cài đặt cửa hàng</a><a role="menuitem" href="#/nhat-ky">${ic("log", 18)}Nhật ký</a>`}<button role="menuitem" data-do="fb">${ic("msg", 18)}Gửi góp ý</button></div>
      <div class="msec"><button role="menuitem" data-do="logout">${ic("out", 18)}Đăng xuất</button></div></details>`}`;
  $("#shell").classList.toggle("bare", bare);
  $("#nav").hidden = bare;
  $("#nav").innerHTML = NAV.map(([k, i, t, m]) => `<a href="#/${k}" data-k="${k}" ${cur === k || (k === "don-hang" && cur === "don") || (k === "he-thong" && cur === "nhat-ky") ? 'aria-current="page"' : ""}>${ic(i)}<span class="lf">${t}</span><span class="ls">${m || t}</span>${N[k] && N[k][0] ? `<span class="badge" aria-label="${N[k].join(" ")}">${N[k][0]}</span>` : ""}</a>`).join("");
}
function render(keep) {
  if (S.auth && !S.profile && route()[0] !== "dang-nhap") return showProfile();
  frame(); S.botc = S.botc || {}; botPanel(); document.body.classList.toggle("botopen", !!S.bot && !$("#bot").hidden); const fb = $("#fb"); fb.innerHTML = `${ic("msg", 18, 1.8)}<span>Góp ý</span>`; fb.classList.toggle("low", ["bat-dau", "dang-nhap"].includes(route()[0]) || S.role === "rm");
  const [a, b, c] = route(), V = {"bat-dau": setupView, "hom-nay": home, viec: work, "don-hang": ordersView, kenh: channels, "dong-tien": cashflow, "ket-noi": connView, "he-thong": () => settings("sys"), "nhat-ky": () => settings("sys", "log"), "cai-dat": () => settings("acc"), don: () => detail(b)};
  $("#main").innerHTML = a === "dang-nhap" || !S.auth ? loginView() : a === "bat-dau" ? setupView() : S.role === "rm" ? bankView() : (V[a] || home)();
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
const ordSetup = () => `<h2 class="runh">Ai được duyệt việc?</h2><div class="box">${ordPick(S.pick[S.shop] || ord())}</div><p class="sub small">Đổi lại được trong Cài đặt cửa hàng.</p>`;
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
      ${ordSetup()}
      <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="first">Bắt đầu đối soát</button></div>`
    : "";
  return `<div class="setup"><div class="obar"><div class="obh"><b>Thiết lập cửa hàng</b><span>Bước ${step}/${B.length} · ${B[step - 1]}</span></div><div class="ckbar" role="progressbar" aria-valuemin="0" aria-valuemax="${B.length}" aria-valuenow="${step}"><i style="width:${(step) / B.length * 100}%"></i></div></div>
    <section class="card big">${body}</section></div>`;
}
/* ---------- home ---------- */
const actRow = a => { const o = byId(a.oid); return `<button class="row" data-go="${o.id}" data-a="${a.id}">${logo(o.p)}<span class="t">${a.name}${o.pr === "P0" && a.kind !== "book" ? '<span class="chip r">Ưu tiên</span>' : ""}${lateTask(a) ? '<span class="chip r">Trễ hạn</span>' : ""}</span><span class="a num">${f(a.amt)}</span><span class="d">${o.id} · ${["p1", "p2", "back", "rej"].includes(a.st) ? (o.short || o.p) : `${WHO[asgOf(a)].name} · hạn ${dmy(dueOf(a))}`}</span><span class="e">${chip([stepChip(a), ST[a.st][1]])}</span></button>`; };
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
const actionable = o => o.state === "issue" && !noData(o) && !ended(o);
const missingMoney = o => actionable(o) && openAmt(o) > 0;
const activeRefund = a => a.kind === "refund" && !END.includes(a.st);
const cashOrder = o => o.p === "Tiền mặt";
const sumOf = (rows, value) => rows.reduce((sum, row) => sum + value(row), 0);
const onlineScope = () => window.API_BRIDGE?.system?.online_only;
function scopeText() {
  if (onlineScope()) return S.shop === "MCH-015" ? "Chỉ minh họa đơn tại quầy ORD-00219" : "Chỉ đơn trực tuyến";
  return Object.keys(D.shops[S.shop].ch).map(k => CH[k]).join(" · ");
}
/* A task is late when its due date, or the partner's reply date, is before the data cut-off (the demo's "today"). */
const lateTask = a => a.st === "ok" ? dueOf(a) < isoOf(D.cutoff) : ["track", "part", "no", "wait"].includes(a.st) && (a.esc > 0 || (!!a.rem && isoOf(a.rem) < isoOf(D.cutoff)));
/* Overview shows how far the work has got; the tasks themselves live in Việc cần làm. Dropped proposals are not counted. */
function progress() {
  const A = shopActs().filter(a => a.st !== "rej"), of = (...st) => A.filter(a => st.includes(a.st)), n = A.length, me = todoN();
  const ask = of("p1", "p2", "back"), todo = of("ok"), wait = of("track", "part", "no", "wait"), done = of("closed", "cancel"), late = A.filter(lateTask), ap = mineN();
  const next = todo.map(dueOf).sort()[0], G = [["pg4", "Chờ duyệt", ask, "apv"], ["pg3", "Cần làm", todo, "lam"], ["pg2", "Chờ kết quả", wait, "cho"], ["pg1", "Đã xong", done, "xong"]];
  return `<section class="card prog"><header><h2>Tiến độ công việc</h2>${n ? `<span class="chip ${late.length ? "r" : "g"}">${late.length ? `${late.length} việc trễ hạn` : "Không có việc trễ hạn"}</span>` : ""}</header>
    ${n ? `<p class="pgt"><b class="num">${done.length}/${n}</b> việc đã xong${next ? ` · Hạn gần nhất ${dmy(next)}` : ""}</p>
    <div class="pgb" aria-hidden="true">${[...G].reverse().filter(g => g[2].length).map(g => `<i class="${g[0]}" style="flex:${g[2].length}"></i>`).join("")}</div>
    <div class="pgs">${G.map(([c, t, l, w]) => `<button class="${c}" data-${w === "apv" ? "tab" : "wt"}="${w}"><span>${t}</span><b class="num">${l.length}</b></button>`).join("")}</div>` : '<p class="sub">Chưa có việc nào.</p>'}
    <div class="pgf">${ap ? `<button class="btn p" data-tab="apv">Duyệt ${ap} đơn</button>` : ""}<a class="btn ${ap ? "" : "p"}" href="#/viec">Mở Việc cần làm</a><span class="sub small">${me ? `${me} việc giao cho bạn` : "Chưa có việc giao cho bạn"}</span></div></section>`;
}
function home() {
  const all = whole(), L = live(), wait = all.filter(o => o.state === "wait" && !noData(o));
  const ok = cnt(all.filter(fine)), miss = cnt(all.filter(noData));
  const short = sumOf(L, o => Math.max(0,openAmt(o))), over = sumOf(L, o => Math.max(0,-openAmt(o)));
  const pending = shopActs().filter(a => !END.includes(a.st)).sort(arank);
  const refunds = pending.filter(activeRefund), totalRefund = sumOf(refunds,a=>a.amt);
  const hasReview = L.some(o => o.rc === "ORDER_MAPPING_ERROR" || o.rc === "TRANSFER_UNMATCHED");
  const summary = short ? "Tiền thiếu cần kiểm tra" : hasReview ? "Kiểm tra phân bổ" : "Đơn cần kiểm tra";
  const owedByCustomers = sumOf(L.filter(o=>o.cust),o=>Math.max(0,openAmt(o)));
  const amount = short ? vnd(short) : cnt(L)+" đơn";
  const checked = all.filter(o=>!noData(o));
  const noncash = checked.filter(o=>!cashOrder(o));
  // Some mappings have an indicative amount but no unique contractual net.
  const netByOrder = o => {
    const row = window.API_BRIDGE?.findings[o.id];
    return row ? row.contractual_net_vnd : o.net;
  };
  const confirmed = noncash.filter(o=>netByOrder(o)!=null);
  const received = sumOf(noncash,o=>o.got || 0);
  const waiting = sumOf(wait,o=>o.net || 0);
  return `<div class="hi"><div><h1>Tổng quan</h1><p class="sub">${scopeText()} · Đến hết ${D.cutoff}</p></div><button class="btn sm" data-do="upd">${ic("sync",16,2)}Cập nhật dữ liệu</button></div>
    ${miss?`<div class="note w">${miss} đơn thiếu dữ liệu, chưa tính vào kết quả. <a class="link" href="#/ket-noi">Kiểm tra nguồn</a></div>`:""}
    <section class="card balance">
      <header><h2>${cnt(checked)} đơn đã đối soát</h2><button class="link" data-tab="all">Xem tất cả đơn →</button></header>
      <div class="tiles money-tiles">
        ${refunds.length?`<button class="tile refund" data-tab="refund"><span>Hoàn tiền khách</span><b class="num">${vnd(totalRefund)}</b><small>${refunds.length} yêu cầu chưa hoàn tất · Giữ thừa sau phí ${vnd(over)}</small></button>`:""}
        <button class="tile b" data-tab="${short ? "short" : "issue"}"><span>${summary}</span><b class="num">${amount}</b><small>${short?`${cnt(L.filter(missingMoney))} đơn thiếu${owedByCustomers?" · Khách còn nợ "+vnd(owedByCustomers):""}`:hasReview?"Tiền đã về, cần kiểm tra mã đơn":"Xem chi tiết từng đơn"}</small></button>
        <button class="tile c" data-tab="wait"><span>Đang về trong hạn</span><b class="num">${vnd(waiting)}</b><small>${cnt(wait)} đơn · Chưa cần đòi tiền</small></button>
        ${refunds.length?"":`<button class="tile" data-tab="ok"><span>Đã khớp</span><b class="num">${ok} đơn</b><small>Xem đơn đã kiểm tra xong</small></button>`}
      </div>
      <div class="review-links"><button class="link" data-tab="issue">Xem ${cnt(L)} đơn cần xử lý →</button>
        ${hasReview?'<button class="link" data-tab="mapping">Kiểm tra đơn ghép nhầm →</button>':""}</div>
      ${checked.every(o=>o.id) && checked.length ? `<details class="breakdown"><summary>So tiền phải về với đã nhận</summary>
        ${kv([["Phải nhận sau phí · "+confirmed.length+" đơn xác định được",vnd(sumOf(confirmed,netByOrder))],["Đã nhận theo dữ liệu nguồn",vnd(received)],["Đơn trả tiền mặt · theo dõi qua kiểm quỹ",cnt(checked.filter(cashOrder))+" đơn"],["Đã khớp hoặc xử lý xong",ok+" đơn"]])}
        <p class="sub small">Hai tổng trên không gồm tiền mặt. Số đã nhận có thể gồm khoản thu trùng. Các khoản đang về, tiền của khách và tiền thiếu được kiểm tra riêng từng đơn.</p>
      </details>`:""}
    </section>
    ${progress()}
    ${chTable()}${checklist()}`;
}
/* per channel: match rate, fee, payout time, receivables; a row opens the orders of that channel */
function chTable() {
  const s = D.shops[S.shop], all = whole().filter(o => !noData(o));
  const rows = Object.entries(s.ch).map(([c, m]) => { const r = all.filter(o => o.ch === c), n = cnt(r), ok = cnt(r.filter(fine)), debt = r.filter(o => o.state === "issue" && !ended(o) && openAmt(o) > 0).reduce((t, o) => t + openAmt(o), 0); return `<tr data-chf="${c}"><td><a href="#/don-hang" data-chf="${c}">${CH[c]}</a></td><td class="num">${n}</td><td class="num">${n ? pct(ok / n) : "Chưa có"}</td><td class="num">${pct(m.fee)}</td><td class="num">${String(m.days).replace(".", ",")} ngày</td><td class="num${debt ? " neg" : ""}">${f(debt)}</td></tr>`; }).join("");
  return `<section class="card"><header><h2>Theo kênh bán</h2><a class="link" href="#/kenh">Chi tiết</a></header><div class="wrap"><table class="cht"><thead><tr><th>Kênh</th><th class="num">Đơn</th><th class="num">Tỷ lệ khớp</th><th class="num">Phí</th><th class="num">Tiền về sau</th><th class="num">Tiền còn thiếu</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}

/* ---------- work list: approved tasks to carry out and partners to follow up; approving happens on the order (Đơn hàng › Chờ duyệt) ---------- */
const WT = {lam: ["Cần làm", a => a.st === "ok"], cho: ["Chờ kết quả", a => ["track", "part", "no", "wait"].includes(a.st)], xong: ["Đã xong", a => END.includes(a.st)]};
function work() {
  const A = shopActs().sort((a, b) => Number(lateTask(b)) - Number(lateTask(a)) || arank(a, b)), n = k => A.filter(WT[k][1]).length, t = WT[S.wt] ? S.wt : !n("lam") && n("cho") ? "cho" : "lam", r = A.filter(WT[t][1]), ap = whole().filter(asking).length;
  const none = {lam: "Không có việc cần làm.", cho: "Chưa có yêu cầu nào được gửi.", xong: "Chưa có việc nào xong."}[t];
  return `<div class="hi"><h1>Việc cần làm</h1></div>${ap ? `<div class="note w">${ap} đơn đang chờ duyệt, duyệt xong mới thành việc. <button class="link" data-tab="apv">Xem đơn chờ duyệt</button></div>` : ""}
    <section class="card"><div class="tabs" role="tablist">${Object.keys(WT).map(k => `<button role="tab" aria-selected="${t === k}" data-wt="${k}">${WT[k][0]}<em>${n(k)}</em></button>`).join("")}</div>
    <div class="rows">${r.map(actRow).join("") || `<div class="empty"><p>${none}</p></div>`}</div></section>`;
}

/* ---------- orders ---------- */
const TABS = {
  issue: ["Cần xử lý", actionable],
  apv: ["Chờ duyệt", asking],
  short: ["Thiếu tiền", missingMoney],
  mapping: ["Ghép đơn", o=>actionable(o) && ["ORDER_MAPPING_ERROR","TRANSFER_UNMATCHED"].includes(o.rc)],
  refund: ["Hoàn khách", o => actionable(o) && o.id && actsOf(o).some(activeRefund)],
  wait: ["Đang về", o => o.state === "wait" && !noData(o)],
  ok: ["Hoàn tất", fine], all: ["Tất cả", () => true]
};
/* in Chờ duyệt, the proposal to open is the one waiting for this user */
const leadOf = o => S.tab === "apv" && actsOf(o).find(mine) || lead(o);
function rowsNow() {
  const q = S.q.trim().toLowerCase();
  return inShop().filter(o => TABS[S.tab][1](o) && (!S.ch || o.ch === S.ch) && (!S.p || o.p === S.p) && (!q || [o.id, o.title || "", o.p, ...(o.chain || []).map(c => c[1]), ...(window.API_BRIDGE?.findings[o.id]?.evidence_refs || [])].join(" ").toLowerCase().includes(q)))
    .sort((a, b) => S.tab === "apv" && Number(actsOf(b).some(mine)) - Number(actsOf(a).some(mine)) || (a.state === "issue" && b.state === "issue" ? rank(a, b) : a.state === "issue" ? -1 : b.state === "issue" ? 1 : b.id.localeCompare(a.id)));
}
function listHtml() {
  const r = rowsNow();
  if (!r.length) return `<div class="empty"><p>Không có đơn phù hợp với bộ lọc.</p><button class="link" data-do="clearOrders">Xem tất cả đơn</button></div>`;
  return `<div class="wrap list"><table><thead><tr><th>Đơn hàng</th><th class="num">Phải về</th><th class="num">Đã về</th><th class="num">${S.tab==="refund"?"Đề xuất hoàn":"Chênh lệch"}</th><th>Xử lý</th></tr></thead><tbody>
    ${r.map(o => `<tr data-go="${o.id}" ${(o.state === "issue" || S.tab === "apv") && lead(o) ? `data-a="${leadOf(o).id}"` : ""}><td><div class="od">${logo(o.p)}<div><a href="#/don/${o.id}">${o.id}</a><div class="sub small">${o.state === "issue" && o.title ? o.title + " · " : ""}${CH[o.ch]} · ${o.p}</div></div></div></td><td class="num">${o.net != null || o.got + o.exp ? f(o.net == null ? o.got + o.exp : o.net) : '<span class="sub">Chưa xác định</span>'}</td><td class="num">${cashOrder(o)?"Theo kiểm quỹ":sg(o.got)}</td><td class="num">${o.state === "issue" ? diff(o) : '<span class="sub">0</span>'}</td><td>${S.tab === "apv" ? `<div>${leadOf(o).name}</div>` : o.state === "issue" ? `<div>${nextOf(o)}</div>` : ""}${o.state === "wait" && !noData(o) ? `<span class="chip s">${nextOf(o)}</span><div class="sub small">Ân hạn đến hết ${o.grace.slice(0, 5)}</div>` : chip(S.tab === "apv" ? ST[leadOf(o).st] : status(o))}</td></tr>`).join("")}</tbody></table></div>
    <div class="cards">${r.map(o => `<button class="row" data-go="${o.id}" ${S.tab === "apv" ? `data-a="${leadOf(o).id}"` : ""}>${logo(o.p)}<span class="t">${o.id}</span><span class="a num">${o.state === "issue" ? diff(o) : f(o.net || 0)}</span><span class="d">${o.state === "issue" ? (o.title || `${CH[o.ch]} · ${o.p}`) : o.state === "wait" ? `Dự kiến ${o.due.slice(0, 5)} · Ân hạn đến hết ${o.grace.slice(0, 5)}` : `${CH[o.ch]} · ${o.p}`}</span><span class="e">${chip(S.tab === "apv" ? ST[leadOf(o).st] : status(o))}</span></button>`).join("")}</div>`;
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
const kv = r => `<dl class="kv">${r.map(([k, v, c]) => `<div class="${c || ""}"><dt>${k}</dt><dd class="num">${v}</dd></div>`).join("")}</dl>`;
const chain = o => `<ol class="chain">${o.chain.map(x => OWED.includes(o.rc) && S.rec[o.id] && x[2] === "miss" ? [x[0], openAmt(o) ? "Đã nhận một phần" : "Đã nhận", openAmt(o) ? "wait" : "ok", ""] : x).map(x => / chuyển tiền$/.test(x[0]) && x[2] === "miss" && x[1] === "Chưa có" && o.age > 0 ? [x[0], `Trễ hạn ${o.age} ngày`, "miss", x[3]] : x).map(x => x[0] === "Ngân hàng" && x[2] !== "ok" ? [x[0], x[1] === "Chưa có" ? "Chưa có giao dịch" : x[1], "na", x[3]] : x).map(([k, t, s, d]) => `<li class="${s}"><i>${s === "ok" ? ic("ok", 13, 3) : s === "miss" ? ic("x", 13, 3) : ""}</i><div><b>${k}</b>${d ? `<time>${d}</time>` : ""}<span>${t}</span></div></li>`).join("")}</ol>`;
function detail(id) {
  const o = byId(id), back = `<button class="link back" data-do="back">${ic("back", 16, 2.2)} Quay lại</button>`;
  if (!o || o.shop !== S.shop) return `${back}<section class="card"><h1>Không tìm thấy đơn hàng</h1></section>`;
  if (noData(o)) return `${back}<section class="card"><h1>${id}</h1><p>Chưa đối soát. Nguồn dữ liệu đang tắt.</p><div class="acts"><a class="btn" href="#/ket-noi">Mở Kết nối dữ liệu</a></div></section>`;
  const v = openAmt(o), shut = o.state === "issue" && ended(o), done = o.state === "ok" || shut;
  const pend = actsOf(o).find(x => x.rcpt && !END.includes(x.st));
  const [lab, amt, col] = o.state === "ok" ? cashOrder(o) ? ["Tiền mặt đã khớp quỹ", o.net, "pos"] : ["Đã về tài khoản", o.got, "pos"] : o.state === "wait" ? ["Tiền đang về", o.net, "info"] : isShut(o) ? ["Hoàn tất", 0, "pos"] : v === 0 && pend ? ["Cần ghi sổ", pend.amt, ""] : v > 0 ? ["Còn thiếu", v, "neg"] : v < 0 ? ["Thu thừa, sau phí", -v, "warn"] : [o.rc === "TRANSFER_UNMATCHED" || o.rc === "ORDER_MAPPING_ERROR" ? "Cần gắn lại đơn" : "Cần sửa sổ kế toán", o.acts.length ? o.acts[o.acts.length - 1].amt : host(o).acts[0].amt, ""];
  const requested = actsOf(o).find(activeRefund);
  const refundNote = requested ? `<p class="note w"><b>${requested.st==="wait"?"Đang xác minh hoàn tiền":"Đề xuất hoàn khách"} ${vnd(requested.amt)}</b>. Khoản giữ thừa ${vnd(Math.abs(v))} là tiền sau phí. Kiểm tra giao dịch hoàn trước khi thực hiện.</p>` : "";
  const guess = o.rc === "TRANSFER_UNMATCHED" ? '<p class="note w">Gợi ý theo số tiền và thời gian. Kiểm tra trước khi gắn.</p>' : "";
  /* evidence that disagrees: say what to look at, and that the amount counts once */
  const conflict = ["ORDER_MAPPING_ERROR", "TRANSFER_UNMATCHED"].includes(o.rc) && !shut, hamt = ((host(o).acts || [])[0] || {}).amt;
  const check = conflict ? `<p class="note w"><b>Cần kiểm tra.</b> Chứng từ chưa thống nhất. Cần xem: ${o.chain.filter(c => c[2] === "miss" || c[0] === "Ngân hàng").map(c => `${c[0].toLowerCase()} ${c[1].split(" · ")[0]}`).join("; ")}.${hamt ? ` Khoản ${f(hamt)} chỉ tính một lần.` : ""}</p>` : "";
  const why = o.state === "ok" ? cashOrder(o) ? "<p>Đã đối chiếu với kiểm quỹ. Khoản này không đi qua ngân hàng.</p>" : "<p>Đơn hàng, sao kê và sổ kế toán đã khớp.</p>" : S.aiDown ? `<p>${o.short}</p><p class="aid"><span class="chip">AI tạm ngừng</span> Không tải được giải thích. <button class="link" data-do="ai">Thử lại</button></p>${check}` : `<p>${o.why}</p><p><b>Đề xuất:</b> ${o.todo}</p>${guess}${check}`;
  const top = `<section class="card case"><div class="ct">${logo(o.p)}<div><h1>${o.id}${conflict ? ' <span class="chip o">Cần kiểm tra</span>' : ""}</h1><p class="sub">${o.title || "Đã nhận đủ"} · ${CH[o.ch]} · đặt ${o.date}</p></div><div class="amt ${col}"><span>${lab}</span><b class="num">${vnd(amt)}</b></div></div><div class="why">${rcLine(o)}${refundNote}${why}</div></section>`;
  const finding = window.API_BRIDGE?.findings[id];
  const proof = finding && finding.merchant_id===S.shop ? `<details class="card evidence"><summary>Chứng từ và mã đối chiếu · ${o.id}</summary>
    <p>${esc(o.p)} · ${CH[o.ch]} · Giá trị đơn ${vnd(finding.gmv_vnd)}</p>
    <p>${(finding.evidence_refs || []).map(esc).join(" · ") || "Chưa có mã nguồn"}</p>
    <p class="sub small">Dùng các mã này để kiểm tra trên phần mềm bán hàng và bảng kê trước khi duyệt.</p></details>` : "";
  if (o.state === "ok") return `${back}${top}${proof}`;
  const calc = `<section class="card"><h2>Lịch sử đơn hàng</h2>${chain(o)}</section>
    <section class="card cols">${o.calc.length ? `<div><h2>Số tiền</h2>${kv([...o.calc.map(([k, n], i) => [k, sg(n), i === o.calc.length - 1 ? "sum" : ""]), [cashOrder(o)?"Thu tại quầy":"Đã về tài khoản", cashOrder(o)?"Theo kiểm quỹ":sg(o.got + (OWED.includes(o.rc) ? S.rec[o.id] || 0 : 0))]])}</div>` : `<div><h2>Số tiền</h2><p class="sub">Không phát sinh phí.</p></div>`}
      <div><h2>Hạn thanh toán</h2>${o.dates.length ? kv(datesOf(o)) + (o.terms ? `<p class="sub small terms">${o.terms}</p>` : "") : '<p class="sub">Không có hạn thanh toán.</p>'}</div></section>`;
  const A = actsOf(o), side = o.state === "wait" ? `<section class="card"><h2>Tiền đang về</h2>${kv([["Dự kiến tiền về", o.due], ["Ân hạn", `Đến hết ${o.grace}`], ["Rủi ro", "0 VND"], ["Kiểm tra lại", o.review]])}<p class="sub small">Chưa quá hạn, không cần liên hệ ${o.p}.</p></section>${askBox(o)}`
    : `<section class="card"><h2>Việc cần làm</h2>${o.same ? `<p class="note">Xử lý chung với đơn <a class="link" href="#/don/${o.same}">${o.same}</a>.</p>` : ""}${A.map(prop).join("")}</section>${askBox(o)}`;
  return `${back}<div class="cg"><div class="g1">${top}</div><div class="g2">${side}</div><div class="g3">${proof}${calc}${feeCard(o)}</div></div>`;
}

/* due dates: expected date, then the grace period */
const datesOf = o => o.dates.flatMap(([k, v]) => k === "Hạn thanh toán" ? [[o.state === "wait" ? "Dự kiến tiền về" : k, v], ...(o.grace ? [["Ân hạn", `Đến hết ${o.grace}`]] : [])] : [[k, v]]);
/* fee by contract, fee the partner deducted, fee booked (account 642) */
function feeCard(o) {
  if (!o.fee3 || !o.calc.length) return "";
  const [c, d, b] = o.fee3, off = d != null && d !== c, bad = b !== c;
  const msg = off ? `${o.p} đã trừ ${f(d)}, ${d > c ? "nhiều" : "ít"} hơn hợp đồng ${f(Math.abs(d - c))}${o.rc === "DUPLICATE_CAPTURE" ? " (do tính phí 2 lần cho cùng một giao dịch)" : ""}.` : bad ? `Kế toán đang ghi nhận phí ${f(b)}, lệch hợp đồng ${f(Math.abs(b - c))}.` : d == null ? `Phí kế toán ghi nhận đúng hợp đồng. ${o.p} chưa trả tiền nên chưa biết họ trừ bao nhiêu, hãy so lại khi tiền về.` : `Phí ${o.p} trừ khớp với hợp đồng.`;
  return `<section class="card"><h2>Kiểm tra phí</h2>${kv([["Phí theo hợp đồng", f(c)], [`${o.p} thực trừ`, d == null ? '<span class="sub">Chưa có (chưa trả tiền)</span>' : `<span class="${off ? "warn" : ""}">${f(d)}</span>`], ["Kế toán đã ghi nhận", `<span class="${bad ? "warn" : ""}">${f(b)}</span>`]])}<p class="note${off || bad ? " w" : ""}">${msg}</p></section>`;
}
/* Ask AI: answers come from this order's records only; 5 questions per order per day */
const TURNS = 5;
const QS = o => [[openAmt(o) > 0 ? "Vì sao thiếu tiền?" : openAmt(o) < 0 ? "Vì sao thừa tiền?" : o.state === "wait" ? "Khi nào tiền về?" : "Vì sao cần xử lý?", o.state === "wait" ? "due" : "why"], ["Cần xem chứng từ nào?", "docs"], ["Ai duyệt?", "who"]];
function reply(o, k) {
  if (k === "why") return `${o.why}${o.calc.length ? " " + o.calc.map(([a, n]) => `${a}: ${sg(n)}`).join(". ") + "." : ""}`;
  if (k === "docs") { const m = o.chain.filter(c => c[2] === "miss"); return `Chứng từ của đơn: ${o.chain.map(c => `${c[0]} ${c[1]}`).join("; ")}.${m.length ? ` Cần xem kỹ: ${m.map(c => c[0].toLowerCase()).join(", ")}.` : ""}`; }
  if (k === "who") return actsOf(o).length ? actsOf(o).map(a => { const r = rule(a); return `${a.name}: ${r.two ? free() ? "cần chủ shop và kế toán, ai duyệt trước cũng được" : "kế toán duyệt trước, chủ shop duyệt sau" : free() ? "kế toán hoặc chủ shop duyệt" : "kế toán duyệt"} (${r.why}).`; }).join(" ") : "Đơn chưa có việc cần duyệt.";
  if (k === "due") return o.dates.length ? datesOf(o).map(([a, v]) => `${a}: ${v}`).join(". ") + (o.state === "wait" ? ". Rủi ro hiện tại: 0 VND." : ".") : "Đơn không có hạn thanh toán.";
  if (k === "fee") { const [c, d, b] = o.fee3; return `Phí theo hợp đồng ${f(c)}. ${d == null ? `${o.p} chưa trả tiền nên chưa trừ phí.` : `${o.p} đã trừ ${f(d)}.`} Sổ kế toán ghi ${f(b)}.`; }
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
const BOTQ = [["Việc cần xử lý", "todo"], ["Số tiền còn thiếu", "short"], ["Phí theo kênh", "fee"], ["Tiền sắp về", "due"]];
const oLink = o => `<a href="#/don/${o.id}" data-go="${o.id}">${o.id}</a>`;
function botSay(k, txt) {
  const id = (txt.match(/ORD-\d{5}/i) || [""])[0].toUpperCase(), o = id && byId(id);
  if (id) return o && o.shop === S.shop ? `${oLink(o)}: ${esc(o.title || "Đã nhận đủ")}. ${esc(o.why || "")}` : `Không tìm thấy đơn ${esc(id)} trong ${esc(D.shops[S.shop].name)}.`;
  if (k === "todo") { const A = shopActs().filter(mine), L = live();
    return `${cnt(L)} đơn cần xử lý${A.length ? `, ${A.length} việc chờ bạn duyệt` : ""}.${A.length ? "<ul>" + A.slice(0, 3).map(a => `<li>${esc(a.name)}: ${f(a.amt)} VND · ${oLink(byId(a.oid))}</li>`).join("") + "</ul>" : ""} <a href="#/viec">Xem tất cả</a>`; }
  if (k === "short") { const L = live(), sh = L.filter(o => openAmt(o) > 0), tot = sh.reduce((t, o) => t + openAmt(o), 0), top = sh.filter(o => o.id).sort((a, b) => openAmt(b) - openAmt(a)).slice(0, 3);
    return `Còn thiếu ${vnd(tot)} ở ${cnt(sh)} đơn.${top.length ? "<ul>" + top.map(o => `<li>${oLink(o)} · ${esc(o.title)}: ${f(openAmt(o))} VND</li>`).join("") + "</ul>" : ""}`; }
  if (k === "fee") { const R = Object.entries(D.shops[S.shop].ch).sort((a, b) => b[1].fee - a[1].fee);
    return `Phí theo kênh: ${R.map(([c, m]) => `${CH[c]} ${pct(m.fee)}`).join(", ")}. Cao nhất là ${CH[R[0][0]]}. <a href="#/kenh">Xem chi tiết</a>`; }
  if (k === "due") { const W = whole().filter(o => o.state === "wait" && !noData(o)), d = W.filter(o => o.id);
    return `${cnt(W)} đơn đang về, chưa đến hạn.${d.length ? "<ul>" + d.map(o => `<li>${oLink(o)}: dự kiến ${o.due}, ân hạn đến hết ${o.grace}</li>`).join("") + "</ul>" : ""}`; }
  return "Bạn có thể hỏi về việc cần xử lý, số tiền còn thiếu, phí theo kênh, tiền sắp về, hoặc nhập mã đơn (VD: ORD-00047).";
}
const botTopic = q => /ORD-\d/i.test(q) ? "ord" : /thiếu|nợ|chưa thu|mất/i.test(q) ? "short" : /phí|kênh/i.test(q) ? "fee" : /về|hạn|khi nào|bao giờ/i.test(q) ? "due" : /duyệt|việc|xử lý|làm gì/i.test(q) ? "todo" : "";
function botPanel() {
  let el = $("#bot"); if (!el) { el = document.createElement("div"); el.id = "bot"; document.body.appendChild(el); }
  const can = S.ready && !["bat-dau", "dang-nhap"].includes(route()[0]) && S.role !== "rm"; el.hidden = !can; if (!can) return;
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
/* one progress model for every task: Tạo việc → Thực hiện → Hoàn thành. Waiting for a partner is still "Thực hiện". */
const STEPS = ["Tạo việc", "Thực hiện", "Hoàn thành"];
const stepOf = a => ({p1: 0, p2: 0, back: 0, ok: 1, track: 1, part: 1, no: 1, wait: 1, closed: 3, cancel: 3, rej: -1})[a.st];
const doWhat = a => a.kind === "claim" ? (a.to === "Cửa hàng" ? "Kiểm tra tại cửa hàng" : `Gửi ${a.to}, chờ ${a.to} trả`) : a.kind === "refund" ? "Hoàn tiền cho khách" : a.kind === "link" ? "Gắn lại đơn" : a.rcpt ? "Nhờ kế toán ghi sổ" : "Nhờ kế toán sửa sổ";
const stepChip = a => { const n = stepOf(a); return n < 0 ? ST.rej[0] : n > 2 ? "Hoàn thành" : `${n + 1}/3 ${STEPS[n]} · ${stOf(a)[0]}`; };
/* contact channel for the message: options by recipient; the first is Trợ lý AI's pick */
const CHANS = (a, o) => a.kind === "refund" || a.to === "Khách hàng" ? [["Tin nhắn SMS", "số điện thoại khách đã lưu, đã ẩn"], ["Zalo", "nếu khách đã nhắn shop qua Zalo"], ["Email", "nếu khách để lại email"]]
  : a.to === "Cửa hàng" ? [["Nhóm Zalo cửa hàng", "ca thu ngân đọc trong ngày"], ["Gọi điện", "khi cần trả lời ngay"]]
  : [["Email bộ phận đối soát", `có văn bản làm bằng chứng, đúng kênh trong hợp đồng ${o.ct}`], ["Cổng hỗ trợ người bán", "có mã yêu cầu để theo dõi"], ["Zalo nhân viên phụ trách", "nhanh nhưng phụ thuộc một người, khó làm bằng chứng"], ["Điện thoại", "không để lại bằng chứng, chỉ dùng để nhắc"]];
const chanOf = (a, o) => a.chan || CHANS(a, o)[0][0];
/* task fields: Trợ lý AI fills in suggested values; whoever creates the task can change them */
const DAYS = {refund: 1, claim: 3, link: 1, book: 2, loss: 2};
const isoOf = s => s.split("/").reverse().join("-");
const plusDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const asgOf = a => a.asg || "acc", dueOf = a => a.due || plusDays(isoOf(D.cutoff), DAYS[a.kind] || 2);
function taskFields(a, k, edit, mf = "") {
  const ai = !a.asg && !a.due && !S.aiDown, who = asgOf(a), due = dueOf(a);
  const hint = t => ai ? `<small class="aih">${ic("spark", 13, 2)} Trợ lý AI gợi ý: ${t}</small>` : "";
  const why = {refund: "khách đã chờ, nên hoàn trong 1 ngày", claim: `đối tác thường trả lời trong 3 ngày`, link: "sửa sớm để sổ công nợ đúng", book: "ghi trước kỳ khóa sổ", loss: "ghi trước kỳ khóa sổ"}[a.kind] || "";
  if (!edit) return `<dl class="tf">${[["Việc", esc(a.tname || a.name)], ["Người thực hiện", `${WHO[who].title} ${WHO[who].name}`], ["Hạn hoàn thành", dmy(due)]].map(([t, v]) => `<div><dt>${t}</dt><dd>${v}</dd></div>`).join("")}${mf}</dl>`;
  return `<div class="tf edit"><p class="tfh"><b>Thông tin việc</b>${ai ? ` <span class="chip g">${ic("spark", 12, 2)} Trợ lý AI điền sẵn</span>` : ""}</p>
    <label class="fld">Tên việc<input class="in" data-tname="${k}" value="${esc(a.tname || a.name)}">${hint("theo nội dung đơn")}</label>
    <div class="tf2"><label class="fld">Người thực hiện<select class="in" data-asg="${k}">${["acc", "own"].map(p => `<option value="${p}" ${p === who ? "selected" : ""}>${WHO[p].title} ${WHO[p].name}</option>`).join("")}</select>${hint(`${WHO[who].title.toLowerCase()}, vì ${a.kind === "refund" ? "kế toán giữ tài khoản cổng thanh toán" : a.kind === "claim" ? "kế toán giữ bảng kê và hợp đồng với đối tác" : "kế toán giữ sổ"}`)}</label>
    <label class="fld">Hạn hoàn thành<input class="in" type="date" data-due="${k}" value="${due}">${hint(why)}</label></div>${mf}</div>`;
}
function prop(a) {
  const o = byId(a.oid), r = rule(a), k = a.oid + a.id, acc = S.role === "acc", own = S.role === "own", sign = canSign(a), B = (d, t, c = "") => `<button class="btn sm ${c}" data-act="${d}" data-k="${k}">${t}</button>`;
  const at = {p1: 0, p2: 0, back: 0, ok: 1, track: 2, part: 2, no: 2, wait: 2, closed: 9, cancel: 9, rej: -1}[a.st];
  const line = p => { const y = a.by.includes(p), z = a.rejBy === p && a.st === "rej"; return `<li class="${y ? "y" : z ? "z" : ""}"><i>${y ? ic("ok", 11, 4) : z ? ic("x", 11, 4) : ""}</i>${y ? `${WHO[p].name} đã đồng ý tạo việc` : z ? `${WHO[p].name} bỏ đề xuất: ${esc(a.why2)}` : `${WHO[p].title} ${WHO[p].name} · chưa đồng ý`}</li>`; };
  const rc = RCPT(a, o), msg = a.msg && !S.aiDown, draft = (hd, ed) => msg ? `<div class="msg"><div class="mh"><b>${hd} <span class="chip g">Trợ lý AI soạn</span></b>${ed ? `<button class="link" data-act="copy" data-k="${k}">${ic("copy", 15, 2)} Sao chép</button>` : ""}</div><p class="small rcp">Gửi tới: <b>${rc[0]}</b> · ${rc[1]} <span class="sub">(${rc[2]})</span></p>${ed ? `<textarea class="in" data-msg="${k}" rows="8" aria-label="Tin soạn sẵn">${esc(a.msg)}</textarea>` : `<p>${esc(a.msg).replace(/\n+/g, "<br><br>")}</p>`}</div>` : a.msg ? '<p class="aid"><span class="chip">AI tạm ngừng</span> Chưa soạn được tin. Soạn tay hoặc thử lại sau.</p>' : "";
  let b = "", sim = "";
  const doer = asgOf(a), mineToDo = a.st === "ok" && (S.role === doer || own), edit = sign && a.st !== "back";
  const mh = `Nội dung gửi ${toWho(a)}`, rcp = `<small class="rcp">Gửi tới: <b>${rc[0]}</b></small>`, CH0 = CHANS(a, o), ch = chanOf(a, o);
  const chf = !a.msg || END.includes(a.st) ? "" : edit ? `<label class="fld">Kênh gửi<select class="in" data-chan="${k}">${CH0.map(([c]) => `<option ${c === ch ? "selected" : ""}>${c}</option>`).join("")}</select>${!a.asg && !S.aiDown ? `<small class="aih">${ic("spark", 13, 2)} Trợ lý AI gợi ý: ${CH0[0][0].toLowerCase()}, vì ${CH0[0][1]}</small>` : ""}</label>`
    : `<div><dt>Kênh gửi</dt><dd>${ch}</dd></div>`;
  const mf = !a.msg || END.includes(a.st) ? "" : S.aiDown ? `<p class="aid"><span class="chip">AI tạm ngừng</span> Chưa soạn được nội dung. Soạn tay hoặc thử lại sau.</p>`
    : edit || mineToDo ? `<label class="fld">${mh}${rcp}<textarea class="in" data-msg="${k}" rows="7">${esc(a.msg)}</textarea>${edit && !a.asg ? `<small class="aih">${ic("spark", 13, 2)} Trợ lý AI soạn từ chứng từ của đơn</small>` : ""}${mineToDo ? `<button class="link copy" data-act="copy" data-k="${k}">${ic("copy", 15, 2)} Sao chép nội dung</button>` : ""}</label>`
    : `<div class="full"><dt>${mh}</dt><dd class="msgro">${rcp}${esc(a.msg).replace(/\n+/g, "<br>")}</dd></div>`;
  const askNo = `${own && a.st !== "back" ? B("ask", "Hỏi lại kế toán") : ""}${B("no", "Bỏ đề xuất", "x")}`;
  if (a.st === "p1" && sign) b = `<div class="acts">${B("yes", r.two ? `Tạo việc, gửi ${own ? "kế toán" : "chủ shop"} đồng ý` : "Tạo việc", "p")}${askNo}</div>`;
  else if (a.st === "p1" && own && a.mk !== "own") b = `<p class="sub small wt">${ic("clock", 15, 2)} Chờ kế toán tạo việc</p><div class="acts">${askNo}</div>`;
  else if (a.st === "p2" && sign) b = `<div class="acts">${B("yes", "Đồng ý tạo việc", "p")}${askNo}</div>`;
  else if (a.st === "back" && own && sign) b = `<p class="sub small wt">${ic("clock", 15, 2)} Chờ kế toán trả lời. Bạn vẫn có thể tạo việc ngay.</p><div class="acts">${B("yes", r.two ? "Tạo việc, gửi kế toán đồng ý" : "Tạo việc")}${askNo}</div>`;
  else if (a.st === "back" && acc) b = `<label class="fld">Nội dung bổ sung<textarea class="in" data-ans="${k}" rows="6">${esc(S.aiDown ? "" : answer(o))}</textarea></label><p class="sub small">${S.aiDown ? "Nhập nội dung." : "Kiểm tra trước khi gửi."}</p><div class="acts">${B("reply", r.two ? "Trả lời, gửi chủ shop đồng ý" : "Trả lời và tạo việc", "p")}</div>`;
  else if (mineToDo) b = (a.kind === "claim" ? `<p class="small">Gửi nội dung trên cho ${a.to}, sau đó bấm Hoàn thành việc và nhập mã yêu cầu.</p>` : a.kind === "refund" ? `<p class="small">Hoàn ${f(a.amt)} VND trên trang quản lý ${o.p}, gửi nội dung trên cho khách, sau đó nhập mã hoàn tiền.</p>` : `<p class="small">${a.entry ? "Ứng dụng không ghi sổ. Kế toán kiểm tra gợi ý, tự ghi vào phần mềm kế toán" : `Thực hiện trên ${a.kind === "link" ? "phần mềm bán hàng" : "sổ kế toán"}`}, sau đó nhập số chứng từ.</p>`) + `<div class="acts">${B("did", "Hoàn thành việc", "p")}</div>`;
  else if (["p1", "back", "p2", "ok"].includes(a.st)) b = `<p class="sub small wt">${ic("clock", 15, 2)} ${a.st === "p2" ? `${stOf(a)[0]} tạo việc` : a.st === "ok" ? `Chờ ${WHO[doer].name} thực hiện, hạn ${dmy(dueOf(a))}` : a.st === "back" ? "Chờ kế toán trả lời" : "Chờ kế toán tạo việc"}</p>`;
  else if (["no", "part"].includes(a.st) && (acc || own) && !S.acts[a.oid + "L1"]) b = `<div class="acts">${B("loss", `Ghi lỗ ${f(openAmt(o))}`)}</div><p class="sub small">Áp dụng khi không thể thu hồi.</p>`;
  if (a.st === "track" || a.st === "part") sim = a.to === "Cửa hàng" ? `<div class="acts">${B("full", "Đã tìm ra")}${B("deny", "Không tìm ra")}</div>` : `<div class="acts">${B("full", "Trả đủ")}${a.st === "track" ? B("half", "Trả một phần") + B("deny", "Từ chối") : ""}${B("mute", "Không phản hồi")}</div>`;
  if (a.st === "wait") sim = `<div class="acts">${B("full", `${o.p} xác nhận đã hoàn`)}</div>`;
  const up = ["chủ shop", "cán bộ VPBank", "bộ phận hỗ trợ của " + a.to];
  return `<article class="prop" id="act-${a.id}"><div class="ph"><h3>${a.name}</h3><b class="num">${f(a.amt)}</b></div>${a.note ? `<p class="sub small">${a.note}</p>` : ""}
    ${at === 0 ? `<p class="small sug">${ic("spark", 14, 2)} <b>Đề xuất của Trợ lý AI, chưa có trong Việc cần làm.</b> Kiểm tra các trường bên dưới, sửa nếu cần, rồi bấm Tạo việc.</p>`
      : at > 0 ? `<p class="small added">${ic("ok", 14, 2.5)} <b>Đã thêm vào Việc cần làm</b>${a.made ? ` lúc ${a.made}` : ""} · <a class="link" href="#/viec">Mở Việc cần làm</a></p>` : ""}
    ${a.st === "rej" ? "" : taskFields(a, k, edit, chf + mf)}
    ${r.two && (a.st === "rej" || a.by.length || at === 0) ? `<div class="ap"><p class="sub small">Cần kế toán và chủ shop cùng đồng ý tạo việc vì ${r.why}.${free() ? " Ai đồng ý trước cũng được." : ""}</p><ul>${line("acc")}${line("own")}</ul></div>` : a.st === "rej" ? `<div class="ap"><ul>${line(a.rejBy || "acc")}</ul></div>` : ""}
    ${a.ques ? `<div class="qa"><p><b>Chủ shop:</b> ${esc(a.ques)}</p>${a.ans ? `<p><b>Kế toán:</b> ${esc(a.ans).replace(/\n+/g, "<br>")}</p>` : ""}</div>` : ""}
    ${a.ref ? `<p class="sentl">${ic("ok", 15, 2.5)} ${a.kind === "claim" ? "Đã gửi" : "Đã ghi"} ${f(a.sent)} VND, mã ${esc(a.ref)}${a.rem && !END.includes(a.st) ? `. Nhắc ngày ${a.rem}` : ""}</p>` : ""}
    ${a.st === "cancel" ? '<p class="note g">Tiền đã về trước khi gửi. Yêu cầu đã tự hủy.</p>' : ""}${a.esc && !END.includes(a.st) ? `<p class="note w">Quá hạn phản hồi. Đã báo ${up.slice(0, a.esc).join(", ")}.</p>` : ""}${a.st === "no" ? `<p class="note">${a.to === "Cửa hàng" ? "Chưa xác định được nguyên nhân." : a.to + " từ chối. Bổ sung chứng từ hoặc ghi lỗ."}</p>` : ""}
    ${a.st === "rej" ? "" : entry(a)}
    ${stepOf(a) >= 0 ? `<p class="pathh small sub">Tiến độ</p><ol class="path">${STEPS.map((t, i) => `<li class="${i < stepOf(a) ? "y" : i === stepOf(a) ? "now" : ""}">${t}${i === 1 ? `<small>${doWhat(a)}</small>` : ""}</li>`).join("")}</ol><p class="small sub pnow">${stepOf(a) > 2 ? "Việc đã xong." : `Bước ${stepOf(a) + 1}/3 · ${stOf(a)[0]}`}</p>` : ""}
    ${b}${sim ? `<div class="sim"><span>Giả lập</span>${sim}</div>` : ""}</article>`;
}
/* journal entry drafted from the books and the bank line */
const entryText = a => a.entry.map(([s, c, , id, n]) => `${s} ${c} (${id}): ${f(n)}`).join("\n") + (a.later ? "\n" + a.later : "");
const entry = a => !a.entry ? "" : `<div class="msg ent"><div class="mh"><b>Gợi ý bút toán cho kế toán</b>${a.st === "ok" && ["acc", "own"].includes(S.role) ? `<button class="link" data-act="copy" data-k="${a.oid + a.id}">${ic("copy", 15, 2)} Sao chép</button>` : ""}</div>
  <table><tbody>${a.entry.map(([s, c, t, id, n]) => `<tr class="${s === "Có" ? "cr" : ""}"><th scope="row">${s} ${c}</th><td>${t}<small>${id}</small></td><td class="num">${f(n)}</td></tr>`).join("")}</tbody></table>${a.later ? `<p class="small">${a.later}</p>` : ""}</div>`;
/* evidence summary drafted for the accountant when the owner asks back */
const answer = o => `${o.why}\n\nChứng từ: ${o.chain.map(c => `${c[0]}: ${c[1]}`).join("; ")}.`;

/* ---------- channels ---------- */
/* channel measures, shared by the comparison chart and the channel cards */
function chStat(c, m, all) {
  const r = all.filter(o => o.ch === c), is = r.filter(o => o.state === "issue" && !ended(o)), t = y => y.reduce((q, o) => q + Math.abs(openAmt(o)), 0), sh = is.filter(o => openAmt(o) > 0), ov = is.filter(o => openAmt(o) < 0);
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
  const tip = (c, x) => { const a = adv[c]; return esc(`<b>${CH[c]}</b><dl><dt>Doanh thu</dt><dd>${f(x.gmv)}</dd><dt>Đã khớp</dt><dd>${x.ok}/${x.n} đơn</dd><dt>Đang về</dt><dd>${x.wait} đơn</dd><dt>Cần xử lý</dt><dd>${x.iss} đơn</dd><dt>Tiền còn thiếu</dt><dd>${f(x.debt)}</dd>${x.over ? `<dt>Thu thừa</dt><dd>${f(x.over)}</dd>` : ""}<dt>Phí</dt><dd>${f(x.ded)} (${pct(x.fee)})</dd><dt>Tiền về sau</dt><dd>${dd(x.days)} ngày</dd></dl><p>${recFor(c, all, a).t}</p>`); };
  const lg = r => `<ul class="vlg">${r.map(([col, l, v, w]) => `<li><i style="background:${col}"></i><span>${l}</span><b class="num">${v}</b><em>${w}</em></li>`).join("")}</ul>`, share = (a, b) => (b ? Math.round(a / b * 100) : 0) + "%";
  const bar = (l, v, segs, max, tp) => `<li data-tip="${tp}"><span>${l}</span><i class="trk"><i style="width:${max ? Math.max(segs.reduce((q, y) => q + y[0], 0) / max * 100, 1.5) : 0}%">${segs.filter(y => y[0]).map(([n, col]) => `<i style="flex:${n};background:${col}"></i>`).join("")}</i></i><b class="num">${v}</b></li>`;
  const card = (h, n, sub, inner) => `<article class="vz"><header><h2>${h}</h2><p><b class="num">${n}</b>${sub ? ` <span class="sub small">${sub}</span>` : ""}</p></header>${inner}</article>`;
  const ST3 = [["#00a14b", "Đã khớp", T("ok")], ["#4a9fd8", "Đang về", T("wait")], ["#e0892b", "Cần xử lý", T("iss")]], top = [...R].sort((a, b) => b[1].gmv - a[1].gmv)[0];
  const owe = new Map(); for (const o of all) if (actionable(o) && openAmt(o) > 0) { const w = o.cust ? "Khách còn nợ" : cashOrder(o) ? "Lệch quỹ" : o.p || "Cần xác minh", q = owe.get(w) || [0, 0, 0]; q[o.age > 60 ? 1 : 0] += openAmt(o); q[2] += cnt([o]); owe.set(w, q); }
  const OW = [...owe].sort((a, b) => b[1][0] + b[1][1] - a[1][0] - a[1][1]), omax = OW.length ? OW[0][1][0] + OW[0][1][1] : 0, fmax = Math.max(...R.map(([, x]) => x.fee));
  const BY = [...R].sort((a, b) => b[1].gmv - a[1].gmv), viz = `<div class="vzs">
    ${card("Doanh thu", f(G), "", `<div class="vzd">${donut(BY.map(([c, x]) => [x.gmv, CHC[c], tip(c, x)]), top ? share(top[1].gmv, G) : "0%", top ? CH[top[0]] : "")}${lg(BY.map(([c, x]) => [CHC[c], CH[c], f(x.gmv), share(x.gmv, G)]))}</div>`)}
    ${card("Đơn hàng", N, "", `<div class="vzd">${donut(ST3.map(([col, l, v]) => [v, col, esc(`<b>${l}</b><p>${v}/${N} đơn</p>`)]), share(T("ok"), N), "đã khớp")}${lg(ST3.map(([col, l, v]) => [col, l, v, share(v, N)]))}</div>`)}
    ${card("Phí", f(T("ded")), `${pct(T("paid") ? T("ded") / T("paid") : G ? T("ded") / G : 0)} số tiền khách trả`, `<ul class="vbs">${[...R].sort((a, b) => b[1].fee - a[1].fee).map(([c, x]) => bar(CH[c], pct(x.fee), [[x.fee * 1000, CHC[c]]], fmax * 1000, tip(c, x))).join("")}</ul>`)}
    ${card("Tiền quá hạn chưa về", f(T("debt")), "", OW.length ? `<ul class="vbs">${OW.map(([w, [a, b, n]]) => bar(esc(w), f(a + b), [[a, "#f0a37a"], [b, "#c81410"]], omax, esc(`<b>${esc(w)}</b><dl><dt>Số đơn</dt><dd>${n}</dd><dt>Đến 60 ngày</dt><dd>${f(a)}</dd><dt>Trên 60 ngày</dt><dd>${f(b)}</dd></dl>`))).join("")}</ul><p class="vkey"><span class="a1">Đến 60 ngày</span><span class="a2">Trên 60 ngày</span></p>` : '<p class="sub small">Không có khoản quá hạn.</p>')}
  </div>`;
  const RULES = esc(`<b>Cách tính</b><ul><li>Doanh thu: tổng giá trị đơn hàng.</li><li>Tiền còn thiếu: chênh lệch cần kiểm tra theo đối tác, khách nợ hoặc quỹ tiền mặt. Đơn còn trong hạn được tách riêng.</li><li>Phí: phí thanh toán, hoa hồng sàn, phí thu hộ, trên tổng tiền trước phí.</li><li>COD: 7 ngày làm việc từ ngày đặt, ân hạn 1 ngày.</li><li>Tiền còn trong ví sàn: không tính là thiếu.</li></ul>`);
  const body = tab === "phi" ? feeBlock(own)
    : `${viz}<p class="dpad sub small">Tiền đã về, đang về và quá hạn theo từng kênh: <a class="link" href="#/dong-tien">Dòng tiền</a></p>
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
  const dup = rc("DUPLICATE_CAPTURE"), link = r.filter(o => o.state === "issue" && !ended(o) && ["TRANSFER_UNMATCHED", "ORDER_MAPPING_ERROR"].includes(o.rc)), cod = r.filter(o => COD.includes(o.p)), late = cod.filter(o => actionable(o) && openAmt(o) > 0);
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
    ["Tiền quá hạn chưa về", x.late ? 2 : lvl(owe, 0, .05), x.debt ? `${f(x.debt)} VND, bằng ${pct(owe)} doanh thu${x.late ? `; ${f(x.late)} quá hạn hơn 60 ngày` : ""}` : "Không có", "Có vấn đề khi bằng hơn 5% doanh thu hoặc có khoản quá hạn hơn 60 ngày."],
    ["Phí", lvl(x.fee, .015, .03), `${pct(x.fee)} số tiền khách trả (${f(x.ded)} VND)`, "Tốt khi đến 1,5%, có vấn đề khi trên 3%."],
    ["Tốc độ tiền về", lvl(x.days, 2, 5), `Trung bình ${dd(x.days)} ngày làm việc`, "Tốt khi đến 2 ngày, có vấn đề khi trên 5 ngày."]];
}
/* money in the bank that is not sales: shown apart so it never counts as revenue */
const NONSALE = {interest: "Lãi tiền gửi", owner_or_related_topup: "Chủ hoặc người liên quan nạp thêm", bank_fee: "Phí ngân hàng"};
function nonSales(s) {
  const L = Object.entries(s.other || {}).filter(([k, v]) => NONSALE[k] && v); // direct transfers, chargebacks and negative payouts belong to orders, already in "Đã về"
  return L.length ? `<section class="card"><h2>Giao dịch khác trên tài khoản</h2><p class="sub small">Không phải tiền bán hàng, không tính vào các số ở trên.</p>${kv(L.map(([k, v]) => [`${NONSALE[k]}${k === "owner_or_related_topup" ? ' <span class="chip o">Cần phân loại</span>' : ""}`, sg(v)]))}</section>` : "";
}
/* ---------- cash flow: received, on the way, overdue. Cash at the counter never reaches the bank, so it is kept apart. ---------- */
const atCounter = o => cashOrder(o) || (!o.p && o.src === "oms");
function cashflow() {
  const s = D.shops[S.shop], all = whole().filter(o => !noData(o)), bank = all.filter(o => !atCounter(o)), miss = cnt(whole().filter(noData));
  const got = r => sumOf(r, o => o.got || 0), waits = r => r.filter(o => o.state === "wait"), due = r => sumOf(waits(r), o => o.net || 0), owe = r => sumOf(r.filter(missingMoney), openAmt);
  const back = sumOf(shopActs().filter(activeRefund), a => a.amt), till = all.filter(atCounter), who = new Map();
  for (const o of bank.filter(missingMoney)) { const k = o.cust ? "Khách còn nợ" : o.p || "Đơn chưa có chi tiết"; who.set(k, (who.get(k) || 0) + openAmt(o)); }
  const kpi = [["Đã về tài khoản", got(bank), "", "Sau phí, tính cả khoản thu trùng"], ["Đang về", due(bank), "", `${cnt(waits(bank))} đơn, còn trong hạn`], ["Quá hạn chưa về", owe(bank), "neg", `${cnt(bank.filter(missingMoney))} đơn`], ["Phải hoàn khách", back, "neg", back ? "Chưa hoàn xong" : "Không có"]];
  const rows = Object.entries(s.ch).map(([c, m]) => [c, m, bank.filter(o => o.ch === c)]).sort((a, b) => got(b[2]) - got(a[2]));
  const soon = waits(bank).filter(o => o.id && o.due).sort((a, b) => iso(a.due).localeCompare(iso(b.due))), rest = cnt(waits(bank)) - soon.length;
  return `<div class="hi"><div><h1>Dòng tiền</h1><p class="sub">Đến hết ${D.cutoff} · VND</p></div></div>
    ${miss ? `<div class="note w">${miss} đơn thiếu dữ liệu, chưa tính vào kết quả. <a class="link" href="#/ket-noi">Kiểm tra nguồn</a></div>` : ""}
    <section class="card dash"><div class="kpis">${kpi.map(([k, v, c, d]) => `<div><span>${k}</span><b class="num ${v ? c : ""}">${f(v)}</b><small>${d}</small></div>`).join("")}</div></section>
    <section class="card"><h2>Theo kênh</h2><div class="wrap"><table class="cht"><thead><tr><th>Kênh</th><th class="num">Đã về</th><th class="num">Đang về</th><th class="num">Quá hạn chưa về</th><th class="num">Tiền về sau</th></tr></thead><tbody>${rows.map(([c, m, r]) => `<tr data-chf="${c}"><td><a href="#/don-hang" data-chf="${c}">${CH[c]}</a></td><td class="num">${f(got(r))}</td><td class="num">${f(due(r))}</td><td class="num${owe(r) ? " neg" : ""}">${f(owe(r))}</td><td class="num">${dd(m.days)} ngày</td></tr>`).join("")}</tbody></table></div>
      ${till.length ? `<p class="sub small">Không gồm ${cnt(till)} đơn trả tiền mặt, theo dõi qua kiểm quỹ${owe(till) ? `. Quỹ đang thiếu ${vnd(owe(till))}` : ""}.</p>` : ""}</section>
    ${who.size ? `<section class="card"><header><h2>Ai đang giữ tiền quá hạn</h2><button class="link" data-tab="short">Xem đơn thiếu tiền →</button></header>${kv([...who].sort((a, b) => b[1] - a[1]).map(([k, n]) => [esc(k), vnd(n)]))}</section>` : ""}
    ${soon.length ? `<section class="card"><header><h2>Tiền sắp về</h2><button class="link" data-tab="wait">Xem tất cả →</button></header>${kv(soon.slice(0, 5).map(o => [`<a class="link" href="#/don/${o.id}">${o.id}</a> · ${esc(o.p)} · dự kiến ${o.due.slice(0, 5)}`, vnd(o.net || 0)]))}${rest + Math.max(0, soon.length - 5) ? `<p class="sub small">Còn ${rest + Math.max(0, soon.length - 5)} đơn khác đang về.</p>` : ""}</section>` : ""}
    ${nonSales(s)}`;
}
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
  if (h.kind === "file") return fr ? {c: "g", chip: "Đã cập nhật", t: `File · Tải lên lúc ${fr}`} : {c: "o", chip: "Cần file mới", t: `File · Dữ liệu ${RANGE()}`};
  return {c: "g", chip: "Đang hoạt động", t: `${h.kind === "neo" ? "VPBank NEO" : h.name} · Đồng bộ lần cuối ${lastSync(k)}`};
}
function srcRow(k, own) {
  const st = srcState(k), off = offSrc()[k], h = how(k), canApi = k !== "bank" || isVP();
  const acts = off && !h ? (own ? `${canApi ? `<button class="btn sm" data-do="link" data-s="${k}">${k === "bank" ? "Kết nối VPBank NEO" : "Kết nối API"}</button>` : ""}<button class="btn sm${canApi ? " ghost" : ""}" data-do="upl" data-s="${k}">${ic("up", 16, 2)}Tải file lên</button>` : "")
    : off ? (own ? `<button class="btn sm" data-do="resume" data-s="${k}">Bật lại</button>` : "")
    : `<button class="btn sm" data-do="add" data-s="${k}">Thêm dữ liệu</button>${own ? `<button class="link" data-do="pause" data-s="${k}">Tạm dừng</button>` : ""}`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b> <span class="chip ${st.c}">${st.chip}</span><div class="sub small">${esc(st.t)}</div></div>${acts ? `<div class="srcact">${acts}</div>` : ""}</div>`;
}
function connView() {
  return `<div class="hi"><div><h1>Kết nối dữ liệu</h1><p class="sub">Quyền chỉ đọc <button class="info sm" data-tip="${esc("<b>Quy tắc nhập dữ liệu</b><ul><li>API chỉ lấy dữ liệu mới từ lần đồng bộ trước.</li><li>Mỗi giao dịch chỉ ghi nhận một lần, dòng trùng bị bỏ qua.</li></ul>")}" aria-label="Quy tắc nhập dữ liệu">${ic("info", 16, 1.8)}</button></p></div><div class="acts0">${S.role === "own" ? `<button class="btn sm" data-do="apiwin">${ic("plug", 16, 2)}Kết nối API</button>` : ""}<button class="btn sm" data-do="uplwin">${ic("up", 16, 2)}Tải lên</button><button class="btn sm" data-do="run">${ic("run", 16, 2)}Đối soát lại</button></div></div>
    <section class="card"><div class="box">${used().map(k => srcRow(k, S.role === "own")).join("")}</div></section>`;
}
const MEMS = () => [{ini: "HN", name: "Hoàng Nam", role: "Chủ shop", note: "Toàn quyền", chip: "Chủ sở hữu"},
  {ini: "LP", name: "Lan Phương", role: "Kế toán", note: "Lập yêu cầu, duyệt trong hạn mức"},
  ...(S.mem[S.shop] || []).map(m => ({ini: m.name.split(" ").slice(-2).map(x => x[0]).join("").toUpperCase(), name: m.name, role: m.role === "acc" ? "Kế toán" : m.role === "mgr" ? "Quản lý" : "Người xem", note: m.role === "acc" ? "Lập yêu cầu, duyệt trong hạn mức" : m.role === "mgr" ? "Duyệt lần 2 khi được chỉ định" : "Chỉ xem", chip: "Chờ chấp nhận", wait: true}))];
function memTab(own) {
  return `${head("Nhân viên và phân quyền", "", own ? '<button class="btn sm" data-do="invite">Mời nhân viên</button>' : "")}${ro(own)}
    <div class="box">${MEMS().map(m => `<div class="line"><i class="av">${esc(m.ini)}</i><div><b>${esc(m.name)}</b>${m.chip ? ` <span class="chip ${m.wait ? "o" : ""}">${m.chip}</span>` : ""}<div class="sub small">${m.role} · ${m.note}</div></div></div>`).join("")}</div>
    <h3 class="grp">Quy tắc duyệt</h3><div class="box">
    ${ordPick(ord(), !own)}
    <label class="line"><div><b>Hạn mức một người duyệt</b><div class="sub small">Vượt hạn mức cần thêm người thứ hai. Tối đa ${f(MAX)} VND</div></div><input class="in num" data-set="lim" inputmode="numeric" value="${f(limit())}" ${own ? "" : "disabled"}></label>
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
    ${kv([["Họ tên", w.name], ["Vai trò", w.title], ["Email", w.email || c[0]], ["Số điện thoại", w.phone || c[1]]])}
    <h3 class="grp">Mật khẩu</h3><div class="box"><div class="line"><div><b>Mật khẩu</b><div class="sub small">Đổi lần cuối 12/11/2026</div></div><button class="btn sm" data-do="pwd">Đổi mật khẩu</button></div></div>`;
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
      : `${kv([["Trạng thái", '<span class="chip">Chưa chia sẻ</span>'], ["VPBank đang xem", "Số lượng đơn"]])}${own ? '<div class="acts"><button class="btn sm" data-do="share">Chia sẻ doanh thu</button></div>' : ""}`}
    <h3 class="grp">Dữ liệu người mua</h3><div class="box"><div class="line"><div><b>Ẩn thông tin người mua</b><div class="sub small">Tên, số điện thoại, địa chỉ</div></div><span class="swt on">Luôn bật</span></div></div>`;
}
function settings(kind, force) {
  const own = S.role === "own", nav = kind === "acc" ? ACC_NAV : SYS_NAV, key = kind === "acc" ? "st" : "sy", tabs = Object.fromEntries(nav.flatMap(g => g[1]));
  if (force) S[key] = force;
  const t = tabs[S[key]] ? S[key] : nav[0][1][0][0];
  const body = {profile: profileTab, security: securityTab, noti: notiTab, store: storeTab, mem: memTab, share: shareTab, log: logTab}[t](own);
  return `<div class="hi"><h1>${kind === "acc" ? "Tài khoản" : "Cài đặt cửa hàng"}</h1></div><div class="setl"><nav class="snav card" aria-label="${kind === "acc" ? "Tài khoản" : "Cài đặt cửa hàng"}">${nav.map(([g, l]) => `<h3 class="grp">${g}</h3>${l.map(([k, v]) => `<button data-do="stab" data-g="${key}" data-t="${k}" ${t === k ? 'aria-current="page"' : ""}>${v}</button>`).join("")}`).join("")}
    ${kind === "acc" ? '<h3 class="grp">Khác</h3><button class="out" data-do="logout">Đăng xuất</button>' : ""}</nav><section class="card stab">${body}</section></div>`;
}
function loginView() {
  return `<div class="setup login"><section class="card big"><div class="tabs"><button data-do="signup">Đăng ký</button><button aria-selected="true">Đăng nhập</button></div><h1>Đăng nhập</h1>
    <form id="login" novalidate><label>Số điện thoại hoặc email<input class="in" name="u" autocomplete="username"></label>
    <p class="err" role="alert" hidden></p><p class="sub small">Nhân viên dùng số điện thoại hoặc email chủ shop đã mời. Bản demo chưa gửi mã xác thực.</p>
    <button class="btn p wide">Đăng nhập</button></form></section></div>`;
}
function bankView() {
  const s = D.shops[S.shop], all = whole(), ok = all.filter(o => o.state === "ok" && !noData(o)), fin = S.fin[S.shop], t = y => y.reduce((q, o) => q + o.got, 0);
  return `<div class="hi"><div><h1>${esc(s.name)}</h1><p class="sub">Dữ liệu đến hết ngày ${D.cutoff}</p></div></div><section class="card"><div class="tiles"><div class="tile c"><span>Tổng đơn</span><b>${cnt(all)}</b></div><div class="tile"><span>Đơn đã khớp</span><b>${cnt(ok)}</b></div>${fin ? `<div class="tile b"><span>Doanh thu đã xác minh</span><b class="num">${vnd(t(ok))}</b></div>` : ""}</div></section>
    <section class="card">${fin ? `<h2>Doanh thu đã xác minh theo kênh</h2>${kv(Object.keys(s.ch).map(c => [CH[c], f(t(ok.filter(o => o.ch === c)))]))}<p class="note g">Mục đích: ${esc(fin.purpose).toLowerCase()}. Hết hạn: ${fin.exp}. Chỉ gồm tiền đã nhận của các đơn đã khớp.</p>`
      : '<h2>Doanh thu chưa được chia sẻ</h2><p class="sub">Cần chủ shop đồng ý để xem doanh thu theo kênh.</p>'}</section>`;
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
    const r = rule(a), me = WHO[S.role], rc = a.msg ? RCPT(a, o) : null, last = a.by.length > 0, other = S.role === "own" ? "Kế toán" : "Chủ shop";
    ask(last ? "Đồng ý tạo việc" : "Tạo việc", `<p class="note">Tạo việc chỉ giao việc cho người thực hiện. Người đó vẫn phải tự làm và bấm Hoàn thành việc.</p><div><span class="sub">${esc(a.tname || a.name)}</span><div class="amt num">${vnd(a.amt)}</div></div>${kv([["Đơn hàng", o.id], ["Người tạo", `${me.name}, ${me.title.toLowerCase()}`], ["Người thực hiện", `${WHO[asgOf(a)].title} ${WHO[asgOf(a)].name}`], ["Hạn hoàn thành", dmy(dueOf(a))], ...(r.two ? [["Cần đồng ý", `${a.by.length + 1}/2 người`]] : []), ...(rc ? [["Gửi tới", rc[0]], ["Kênh gửi", chanOf(a, o)]] : [])])}${rc ? `<label class="chk"><input type="checkbox" name="c"> Đã kiểm tra người nhận (${rc[2].toLowerCase()})</label>` : ""}<p class="sub small">${r.two && !last ? `${other} cần đồng ý thì việc mới được giao.` : ""}</p>`, last ? "Đồng ý tạo việc" : "Tạo việc", d => {
      if (rc && !d.get("c")) return "Kiểm tra người nhận trước khi duyệt.";
      a.by.push(S.role); Object.assign(a, {two: r.two, why: r.why});
      say(`Duyệt ${r.two ? `lần ${a.by.length}` : ""}`.trim(), `${a.name}, ${f(a.amt)} VND`, o.id, null, `Quy tắc duyệt: ${r.why}`);
      if (r.two && a.by.length < 2) { a.st = "p2"; toast(`Đã gửi ${other.toLowerCase()}. Việc sẽ vào Việc cần làm khi ${other.toLowerCase()} đồng ý.`); return; }
      if (a.early) { const m = openAmt(o); a.st = "cancel"; recover(o, Math.abs(o.exp)); say("Hủy yêu cầu", "tiền đã về", o.id, BOT, "Sao kê ngân hàng"); toast(receipt(o, m) ? "Tiền đã về, yêu cầu đã tự hủy. Cần ghi sổ khoản đã nhận." : "Tiền đã về, yêu cầu đã tự hủy."); return; }
      a.st = "ok"; a.made = new Date().toTimeString().slice(0, 5); if (a.msg2) a.msg = a.msg2; say("Kiểm tra trước khi thực hiện", "chênh lệch chưa thay đổi", o.id, BOT, "Đối soát lại với sao kê mới nhất"); toast(`Đã thêm vào Việc cần làm. Giao cho ${WHO[asgOf(a)].name}, hạn ${dmy(dueOf(a))}.`);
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
  copy(a) {
    const box = $(`[data-msg="${a.oid + a.id}"]`), text = box ? box.value : entryText(a);
    const bad = () => { const t = document.createElement("textarea"); t.value = text; document.body.append(t); t.select(); const y = document.execCommand("copy"); t.remove(); toast(y ? "Đã sao chép." : "Không sao chép được."); };
    navigator.clipboard ? navigator.clipboard.writeText(text).then(() => toast("Đã sao chép."), bad) : bad();
  },
  did(a, o) {
    const out = a.kind === "claim" || a.kind === "refund", firm = out && !["Khách hàng", "Cửa hàng"].includes(a.kind === "refund" ? o.p : a.to), p = a.kind === "refund" ? o.p : a.to;
    ask(a.kind === "claim" ? "Xác nhận đã gửi" : a.kind === "refund" ? "Xác nhận đã hoàn" : a.rcpt ? "Xác nhận đã ghi sổ" : "Xác nhận đã sửa", `<label>Số tiền<input class="in num" name="m" inputmode="numeric" value="${f(a.amt)}"></label>
      <label><span class="lh">${a.kind === "claim" ? "Mã yêu cầu" : a.kind === "refund" ? "Mã hoàn tiền" : "Số chứng từ"}${firm ? `<button type="button" class="link" data-fill="${a.kind === "refund" ? "HT" : "YC"}-${o.id.slice(4)}">Lấy mã từ ${p} (mô phỏng)</button>` : ""}</span><input class="in" name="r" maxlength="40" placeholder="${firm ? "Nhập mã" : a.kind === "claim" ? "Ví dụ: Zalo 10:00" : "Ví dụ: BT-0123"}"></label>${out ? `<label>Ngày nhắc<input class="in" type="date" name="d" value="${NEXT}" min="2026-12-03"></label>` : ""}`, "Lưu", d => {
      const m = int(d.get("m")), r = d.get("r").trim(), rem = d.get("d");
      if (!m || m > a.amt) return `Số tiền từ 1 đến ${f(a.amt)}.`; if (!r) return "Nhập mã."; if (out && (!rem || rem < "2026-12-03")) return "Ngày nhắc phải sau 02/12/2026.";
      Object.assign(a, {sent: m, ref: r, rem: out ? dmy(rem) : "", st: a.kind === "claim" ? "track" : a.kind === "refund" ? "wait" : "closed"});
      if (a.kind === "loss") { recover(o, a.amt); S.acts[a.of].st = "closed"; }
      say(a.kind === "claim" ? "Đã gửi" : a.kind === "refund" ? "Đã hoàn tiền" : a.rcpt ? "Đã ghi sổ" : "Đã sửa", `${a.name}, ${f(m)} VND, mã ${r}`, o.id); toast(a.st === "closed" ? "Đã lưu." : `Đã lưu. Nhắc ngày ${a.rem}.`);
    });
  },
  full(a, o) {
    const m = a.kind === "claim" ? openAmt(o) : 0;
    if (a.kind === "claim" || openAmt(o) < 0) recover(o, Math.abs(o.exp));
    a.st = "closed"; if (a.kind === "claim" && receipt(o, m)) { say("Tiền đã về ngân hàng", a.name, o.id, BOT, "Sao kê ngân hàng"); toast("Đã lưu. Cần ghi sổ khoản đã nhận."); render(true); return; } say(a.kind === "refund" ? "Khách đã nhận tiền hoàn" : a.to === "Cửa hàng" ? "Đã tìm ra khoản thiếu" : "Tiền đã về ngân hàng", a.name, o.id, BOT, a.kind === "refund" ? `Xác nhận của ${o.p}` : "Sao kê ngân hàng");
    toast(ended(o) ? "Đơn đã hoàn tất." : "Đã lưu. Đơn còn việc chưa xong."); render(true);
  },
  half(a, o) {
    ask(`${a.to} trả một phần`, `<label>Số tiền đã nhận<input class="in num" name="m" inputmode="numeric" value="${f(Math.max(1, Math.round(openAmt(o) / 2000) * 1000))}"></label>`, "Lưu", d => {
      const m = int(d.get("m")); if (!m || m >= openAmt(o)) return `Số tiền phải nhỏ hơn ${f(openAmt(o))}.`;
      recover(o, m); Object.assign(a, {st: "part", esc: 0}); say("Đã thu một phần", `${f(m)} VND, còn thiếu ${f(openAmt(o))} VND`, o.id, BOT, "Sao kê ngân hàng"); receipt(o, m); toast(`Đã lưu. Còn thiếu ${f(openAmt(o))}.`);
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
        ${err}<div class="acts"><button class="btn" data-bk>Quay lại</button><button class="btn p" data-nx>Nhập ${f(ok)} dòng</button></div>`; })();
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
  reset() { FMSOnboarding.clearProfile(true); reset(); open_("#/bat-dau"); }, run: rerun, ai() { S.aiDown = false; render(true); }, back() { history.length > 1 ? history.back() : open_("#/hom-nay"); },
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
    const [r, id] = route(), name = r === "bat-dau" ? "Thiết lập" : r === "don" ? `Đơn ${id}` : r === "cai-dat" ? "Tài khoản" : r === "nhat-ky" ? "Nhật ký" : (NAV.find(x => x[0] === r) || [, , "Tổng quan"])[2];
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
  clearOrders() { S.q = S.ch = S.p = ""; S.tab = "all"; render(true); },
  skip() { S.ready = true; open_("#/hom-nay"); },
  first() {
    document.querySelectorAll(".setup button").forEach(b => b.disabled = true);
    const go = $('[data-do="first"]'); go.classList.add("busy"); go.innerHTML = `<span class="spin" aria-hidden="true"></span>Đang đối soát…`;
    run(() => { const x = {}; used().forEach(k => { if (!S.on[k]) x[k] = true; }); S.off[S.shop] = x; if (S.pick[S.shop]) S.ord[S.shop] = S.pick[S.shop]; say("Đồng ý nguồn dữ liệu", used().filter(k => S.on[k]).map(k => SRC[k][0]).join(", "), "", WHO.own); say("Đối soát lần đầu", `${cnt(whole())} đơn, ${cnt(live())} đơn cần xử lý`, "", BOT, `Dữ liệu ${D.shops[S.shop].from} đến ${D.cutoff}`); S.ready = true; open_("#/hom-nay"); toast(`Đã đối soát ${cnt(whole())} đơn, ${cnt(live())} đơn cần xử lý.`); });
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
  ckgo(el) { const k = el.dataset.k; if (k === "src") return open_("#/ket-noi"); if (k === "fee") { S.jump = "fees"; return open_("#/kenh"); } if (k === "share") { S.sy = "share"; return open_("#/he-thong"); } S.st = k; open_("#/cai-dat"); },
  feeok() { S.feeok[S.shop] = D.cutoff; say("Xác nhận biểu phí đối tác", "", "", null, "Đối chiếu với hợp đồng"); toast("Đã xác nhận biểu phí."); render(true); },
  stab(el) { S[el.dataset.g] = el.dataset.t; route()[0] === "nhat-ky" ? open_("#/he-thong") : render(true); },
  shopsw(el) { if (el.dataset.s !== S.shop) { setShop(el.dataset.s); toast(`Đã chuyển sang ${D.shops[S.shop].name}`); } else $("details.who").open = false; },
  goset() { $("details.who").open = false; open_("#/cai-dat"); },
  logout() { FMSOnboarding.clearProfile(); S.profile = null; S.auth = false; open_("#/dang-nhap"); },
  signup() { S.auth = true; S.profile = null; FMSOnboarding.clearProfile(); open_("#/bat-dau"); },
  mfa() { S.mfa[S.role] = !S.mfa[S.role]; say(S.mfa[S.role] ? "Bật xác thực 2 bước" : "Tắt xác thực 2 bước", ""); render(true); },
  devout(el) { S.dev[S.role] = devs().filter(x => x.id !== +el.dataset.n); say("Đăng xuất thiết bị", ""); toast("Đã đăng xuất thiết bị."); render(true); },
  devall() { S.dev[S.role] = devs().filter(x => x.cur); say("Đăng xuất thiết bị khác", ""); toast("Đã đăng xuất các thiết bị khác."); render(true); },
  pwd() {
    ask("Đổi mật khẩu", `<label>Mật khẩu hiện tại<input class="in" type="password" name="a" autocomplete="off"></label><label>Mật khẩu mới<input class="in" type="password" name="b" autocomplete="off"></label><label>Nhập lại mật khẩu mới<input class="in" type="password" name="c" autocomplete="off"></label><p class="sub small">Tối thiểu 8 ký tự, gồm chữ và số.</p>`, "Lưu", q => {
      const a = q.get("a"), b = q.get("b");
      if (!a) return "Nhập mật khẩu hiện tại."; if (b.length < 8 || !/\d/.test(b) || !/[a-zA-Z]/.test(b)) return "Mật khẩu mới chưa đủ mạnh."; if (b !== q.get("c")) return "Mật khẩu nhập lại không khớp."; if (a === b) return "Mật khẩu mới phải khác mật khẩu hiện tại.";
      say("Đổi mật khẩu", ""); toast("Đã đổi mật khẩu.");
    });
  },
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
      (S.mem[S.shop] = S.mem[S.shop] || []).push({name: n, role: q.get("r")}); inviteLogin(n, c, q.get("r")); say("Mời nhân viên", `${n}, ${{acc: "Kế toán", mgr: "Quản lý", view: "Người xem"}[q.get("r")]}`); toast("Đã gửi lời mời.");
    });
  },
  unshare() { delete S.fin[S.shop]; say("Ngừng chia sẻ doanh thu", ""); render(true); }};

function setShop(v) { S.shop = v; S.tab = "issue"; S.q = S.ch = S.p = S.wt = ""; S.on = {}; S.how = {}; S.step = 0; route()[0] === "don" ? open_("#/hom-nay") : render(); }
/* an invited accountant can sign in with the invited contact and lands in the role the owner chose */
const inviteLogin = (name, contact, role) => { if (["acc", "accountant"].includes(role)) FMSOnboarding.addStaff({companyName: S.profile.companyName, fullName: name, contact, role: "accountant"}); };
function signin() { S.auth = true; say("Đăng nhập", ""); open_(S.ready ? "#/hom-nay" : "#/bat-dau"); }
document.addEventListener("submit", e => {
  if (e.target.classList.contains("askf")) { e.preventDefault(); const q = e.target.elements.q.value.trim(), o = byId(e.target.dataset.oid); if (q) askAI(o, q, topic(o, q)); return; }
  if (e.target.id !== "login") return; e.preventDefault(); const q = new FormData(e.target), err = $(".err", e.target);
  const u = q.get("u").trim(), p = u && FMSOnboarding.login(u);
  if (!p) { err.textContent = u ? "Chưa có tài khoản với thông tin này. Đăng ký, hoặc nhờ chủ shop mời bạn." : "Nhập số điện thoại hoặc email."; err.hidden = false; return; }
  enter(p); if (p.role !== "owner") S.ready = true; signin();
});
/* ---------- events ---------- */
document.addEventListener("click", e => { const m = $("details.who[open]"); if (m && (!m.contains(e.target) || e.target.closest(".menu [role^=menuitem]"))) m.open = false; });
document.addEventListener("click", e => {
  const el = e.target.closest("[data-act],[data-do],[data-src],[data-tab],[data-wt],[data-ask],[data-go],[data-chf],[data-lf],[data-kt]"); if (!el || sheet.contains(el)) return;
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
  else if (d.wt) { S.wt = d.wt; if (route()[0] !== "viec") open_("#/viec"); else render(true); }
  else if (d.ask) { const o = byId(route()[1]); askAI(o, QS(o).find(x => x[1] === d.ask)[0], d.ask); }
  else if (d.chf) { e.preventDefault(); S.ch = d.chf; S.tab = "all"; S.q = S.p = ""; open_("#/don-hang"); }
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
  if (d.msg) { S.acts[d.msg].msg = v; return; }
  if (!d.set || d.set === "q") return;
  if (d.set === "ai") { S.aiDown = e.target.checked; render(true); }
  else if (d.set === "role") { S.role = v; S.wt = ""; render(true); }
  else if (d.set === "shop") setShop(v);
  else if (d.set === "alt") { S.alt[S.shop] = v; say("Chỉ định người duyệt thứ hai", v || "Bỏ chỉ định", "", null, "Áp dụng khi shop không có kế toán"); toast("Đã lưu."); render(true); }
  else if (d.set === "ord") { if (route()[0] === "bat-dau") { S.pick[S.shop] = v; return; } S.ord[S.shop] = v; say("Đổi quy tắc duyệt", ORD[v][0], "", WHO.own, "Quy tắc duyệt của cửa hàng"); toast("Đã lưu."); render(true); }
  else if (d.set === "ch") { S.ch = v; render(true); }
  else if (d.set === "lim") { const n = int(v); if (!n || n > MAX) toast(`Hạn mức từ 1 đến ${f(MAX)}.`); else if (n !== limit()) { S.lim[S.shop] = n; say("Đổi hạn mức một người duyệt", `${f(n)} VND`, "", WHO.own, "Quy tắc duyệt của cửa hàng"); toast("Đã lưu."); } render(true); }
  else { S[d.set] = v; $("#list").innerHTML = listHtml(); }
});
addEventListener("hashchange", () => { if (!["bat-dau", "dang-nhap"].includes(route()[0])) S.ready = true; render(); $("#main").focus({preventScroll: true}); });
if (!["bat-dau", "dang-nhap"].includes(route()[0])) S.ready = true;
render();
