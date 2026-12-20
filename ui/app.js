/* Demo UI. Data comes from data.js. State lives in memory; "Đặt lại" or a reload resets it.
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

const WHO = {
  acc: {name: "Lan Phương", title: "Kế toán", ini: "LP"},
  own: {name: "Hoàng Nam", title: "Chủ shop", ini: "HN"},
  rm: {name: "Thu Trang", title: "Cán bộ VPBank", ini: "TT"}};
const CH = {WEB: "Website", POS: "Tại quầy", SHOPEE: "Shopee", TIKTOK: "TikTok Shop"};
const SRC = {oms: ["Phần mềm bán hàng", "Đơn hàng, vận đơn, hoàn hủy", "KiotViet, Sapo, POS365"], bank: ["Tài khoản ngân hàng", "Sao kê tiền vào, tiền ra", ""], books: ["Sổ kế toán", "Doanh thu, phí, công nợ", "MISA, Fast, file Excel"],
  gateway: ["Cổng thanh toán, ví điện tử", "Giao dịch, phí", "VNPAY, MoMo, ZaloPay, VietQR"], carrier: ["Hãng giao hàng", "Tiền thu hộ (COD), phí giao hàng", "J&T, GHN, GHTK"], market: ["Sàn thương mại điện tử", "Đơn hàng, hoa hồng, thanh toán", "Shopee, TikTok Shop"]};

/* Channel advice: BRD V1 section 12. MCH-015 has none yet. */
const ADVICE = {
  "MCH-018": {
    POS: {rec: "Giữ nguyên", why: "Không có đơn cần xử lý.", vp: "SmartPOS", cmp: "Chỉ đổi nếu phí thấp hơn, báo cáo đầy đủ hơn và máy ổn định hơn máy đang dùng."},
    WEB: {rec: "Giữ COD, thử thêm QR trả trước", why: "Cả 8 đơn cần xử lý đều thuộc website, trong đó 2 đơn chưa về tiền COD. Nên thử QR trả trước với một nhóm khách để so sánh.", vp: "MerchantQR", cmp: "Phù hợp nếu có mã QR riêng cho từng đơn và phí thấp hơn phí COD."}},
  "MCH-011": {
    WEB: {rec: "Giữ cổng hiện tại, chặn thanh toán trùng", why: "1 đơn bị thanh toán trùng, 1 đơn COD giá trị lớn chưa về tiền.", vp: "EcomPay", cmp: "Cần chạy thử để so sánh phí, thời gian tiền về, tra soát và hoàn tiền trước khi đổi."},
    TIKTOK: {rec: "Giữ nguyên", why: "18/20 đơn đã khớp. Sàn tự thanh toán theo lịch, không đổi được cổng."},
    SHOPEE: {rec: "Giữ nguyên", why: "1 khoản phạt 15,000 cần khiếu nại. Sàn tự thanh toán theo lịch, không đổi được cổng."}}};

const P = {
  home: '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>', todo: '<rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8.500 12.500l2.500 2.500 4.500-5M9 4V2.500h6V4"/>', list: '<path d="M8 6h13M8 12h13M8 18h13M3.500 6h.01M3.500 12h.01M3.500 18h.01"/>',
  ok: '<path d="M5 12.500l4.500 4.500L19 7.500"/>', shop: '<path d="M4 9.500L5 4h14l1 5.500M5 10v10h14V10M4 9.500h16M9.500 20v-5.500h5V20"/>', log: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>',
  set: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>', back: '<path d="M15 5l-7 7 7 7"/>', go: '<path d="M9 5l7 7-7 7"/>', x: '<path d="M7 7l10 10M17 7L7 17"/>',
  run: '<path d="M20 11a8 8 0 10-2.300 6M20 5v6h-6"/>', copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4V4h11v1"/>', bank: '<path d="M4 10l8-5 8 5M5 10v8M10 10v8M14 10v8M19 10v8M3.500 20h17"/>', cash: '<rect x="3" y="7" width="18" height="11" rx="2"/><circle cx="12" cy="12.500" r="2.500"/>',
  msg: '<path d="M5 5h14a1 1 0 011 1v10a1 1 0 01-1 1h-8l-4 3.500V17H5a1 1 0 01-1-1V6a1 1 0 011-1z"/><path d="M8 10h8M8 13h5"/>',
  out: '<path d="M14 4h4a2 2 0 012 2v12a2 2 0 01-2 2h-4M10 16l-4-4 4-4M6 12h10"/>',
  mark: '<circle cx="12" cy="12" r="9"/><path d="M8 12.300l2.800 2.800L16 9.500"/>', clock: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>'};
const ic = (n, s = 20, w = 1.8) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]}</svg>`;
const logo = p => `<i class="pt" aria-hidden="true">${p === "Tiền mặt" ? ic("cash") : p === "Chuyển khoản" ? ic("bank") : p === "TikTok Shop" ? "TikTok" : p}</i>`;

/* ---------- state ---------- */
let S;
function reset() {
  S = {role: "acc", shop: "MCH-018", ready: false, step: 0, on: {}, aiDown: false, tab: "issue", wt: "", q: "", ch: "", p: "", log: [], off: {}, fin: {}, acts: {}, rec: {}, lim: {}, ask: {}, how: {}, st: "profile", fresh: {}, fee: {}, mem: {}, noti: {}, auth: true, mfa: {}, dev: {}, feeok: {}, ck: "", ckshut: {}};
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
const arank = (a, b) => rank(byId(a.oid), byId(b.oid)) || a.id.localeCompare(b.id);
const now = () => new Date().toLocaleTimeString("vi-VN", {hour: "2-digit", minute: "2-digit"});
const say = (what, detail, oid, who) => S.log.unshift({shop: S.shop, who: who || WHO[S.role], what, detail, oid, t: now()});
const BOT = {name: "Hệ thống", title: "Tự động"};

/* Second approval: above the limit (claims to the same partner are added up) or any change to the books */
function rule(a) {
  if (a.two != null) return a;
  if (a.kind === "book" || a.kind === "loss") return {two: true, why: a.rcpt ? "áp dụng cho mọi bút toán ghi vào sổ kế toán" : "áp dụng cho mọi lần sửa sổ kế toán"};
  const single = a.kind !== "claim" || ["Khách hàng", "Cửa hàng"].includes(a.to), shop = byId(a.oid).shop;
  const sum = single ? a.amt : Object.values(S.acts).filter(x => byId(x.oid).shop === shop && x.kind === "claim" && x.to === a.to && !["rej", "cancel"].includes(x.st)).reduce((t, x) => t + x.amt, 0);
  if (a.amt > limit()) return {two: true, why: `trên ${f(limit())} VND`};
  if (sum > limit()) return {two: true, why: `tổng yêu cầu gửi ${a.to} là ${f(sum)}, trên ${f(limit())} VND`};
  return {two: false, why: `đến ${f(limit())} VND, không sửa sổ kế toán`};
}
const mine = a => (S.role === "acc" && ["p1", "back"].includes(a.st)) || (S.role === "own" && a.st === "p2");
const ST = {p1: ["Chờ kế toán duyệt", "o"], p2: ["Chờ chủ shop duyệt", "o"], back: ["Chờ bổ sung", "o"], ok: ["Chờ thực hiện", "s"], track: ["Chờ phản hồi", "s"], part: ["Đã thu một phần", "o"],
  no: ["Đối tác từ chối", "r"], wait: ["Chờ xác nhận hoàn tiền", "s"], rej: ["Đã từ chối", "n"], cancel: ["Tiền đã về", "g"], closed: ["Hoàn tất", "g"]};
const chip = ([t, c]) => `<span class="chip ${c}">${t}</span>`;
const lead = o => ["p2", "back", "no", "part", "p1", "ok", "track", "wait"].map(s => actsOf(o).find(x => x.st === s)).find(Boolean);
function status(o) {
  if (noData(o)) return ["Thiếu dữ liệu", "n"];
  if (o.state === "ok") return ["Đã khớp", "g"];
  if (o.state === "wait") return ["Đang về", "s"];
  return isShut(o) ? ["Hoàn tất", "g"] : isDrop(o) ? ["Đã từ chối", "n"] : ST[lead(o).st];
}
const diff = o => { const v = openAmt(o); return v > 0 ? `<span class="neg">Thiếu ${f(v)}</span>` : v < 0 ? `<span class="warn">Thừa ${f(v)}</span>` : '<span class="sub">0</span>'; };
const nextOf = o => noData(o) || o.state === "ok" || ended(o) ? "" : o.state === "wait" ? `Hạn ${o.grace}` : lead(o).name;

/* ---------- frame ---------- */
const NAV = [["hom-nay", "home", "Tổng quan"], ["viec", "todo", "Việc cần làm"], ["don-hang", "list", "Đơn hàng"], ["kenh", "shop", "Kênh bán"], ["nhat-ky", "log", "Nhật ký"]];
const route = () => { const [a, b] = location.hash.replace(/^#\/?/, "").split("/"); return [a || (S.ready ? "hom-nay" : "bat-dau"), b]; };
const queue = () => shopActs().filter(mine).sort(arank);
const todoN = () => queue().length + (S.role === "acc" ? shopActs().filter(a => a.st === "ok").length : 0);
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
    ${setup ? '<button data-do="skip">Bỏ qua thiết lập</button>' : ""}<button data-do="reset">Đặt lại</button>`;
  const login = route()[0] === "dang-nhap", w = WHO[setup ? "own" : S.role], s = D.shops[S.shop], cur = route()[0], n = todoN(), bare = setup || login || S.role === "rm";
  $("#head").innerHTML = `<a class="brand" href="#/${login ? "dang-nhap" : setup ? "bat-dau" : "hom-nay"}">${ic("mark", 28, 2)}<span>Đối soát doanh thu</span></a>${login ? "" : `<div class="shop"><b>${esc(s.name)}</b><span>${s.type} · ${S.shop}</span></div>`}
    ${login ? "" : `<details class="who"><summary aria-label="Tài khoản"><i>${w.ini}</i><div><b>${w.name}</b><span>${w.title}</span></div></summary><div class="menu" role="menu">
      <div class="mhead"><i class="av">${w.ini}</i><div><b>${w.name}</b><span>${CONTACT[setup ? "own" : S.role] ? CONTACT[setup ? "own" : S.role][0] : w.title}</span></div></div>
      ${S.role === "rm" && !setup ? "" : `<div class="msec"><span class="mlab">Cửa hàng</span>${Object.entries(D.shops).map(([k, x]) => `<button role="menuitemradio" aria-checked="${k === S.shop}" data-do="shopsw" data-s="${k}"><i class="sav">${esc(x.name[0])}</i><span><b>${esc(x.name)}</b><small>${x.type} · ${k}</small></span>${k === S.shop ? ic("ok", 16, 2.4) : ""}</button>`).join("")}</div>`}
      <div class="msec">${setup || S.role === "rm" ? "" : `<button role="menuitem" data-do="goset">${ic("set", 18)}Cài đặt</button><a role="menuitem" href="#/nhat-ky">${ic("log", 18)}Nhật ký hoạt động</a>`}<button role="menuitem" data-do="fb">${ic("msg", 18)}Gửi góp ý</button></div>
      <div class="msec"><button role="menuitem" data-do="logout">${ic("out", 18)}Đăng xuất</button></div></details>`}`;
  $("#shell").classList.toggle("bare", bare);
  $("#nav").hidden = bare;
  $("#nav").innerHTML = NAV.map(([k, i, t]) => `<a href="#/${k}" data-k="${k}" ${cur === k || (k === "don-hang" && cur === "don") ? 'aria-current="page"' : ""}>${ic(i)}<span>${t}</span>${k === "viec" && n ? `<span class="badge" aria-label="${n} việc">${n}</span>` : ""}</a>`).join("");
}
function render(keep) {
  frame(); const fb = $("#fb"); fb.innerHTML = `${ic("msg", 18, 1.8)}<span>Góp ý</span>`; fb.classList.toggle("low", ["bat-dau", "dang-nhap"].includes(route()[0]) || S.role === "rm");
  const [a, b] = route(), V = {"bat-dau": setupView, "hom-nay": home, viec: work, "don-hang": ordersView, kenh: channels, "nhat-ky": logView, "cai-dat": settings, don: () => detail(b)};
  $("#main").innerHTML = a === "dang-nhap" || !S.auth ? loginView() : a === "bat-dau" ? setupView() : S.role === "rm" ? bankView() : (V[a] || home)();
  if (!keep) scrollTo(0, 0);
}
const open_ = h => { if (location.hash === h) render(); else location.hash = h; };

/* ---------- first-time setup ---------- */
const swLine = (k, on, dis) => `<div class="line"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]}</div><div class="sub small">${k === "bank" ? D.shops[S.shop].bank : SRC[k][2]}</div></div><span class="swt${on ? " on" : ""}">${on ? "Đã kết nối" : "Chưa kết nối"}</span><button class="sw" role="switch" aria-checked="${on}" aria-label="${SRC[k][0]}" data-src="${k}" ${dis ? "disabled" : ""}></button></div>`;
/* how each source is linked: sign in and grant read access, VPBank NEO consent, or a file export */
const isVP = () => D.shops[S.shop].bank === "VPBank";
const how = k => (S.how || {})[k];
const pick = k => (k === "bank" ? [D.shops[S.shop].bank] : SRC[k][2].split(", ").filter(x => !/Excel/.test(x)));
const RANGE = () => `${D.shops[S.shop].from.slice(0, 5)}–${D.cutoff.slice(0, 5)}`;
function srcLine(k) {
  const h = S.on[k] && how(k), ex = k === "bank" ? `${D.shops[S.shop].bank} · ${isVP() ? "Kết nối trực tiếp" : "Tải sao kê Excel, CSV"}` : SRC[k][2];
  const st = !S.on[k] ? "" : h && h.kind === "file" ? `Đã tải file ${RANGE()}` : h && h.kind === "neo" ? "Đã kết nối qua VPBank NEO" : `Đã kết nối${h && h.name ? " " + h.name : ""}`;
  const acts = S.on[k] ? `<span class="swt on">${st}</span><button class="link" data-do="unlink" data-s="${k}">Gỡ</button>`
    : `${k !== "bank" ? `<button class="btn sm" data-do="link" data-s="${k}">Kết nối</button>` : isVP() ? `<button class="btn sm" data-do="link" data-s="bank">Kết nối qua VPBank NEO</button>` : ""}<button class="btn sm${k === "bank" && !isVP() ? "" : " ghost"}" data-do="upl" data-s="${k}">Tải file lên</button>`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]}</div><div class="sub small">${ex}</div></div><div class="srcact">${acts}</div></div>`;
}
/* a source got linked: in Settings it also clears a pause and goes to the log */
function linked(k, h) {
  S.on[k] = true; S.how[k] = h;
  if (route()[0] === "cai-dat") { delete offSrc()[k]; say("Kết nối nguồn dữ liệu", `${SRC[k][0]}: ${h.kind === "file" ? "tải file" : h.kind === "neo" ? "VPBank NEO" : h.name}`); toast("Đã lưu."); }
}
const RUNS = ["Tải đơn hàng, sao kê và sổ kế toán", "Ẩn thông tin người mua", "Tính số tiền dự kiến nhận theo biểu phí đối tác", "Đối chiếu với sao kê ngân hàng", "Phân loại chênh lệch, lập đề xuất xử lý"];
const runList = () => `<ol class="run">${RUNS.map((t, i) => `<li><i>${i + 1}</i>${t}</li>`).join("")}</ol>`;
function setupView() {
  const n = S.step, all = used(), on = all.filter(k => S.on[k]), B = ["Kết nối dữ liệu", "Người duyệt", "Đối soát"];
  const body = n === 0 ? `<h1>Kết nối dữ liệu</h1><p class="sub">Đối chiếu đơn hàng với tiền về tài khoản, phát hiện khoản trả thiếu, trả chậm và ghi sổ sai.</p>
      <p class="sub small">Chỉ đọc dữ liệu, không thay đổi phần mềm của shop.</p>
      <div class="box">${all.map(srcLine).join("")}</div>
      <div class="acts">${on.length < all.length ? `<button class="btn ${on.length ? "" : "p"}" data-do="allon">Dùng dữ liệu mẫu cho cả ${all.length} nguồn</button>` : ""}${on.length ? `<button class="btn p" data-do="next">Tiếp tục</button>` : ""}</div>
      ${on.length && on.length < all.length ? '<p class="note w">Đơn thuộc nguồn chưa kết nối sẽ không được đối soát.</p>' : ""}${all.some(k => S.on[k] && how(k) && how(k).kind === "file") ? '<p class="note w">File không tự cập nhật. Tải file mới tại Cài đặt › Kết nối dữ liệu.</p>' : ""}`
    : n === 1 ? `<h1>Phân quyền duyệt</h1><p class="sub">Yêu cầu đòi tiền, hoàn tiền và sửa sổ kế toán phải được duyệt trước khi thực hiện.</p>${approvers()}
      <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="next">Tiếp tục</button></div>`
    : `<h1>Đối soát lần đầu</h1><p class="sub">Tìm thấy ${cnt(whole())} đơn hàng từ ${D.shops[S.shop].from} đến ${D.cutoff}. Sau lần đầu, hệ thống tự đối soát hằng ngày.</p>
      <h2 class="runh">Hệ thống sẽ thực hiện</h2>${runList()}
      <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="first">Bắt đầu đối soát</button></div>`;
  return `<div class="setup"><ol class="steps3">${B.map((t, i) => `<li class="${i < n ? "y" : i === n ? "now" : ""}"><i>${i < n ? ic("ok", 13, 3) : i + 1}</i><span>${t}</span></li>`).join("")}</ol>
    <section class="card big">${body}</section></div>`;
}
const approvers = dis => `<div class="box"><div class="line"><i class="av">LP</i><div><b>Lan Phương</b><div class="sub small">Kế toán. Lập yêu cầu, tự duyệt khoản trong hạn mức</div></div></div>
  <div class="line"><i class="av">HN</i><div><b>Hoàng Nam</b><div class="sub small">Chủ shop. Duyệt cuối khoản vượt hạn mức và mọi lần sửa sổ kế toán</div></div></div>
  <label class="line"><div><b>Hạn mức kế toán tự duyệt</b><div class="sub small">Vượt hạn mức cần chủ shop duyệt. Tối đa ${f(MAX)} VND</div></div><input class="in num" data-set="lim" inputmode="numeric" value="${f(limit())}" ${dis ? "disabled" : ""}></label></div>`;

/* ---------- home ---------- */
const actRow = a => { const o = byId(a.oid); return `<button class="row" data-go="${o.id}">${logo(o.p)}<span class="t">${a.name}${o.pr === "P0" && a.kind !== "book" ? '<span class="chip r">Ưu tiên</span>' : ""}</span><span class="a num">${f(a.amt)}</span><span class="d">${o.short}</span><span class="e">${chip([ST[a.st][0] + (rule(a).two && a.st === "p1" ? " (1/2)" : a.st === "p2" ? " (2/2)" : ""), ST[a.st][1]])}</span></button>`; };
const followRow = a => `<button class="fol" data-go="${a.oid}"><span><b>${a.to}</b><small>${a.st === "track" || a.st === "wait" ? "Nhắc ngày " + a.rem : ST[a.st][0]}</small></span><b class="num">${f(a.kind === "claim" ? openAmt(byId(a.oid)) : a.amt)}</b></button>`;
/* owner's setup checklist on the home screen, like Sapo's: one open item at a time, hidden when all done */
function checklist() {
  if (S.role !== "own") return "";
  const u = used(), on = u.filter(k => !offSrc()[k]).length, n = notiOf();
  const L = [["first", "Đối soát lần đầu", `Đã đối soát ${cnt(whole())} đơn.`, true],
    ["src", "Kết nối đủ nguồn dữ liệu", `Đã kết nối ${on}/${u.length} nguồn.`, on === u.length, "Kết nối dữ liệu"],
    ["fee", "Kiểm tra biểu phí đối tác", "Đối chiếu với hợp đồng để tính đúng số tiền dự kiến nhận.", !!S.feeok[S.shop], "Xem biểu phí"],
    ["noti", "Nhận thông báo qua Zalo", "Tóm tắt hằng ngày và cảnh báo khoản quá hạn.", !!n.zalo, "Cài thông báo"],
    ["security", "Bật xác thực 2 bước", "Yêu cầu mã OTP khi đăng nhập trên thiết bị mới.", !!S.mfa.own, "Bật xác thực"],
    ["share", "Chia sẻ doanh thu với VPBank", "Không bắt buộc. Dùng để xét hạn mức thấu chi, ứng tiền trước.", !!S.fin[S.shop], "Xem chi tiết"]];
  const done = L.filter(x => x[3]).length; if (done === L.length) return "";
  const cur = L.find(x => x[0] === S.ck && !x[3]) || L.find(x => !x[3]), shut = S.ckshut[S.shop];
  return `<section class="card ck"><button class="ckh" data-do="ckfold" aria-expanded="${!shut}"><span><b>Hoàn tất thiết lập</b><small>Đã hoàn thành ${done}/${L.length} bước</small></span>${ic(shut ? "go" : "back", 18)}</button>
    <div class="ckbar"><i style="width:${done / L.length * 100}%"></i></div>
    ${shut ? "" : `<ol class="cklist">${L.map(([k, h, d, ok, b]) => `<li class="${ok ? "y" : ""}${k === cur[0] ? " open" : ""}"><button class="cki" data-do="ckopen" data-k="${k}" ${ok ? "disabled" : ""}><i>${ok ? ic("ok", 13, 3) : ""}</i><span>${h}</span></button>${k === cur[0] ? `<div class="ckd"><p class="sub small">${d}</p><button class="btn p sm" data-do="ckgo" data-k="${k}">${b}</button></div>` : ""}</li>`).join("")}</ol>`}</section>`;
}
function home() {
  const all = whole(), L = live(), wait = all.filter(o => o.state === "wait" && !noData(o)), miss = cnt(all.filter(noData)), drop = cnt(all.filter(o => o.state === "issue" && isDrop(o)));
  const ok = cnt(all.filter(fine)), N = cnt(all), sum = x => x.reduce((t, o) => t + Math.abs(openAmt(o)), 0), short = sum(L.filter(o => openAmt(o) > 0)), cust = sum(L.filter(o => o.cust && openAmt(o) > 0)), over = sum(L.filter(o => openAmt(o) < 0));
  const q = [...queue(), ...(S.role === "acc" ? shopActs().filter(a => a.st === "ok").sort(arank) : [])], fol = shopActs().filter(a => ["track", "part", "no", "wait"].includes(a.st));
  const first = shopActs().filter(a => a.st === "p1").length, bar = [[ok, "#00a14b", "đã khớp"], [cnt(wait), "#6fb3c9", "đang về"], [cnt(L), "#e0892b", "cần xử lý"], [drop, "#8d959d", "đã từ chối"], [miss, "#c3c9cf", "thiếu dữ liệu"]].filter(x => x[0]);
  return `<div class="hi"><div><h1>Tổng quan</h1><p class="sub">Dữ liệu đến hết ngày ${D.cutoff}</p></div><button class="btn sm" data-do="run">${ic("run", 16, 2)}Đối soát lại</button></div>
  ${checklist()}<section class="card"><p class="sumline"><b>${N} đơn đã đối soát.</b> ${bar.map(([n, , t]) => `${n} ${t}`).join(", ").replace(/^./, c => c.toUpperCase())}.</p><div class="tiles">
      <button class="tile b" data-tab="issue"><span>Cần xử lý</span><b class="num">${cnt(L)} đơn</b><small>${[short ? `Còn thiếu ${vnd(short)}` : "", cust ? `Trong đó khách còn nợ ${vnd(cust)}` : "", over ? `Thu thừa của khách ${vnd(over)}` : ""].filter(Boolean).join("<br>") || "Không có chênh lệch"}</small></button>
      <button class="tile" data-tab="ok"><span>Đã khớp</span><b class="num">${ok} đơn</b><small>Đã nhận đủ tiền, sổ ghi đúng</small></button>
      <button class="tile c" data-tab="wait"><span>Đang về</span><b class="num">${cnt(wait)} đơn</b><small>${vnd(wait.reduce((t, o) => t + o.net, 0))}, chưa đến hạn thanh toán</small></button></div>
    <div class="bar" aria-hidden="true">${bar.map(([n, c]) => `<i style="flex:${n};background:${c}"></i>`).join("")}</div>
</section>
  <div class="two"><section class="card"><header><h2>Việc cần làm</h2>${q.length > 5 ? '<a class="link" href="#/viec">Xem tất cả</a>' : ""}</header>
      ${q.slice(0, 5).map(actRow).join("") || `<div class="empty">${ic("mark", 20, 2)}<p><b>${miss === N ? "Chưa đủ dữ liệu để đối soát" : "Không có việc cần làm"}</b></p><p>${miss === N ? "Bật lại nguồn dữ liệu trong Cài đặt." : S.role === "own" && first ? `${first} yêu cầu đang chờ kế toán duyệt.` : ""}</p></div>`}${S.role === "acc" && cnt(L) > L.filter(o => o.id).length ? `<p class="note">Bản demo mở chi tiết ${L.filter(o => o.id).length}/${cnt(L)} đơn cần xử lý.</p>` : ""}</section>
    <section class="card"><header><h2>Chờ phản hồi</h2></header>${fol.length ? fol.map(followRow).join("") : '<p class="sub">Chưa có yêu cầu nào được gửi.</p>'}</section></div>`;
}

/* ---------- work list ---------- */
const WT = {duyet: ["Chờ duyệt", a => mine(a)], lam: ["Cần làm", a => a.st === "ok"], cho: ["Đã gửi", a => ["track", "part", "no", "wait"].includes(a.st)], xong: ["Đã xong", a => END.includes(a.st)]};
function work() {
  const A = shopActs().sort(arank), n = k => A.filter(WT[k][1]).length, t = S.wt || "duyet", r = A.filter(WT[t][1]);
  const other = A.filter(a => S.role === "acc" ? a.st === "p2" : ["p1", "back"].includes(a.st)).length;
  const none = {duyet: "Không có yêu cầu chờ duyệt.", lam: "Không có việc cần làm.", cho: "Chưa có yêu cầu nào được gửi.", xong: "Chưa có việc nào xong."}[t];
  return `<div class="hi"><h1>Việc cần làm</h1></div><section class="card"><div class="tabs" role="tablist">${Object.keys(WT).map(k => `<button role="tab" aria-selected="${t === k}" data-wt="${k}">${WT[k][0]}<em>${n(k)}</em></button>`).join("")}</div>
    <div class="rows">${r.map(actRow).join("") || `<div class="empty"><p>${none}</p></div>`}</div>${t === "duyet" && other ? `<p class="note">${other} yêu cầu đang chờ ${S.role === "acc" ? "chủ shop" : "kế toán"} duyệt.</p>` : ""}</section>`;
}

/* ---------- orders ---------- */
const TABS = {issue: ["Cần xử lý", o => o.state === "issue" && !ended(o)], wait: ["Đang về", o => o.state === "wait"], ok: ["Hoàn tất", o => o.state === "ok" || (o.state === "issue" && isShut(o))], all: ["Tất cả", () => true]};
function rowsNow() {
  const q = S.q.trim().toLowerCase();
  return inShop().filter(o => TABS[S.tab][1](o) && (!S.ch || o.ch === S.ch) && (!S.p || o.p === S.p) && (!q || [o.id, o.title || "", o.p, ...(o.chain || []).map(c => c[1])].join(" ").toLowerCase().includes(q)))
    .sort((a, b) => a.state === "issue" && b.state === "issue" ? rank(a, b) : a.state === "issue" ? -1 : b.state === "issue" ? 1 : b.id.localeCompare(a.id));
}
function listHtml() {
  const r = rowsNow();
  if (!r.length) return '<div class="empty"><p>Không tìm thấy đơn hàng.</p></div>';
  return `<div class="wrap list"><table><thead><tr><th>Đơn hàng</th><th class="num">Phải về</th><th class="num">Đã về</th><th class="num">Chênh lệch</th><th>Xử lý</th></tr></thead><tbody>
    ${r.map(o => `<tr data-go="${o.id}"><td><div class="od">${logo(o.p)}<div><a href="#/don/${o.id}">${o.title && o.state === "issue" ? o.title : o.id}</a><div class="sub small">${o.state === "issue" ? o.id + " · " : ""}${CH[o.ch]} · ${o.p}</div></div></div></td><td class="num">${o.net != null || o.got + o.exp ? f(o.net == null ? o.got + o.exp : o.net) : '<span class="sub">Chưa xác định</span>'}</td><td class="num">${sg(o.got)}</td><td class="num">${o.state === "issue" ? diff(o) : '<span class="sub">0</span>'}</td><td>${o.state === "issue" ? `<div>${nextOf(o)}</div>` : ""}${o.state === "wait" && !noData(o) ? `<span class="chip s">${nextOf(o)}</span>` : chip(status(o))}</td></tr>`).join("")}</tbody></table></div>
    <div class="cards">${r.map(o => `<button class="row" data-go="${o.id}">${logo(o.p)}<span class="t">${o.state === "issue" ? o.title : o.id}</span><span class="a num">${o.state === "issue" ? diff(o) : f(o.net || 0)}</span><span class="d">${o.state === "issue" ? o.short : `${CH[o.ch]} · ${o.p}`}</span><span class="e">${chip(status(o))}</span></button>`).join("")}</div>`;
}
function ordersView() {
  const all = inShop(), uniq = k => [...new Set(all.map(o => o[k]))];
  return `<div class="hi"><h1>Đơn hàng</h1><span class="sub small">Bản demo mở chi tiết ${all.length}/${cnt(whole())} đơn. Đơn vị: VND</span></div><section class="card"><div class="tabs" role="tablist">${Object.entries(TABS).map(([k, [t, fn]]) => `<button role="tab" aria-selected="${S.tab === k}" data-tab="${k}">${t}<em>${all.filter(fn).length}</em></button>`).join("")}</div>
    <div class="filters"><input class="in" type="search" data-set="q" placeholder="Mã đơn, vận đơn, giao dịch" aria-label="Tìm đơn" value="${esc(S.q)}">
      <select class="in" data-set="ch" aria-label="Kênh"><option value="">Tất cả kênh</option>${uniq("ch").map(c => `<option value="${c}" ${S.ch === c ? "selected" : ""}>${CH[c]}</option>`).join("")}</select>
      <select class="in" data-set="p" aria-label="Đối tác"><option value="">Tất cả đối tác</option>${uniq("p").map(c => `<option ${S.p === c ? "selected" : ""}>${c}</option>`).join("")}</select></div><div id="list">${listHtml()}</div></section>`;
}

/* ---------- one order ---------- */
const kv = r => `<dl class="kv">${r.map(([k, v, c]) => `<div class="${c || ""}"><dt>${k}</dt><dd class="num">${v}</dd></div>`).join("")}</dl>`;
const chain = o => `<ol class="chain">${o.chain.map(x => OWED.includes(o.rc) && S.rec[o.id] && x[2] === "miss" ? [x[0], openAmt(o) ? "Đã nhận một phần" : "Đã nhận", openAmt(o) ? "wait" : "ok", ""] : x).map(([k, t, s, d]) => `<li class="${s}"><i>${s === "ok" ? ic("ok", 13, 3) : s === "miss" ? ic("x", 13, 3) : ""}</i><div><b>${k}</b>${d ? `<time>${d}</time>` : ""}<span>${t}</span></div></li>`).join("")}</ol>`;
function detail(id) {
  const o = byId(id), back = `<button class="link back" data-do="back">${ic("back", 16, 2.2)} Quay lại</button>`;
  if (!o || o.shop !== S.shop) return `${back}<section class="card"><h1>Không tìm thấy đơn hàng</h1><p class="sub">Đơn không tồn tại hoặc không thuộc shop này.</p></section>`;
  if (noData(o)) return `${back}<section class="card"><h1>${id}</h1><p>Thiếu dữ liệu, chưa đối soát được. Nguồn của đơn này đang tắt.</p><div class="acts"><a class="btn" href="#/cai-dat">Mở Cài đặt</a></div></section>`;
  const v = openAmt(o), shut = o.state === "issue" && ended(o), done = o.state === "ok" || shut;
  const pend = actsOf(o).find(x => x.rcpt && !END.includes(x.st));
  const [lab, amt, col] = o.state === "ok" ? ["Đã về tài khoản", o.got, "pos"] : o.state === "wait" ? ["Tiền đang về", o.net, "info"] : isShut(o) ? ["Hoàn tất", 0, "pos"] : v === 0 && pend ? ["Cần ghi sổ", pend.amt, ""] : v > 0 ? ["Còn thiếu", v, "neg"] : v < 0 ? ["Thu thừa, sau phí", -v, "warn"] : [o.rc === "TRANSFER_UNMATCHED" || o.rc === "ORDER_MAPPING_ERROR" ? "Cần gắn lại đơn" : "Cần sửa sổ kế toán", o.acts.length ? o.acts[o.acts.length - 1].amt : host(o).acts[0].amt, ""];
  const guess = o.rc === "TRANSFER_UNMATCHED" ? '<p class="note w">Gợi ý theo số tiền và thời gian, chưa có mã đơn xác nhận. Kế toán kiểm tra trước khi gắn.</p>' : "";
  const why = o.state === "ok" ? "<p>Đơn hàng, sao kê và sổ kế toán đã khớp.</p>" : S.aiDown ? `<p>${o.short}</p><p class="note w">Chưa tải được phần giải thích. Số liệu không bị ảnh hưởng. <button class="link" data-do="ai">Thử lại</button></p>` : `<p>${o.why}</p><p><b>Đề xuất:</b> ${o.todo}</p>${guess}`;
  const top = `<section class="card case"><div class="ct">${logo(o.p)}<div><h1>${o.title || "Đã nhận đủ"}</h1><p class="sub">${o.id} · ${CH[o.ch]} · đặt ${o.date}</p></div><div class="amt ${col}"><span>${lab}</span><b class="num">${vnd(amt)}</b></div></div><div class="why">${why}</div></section>`;
  if (o.state === "ok") return `${back}${top}`;
  const calc = `<section class="card"><h2>Lịch sử đơn hàng</h2>${chain(o)}</section>
    <section class="card cols">${o.calc.length ? `<div><h2>Số tiền</h2>${kv([...o.calc.map(([k, n], i) => [k, sg(n), i === o.calc.length - 1 ? "sum" : ""]), ["Đã về tài khoản", sg(o.got + (OWED.includes(o.rc) ? S.rec[o.id] || 0 : 0))]])}</div>` : `<div><h2>Số tiền</h2><p class="sub">Không phát sinh phí.</p></div>`}
      <div><h2>Hạn thanh toán</h2>${o.dates.length ? kv(o.dates) + (o.terms ? `<p class="sub small terms">${o.terms}</p>` : "") : '<p class="sub">Không có hạn thanh toán.</p>'}</div></section>`;
  const A = actsOf(o), side = o.state === "wait" ? `<section class="card"><h2>Chưa đến hạn thanh toán</h2><p class="sub">Không cần liên hệ ${o.p}. Hệ thống kiểm tra lại ngày ${o.review}.</p></section>`
    : `<section class="card"><h2>Xử lý</h2>${o.same ? `<p class="note">Xử lý chung với đơn <a class="link" href="#/don/${o.same}">${o.same}</a>.</p>` : ""}${A.map(prop).join("")}</section>${askBox(o)}`;
  return `${back}<div class="cg"><div class="g1">${top}</div><div class="g2">${side}</div><div class="g3">${calc}</div></div>`;
}

const ASKS = {
  tinh: ["Cách tính số tiền", o => o.calc.length ? o.calc.map(([k, n]) => `${k}: ${sg(n)}`).join(". ") + `. Đã về tài khoản: ${sg(o.got)}.` : o.why],
  ai: ["Người duyệt", o => actsOf(o).map(a => { const r = rule(a); return `${a.name}: ${r.two ? "kế toán, sau đó chủ shop" : "kế toán"} (${r.why}).`; }).join(" ")],
  ho: ["Hệ thống có tự thực hiện không", o => actsOf(o).some(a => a.msg) ? "Không. Kế toán gửi tin hoặc hoàn tiền, sau đó nhập mã để theo dõi." : "Không. Kế toán sửa trên phần mềm, sau đó nhập số chứng từ."]};
const askBox = o => S.aiDown ? "" : `<section class="card"><h2>Hỏi AI</h2><div class="asks">${Object.entries(ASKS).map(([k, [t]]) => `<button class="pill" data-ask="${k}" aria-pressed="${S.ask[o.id] === k}">${t}</button>`).join("")}</div>${S.ask[o.id] ? `<p class="ans">${ASKS[S.ask[o.id]][1](o)}</p>` : ""}</section>`;

/* action card */
const toWho = a => a.to === "Cửa hàng" ? "ca thu ngân" : a.to === "Khách hàng" ? "khách" : a.to;
const VERB = a => a.rcpt ? "ghi sổ" : a.kind === "claim" ? (a.to === "Cửa hàng" ? "kiểm tra" : `gửi yêu cầu cho ${a.to}`) : a.kind === "refund" ? "hoàn tiền" : a.kind === "link" ? "gắn lại đơn" : "sửa sổ kế toán";
const PATH = a => ["Duyệt", ...(a.kind === "claim" ? [a.to === "Cửa hàng" ? "Kiểm tra" : `Gửi ${a.to}`, a.to === "Cửa hàng" ? "Kết quả" : "Nhận tiền"] : a.kind === "refund" ? ["Hoàn tiền", "Xác nhận"] : [a.kind === "link" ? "Gắn lại đơn" : a.rcpt ? "Ghi sổ" : "Sửa sổ kế toán"])];
function prop(a) {
  const o = byId(a.oid), r = rule(a), k = a.oid + a.id, acc = S.role === "acc", B = (d, t, c = "") => `<button class="btn sm ${c}" data-act="${d}" data-k="${k}">${t}</button>`;
  const path = PATH(a), at = {p1: 0, p2: 0, back: 0, ok: 1, track: 2, part: 2, no: 2, wait: 2, closed: 9, cancel: 9, rej: -1}[a.st];
  const line = p => { const y = a.by.includes(p), z = a.rejBy === p && a.st === "rej"; return `<li class="${y ? "y" : z ? "z" : ""}"><i>${y ? ic("ok", 11, 4) : z ? ic("x", 11, 4) : ""}</i>${y ? `${WHO[p].name} đã duyệt` : z ? `${WHO[p].name} từ chối: ${esc(a.why2)}` : `${WHO[p].title} ${WHO[p].name}`}</li>`; };
  const msg = a.msg && !S.aiDown, draft = (hd, ed) => msg ? `<div class="msg"><div class="mh"><b>${hd} <span class="chip g">AI soạn</span></b>${ed ? `<button class="link" data-act="copy" data-k="${k}">${ic("copy", 15, 2)} Sao chép</button>` : ""}</div>${ed ? `<textarea class="in" data-msg="${k}" rows="8" aria-label="Tin soạn sẵn">${esc(a.msg)}</textarea>` : `<p>${esc(a.msg).replace(/\n+/g, "<br><br>")}</p>`}</div>` : a.msg ? '<p class="note w">AI đang lỗi, chưa soạn được tin.</p>' : "";
  let b = "", sim = "";
  if (a.st === "p1" && acc) b = `${draft(`Tin gửi ${toWho(a)}`)}<div class="acts">${B("yes", "Duyệt", "p")}${B("no", "Từ chối", "x")}</div>`;
  else if (a.st === "p2" && S.role === "own") b = `${draft(`Tin gửi ${toWho(a)}`)}<div class="acts">${B("yes", "Duyệt", "p")}${B("ask", "Yêu cầu bổ sung")}${B("no", "Từ chối", "x")}</div>`;
  else if (a.st === "back" && acc) b = `<label class="fld">Nội dung bổ sung<textarea class="in" data-ans="${k}" rows="6">${esc(S.aiDown ? "" : answer(o))}</textarea></label><p class="sub small">${S.aiDown ? "AI đang lỗi, nhập nội dung thủ công." : "AI tổng hợp từ chứng từ của đơn. Kiểm tra trước khi gửi."}</p><div class="acts">${B("reply", "Gửi chủ shop", "p")}</div>`;
  else if (a.st === "ok" && acc) b = (a.kind === "claim" ? draft(`Tin gửi ${toWho(a)}`, 1) : a.kind === "refund" ? `<p class="small">Hoàn ${f(a.amt)} VND trên trang quản lý ${o.p}, sau đó nhập mã hoàn tiền.</p>${draft("Tin gửi khách", 1)}` : `<p class="small">${a.entry ? "Chép bút toán vào phần mềm kế toán" : `Thực hiện trên ${a.kind === "link" ? "phần mềm bán hàng" : "sổ kế toán"}`}, sau đó nhập số chứng từ.</p>`) + `<div class="acts">${B("did", a.kind === "claim" ? "Xác nhận đã gửi" : a.kind === "refund" ? "Xác nhận đã hoàn" : a.rcpt ? "Xác nhận đã ghi sổ" : "Xác nhận đã sửa", "p")}</div>`;
  else if (["p1", "back", "p2", "ok"].includes(a.st)) b = `<p class="sub small wt">${ic("clock", 15, 2)} ${a.st === "p2" ? "Chờ chủ shop duyệt" : a.st === "ok" ? "Chờ kế toán thực hiện" : a.st === "back" ? "Chờ kế toán bổ sung" : "Chờ kế toán duyệt"}</p>`;
  else if (["no", "part"].includes(a.st) && acc && !S.acts[a.oid + "L1"]) b = `<div class="acts">${B("loss", `Ghi lỗ ${f(openAmt(o))}`)}</div><p class="sub small">Áp dụng khi không thể thu hồi.</p>`;
  if (a.st === "track" || a.st === "part") sim = a.to === "Cửa hàng" ? `<div class="acts">${B("full", "Đã tìm ra")}${B("deny", "Không tìm ra")}</div>` : `<div class="acts">${B("full", "Trả đủ")}${a.st === "track" ? B("half", "Trả một phần") + B("deny", "Từ chối") : ""}${B("mute", "Không phản hồi")}</div>`;
  if (a.st === "wait") sim = `<div class="acts">${B("full", `${o.p} xác nhận đã hoàn`)}</div>`;
  const up = ["chủ shop", "cán bộ VPBank", "bộ phận hỗ trợ của " + a.to];
  return `<article class="prop"><div class="ph"><h3>${a.name}</h3><b class="num">${f(a.amt)}</b></div>${a.note ? `<p class="sub small">${a.note}</p>` : ""}
    <ol class="path ${at < 0 ? "off" : ""}">${path.map((t, i) => `<li class="${i < at ? "y" : i === at ? "now" : ""}">${t}</li>`).join("")}</ol>
    ${a.st === "rej" || a.by.length || at === 0 ? `<div class="ap"><p><b>${r.two ? "Kế toán và chủ shop" : "Kế toán"} duyệt trước khi ${VERB(a)}</b></p><p class="sub small">${r.why[0].toUpperCase() + r.why.slice(1)}</p><ul>${line("acc")}${r.two ? line("own") : ""}</ul></div>` : ""}
    ${a.ques ? `<div class="qa"><p><b>Chủ shop:</b> ${esc(a.ques)}</p>${a.ans ? `<p><b>Kế toán:</b> ${esc(a.ans).replace(/\n+/g, "<br>")}</p>` : ""}</div>` : ""}
    ${a.ref ? `<p class="sentl">${ic("ok", 15, 2.5)} ${a.kind === "claim" ? "Đã gửi" : "Đã ghi"} ${f(a.sent)} VND, mã ${esc(a.ref)}${a.rem && !END.includes(a.st) ? `. Nhắc ngày ${a.rem}` : ""}</p>` : ""}
    ${a.st === "cancel" ? '<p class="note g">Tiền đã về trước khi gửi. Yêu cầu đã tự hủy.</p>' : ""}${a.esc && !END.includes(a.st) ? `<p class="note w">Quá hạn phản hồi. Đã báo ${up.slice(0, a.esc).join(", ")}.</p>` : ""}${a.st === "no" ? `<p class="note">${a.to === "Cửa hàng" ? "Chưa xác định được nguyên nhân." : a.to + " từ chối. Bổ sung chứng từ hoặc ghi lỗ."}</p>` : ""}
    ${a.st === "rej" ? "" : entry(a)}${b}${sim ? `<div class="sim"><span>Giả lập</span>${sim}</div>` : ""}</article>`;
}
/* journal entry drafted from the books and the bank line */
const entryText = a => a.entry.map(([s, c, , id, n]) => `${s} ${c} (${id}): ${f(n)}`).join("\n") + (a.later ? "\n" + a.later : "");
const entry = a => !a.entry ? "" : `<div class="msg ent"><div class="mh"><b>Bút toán soạn sẵn</b>${a.st === "ok" && S.role === "acc" ? `<button class="link" data-act="copy" data-k="${a.oid + a.id}">${ic("copy", 15, 2)} Sao chép</button>` : ""}</div>
  <table><tbody>${a.entry.map(([s, c, t, id, n]) => `<tr class="${s === "Có" ? "cr" : ""}"><th scope="row">${s} ${c}</th><td>${t}<small>${id}</small></td><td class="num">${f(n)}</td></tr>`).join("")}</tbody></table>${a.later ? `<p class="small">${a.later}</p>` : ""}</div>`;
/* evidence summary drafted for the accountant when the owner asks back */
const answer = o => `${o.why}\n\nChứng từ: ${o.chain.map(c => `${c[0]}: ${c[1]}`).join("; ")}.`;

/* ---------- channels ---------- */
function channels() {
  const s = D.shops[S.shop], all = whole().filter(o => !noData(o)), adv = ADVICE[S.shop] || {}, x = s.other;
  const cards = Object.entries(s.ch).map(([c, m]) => {
    const r = all.filter(o => o.ch === c), is = r.filter(o => o.state === "issue" && !ended(o)), ok = cnt(r.filter(fine)), n = cnt(r), sh = is.filter(o => openAmt(o) > 0), ov = is.filter(o => openAmt(o) < 0), t = y => y.reduce((q, o) => q + Math.abs(openAmt(o)), 0), a = adv[c];
    return `<section class="card chn"><header><h2>${CH[c]}</h2><span class="sub small">${n} đơn</span></header>
      <p class="take">Doanh thu <b class="num">${f(m.gmv)}</b></p>
      ${kv([["Công nợ chưa thu", `<span class="${t(sh) ? "neg" : ""}">${f(t(sh))}</span>`], ...(t(sh) ? [["Trong đó quá hạn trên 60 ngày", f(t(sh.filter(o => o.age > 60)))]] : []), ...(t(sh.filter(o => o.cust)) ? [["Trong đó khách còn nợ", f(t(sh.filter(o => o.cust)))]] : []), ...(t(ov) ? [["Thu thừa của khách", `<span class="warn">${f(t(ov))}</span>`]] : []), ["Phí", `${f(m.ded)} (${pct(m.fee)})`], ["Thời gian tiền về", `${String(m.days).replace(".", ",")} ngày làm việc`], ["Đơn đã khớp", n ? `${ok}/${n} (${pct(ok / n)})` : "Chưa có"], ["Đang về", `${cnt(r.filter(o => o.state === "wait"))} đơn`], ["Cần xử lý", `${cnt(is)} đơn`]])}
      <div class="vp">${a ? `<h3>Đề xuất: ${a.rec[0].toLowerCase() + a.rec.slice(1)}</h3><p>${a.why}</p>${a.vp ? `<p class="vb"><b>VPBank ${a.vp}.</b> ${a.cmp} <span class="sub">Chưa có biểu phí chính thức.</span></p>` : ""}` : '<p class="sub">Chưa có đề xuất.</p>'}</div></section>`;
  }).join("");
  const N = {owner_or_related_topup: "Chủ shop nộp tiền", interest: "Lãi ngân hàng", bank_fee: "Phí tài khoản"};
  return `<div class="hi"><div><h1>Hiệu quả kênh bán</h1><p class="sub">Tính trên toàn bộ ${cnt(whole())} đơn của shop, đến hết ngày ${D.cutoff}. Đơn vị: VND</p></div></div><div class="chs">${cards}</div>
    <div class="chs"><section class="card"><h2>Giao dịch ngoài bán hàng</h2><p class="sub small">Không tính vào doanh thu</p>${kv(Object.entries(N).filter(([k]) => x[k]).map(([k, t]) => [t, sg(x[k])]))}</section>
    <section class="card"><h2>Cách tính</h2><p class="sub small">Doanh thu: tổng giá trị đơn hàng. Công nợ chưa thu: số tiền shop còn thiếu ở các đơn cần xử lý, gồm tiền đối tác chưa trả và tiền khách còn nợ (đã giao hàng, khách mới trả một phần). Phí: phí thanh toán, hoa hồng sàn, phí thu hộ theo biểu phí của từng bên; tỷ lệ phí tính trên tổng tiền trước phí. Lãi chưa tính được vì chưa có giá vốn hàng bán. Thời gian tiền về: trung bình của các đơn đã nhận tiền.</p></section></div>`;
}

/* ---------- log, settings, bank ---------- */
function logView() {
  const l = S.log.filter(x => x.shop === S.shop);
  return `<div class="hi"><div><h1>Nhật ký</h1><p class="sub">Ghi tự động, không chỉnh sửa được</p></div></div><section class="card">${l.length ? `<ol class="logs">${l.map(x => `<li><time>${x.t}</time><div><b>${x.who.name}</b> <span class="sub small">${x.who.title}</span><p>${x.what}${x.detail ? `: ${esc(x.detail)}` : ""}</p></div>${x.oid ? `<a class="link" href="#/don/${x.oid}">${x.oid}</a>` : ""}</li>`).join("")}</ol>` : '<div class="empty"><p>Chưa có hoạt động.</p></div>'}</section>`;
}
/* ---------- settings: account (per user) and store (owner edits) ---------- */
const SET_NAV = [["Tài khoản", [["profile", "Hồ sơ"], ["security", "Bảo mật đăng nhập"], ["noti", "Thông báo"]]],
  ["Cửa hàng", [["store", "Thông tin cửa hàng"], ["mem", "Nhân viên và phân quyền"], ["src", "Kết nối dữ liệu"], ["fee", "Biểu phí đối tác"], ["share", "Chia sẻ dữ liệu"]]]];
const SET_TABS = Object.fromEntries(SET_NAV.flatMap(g => g[1]));
const head = (h, sub, btn) => `<header><div><h2>${h}</h2>${sub ? `<p class="sub small">${sub}</p>` : ""}</div>${btn || ""}</header>`;
const ro = own => own ? "" : '<p class="ro">Chỉ chủ shop được chỉnh sửa.</p>';
function srcState(k) {
  const h = how(k), fr = (S.fresh[S.shop] || {})[k];
  if (offSrc()[k] && !h) return {c: "", chip: "Chưa kết nối", t: "Chưa đối soát đơn từ nguồn này"};
  if (offSrc()[k]) return {c: "", chip: "Tạm dừng", t: "Không đối soát đơn từ nguồn này"};
  if (!h) return {c: "g", chip: "Đang dùng", t: `Dữ liệu mẫu · Đến ${D.cutoff}`};
  if (h.kind === "file") return fr ? {c: "g", chip: "Đã cập nhật", t: `Tải lên lúc ${fr}`} : {c: "o", chip: "Cần file mới", t: `Tải lên · Dữ liệu đến ${D.cutoff}`};
  return {c: "g", chip: "Đang hoạt động", t: `${h.kind === "neo" ? "VPBank NEO" : h.name} · Đồng bộ lúc 23:59 ${D.cutoff}`};
}
function srcRow(k, own) {
  const st = srcState(k), off = offSrc()[k], h = how(k), canLink = k !== "bank" || isVP();
  const acts = !own ? "" : off && !h ? `${canLink ? `<button class="btn sm" data-do="link" data-s="${k}">${k === "bank" ? "Kết nối VPBank NEO" : "Kết nối"}</button>` : ""}<button class="btn sm${canLink ? " ghost" : ""}" data-do="upl" data-s="${k}">Tải file lên</button>`
    : off ? `<button class="btn sm" data-do="resume" data-s="${k}">Bật lại</button>`
    : `${h && h.kind === "file" ? `<button class="btn sm" data-do="upl" data-s="${k}">Tải file mới</button>` : ""}<button class="link" data-do="pause" data-s="${k}">Tạm dừng</button>`;
  return `<div class="line src"><div><b>${SRC[k][0]}</b> <span class="chip ${st.c}">${st.chip}</span><div class="sub small">${esc(st.t)}</div></div>${acts ? `<div class="srcact">${acts}</div>` : ""}</div>`;
}
function srcTab(own) {
  const u = used();
  return `${head("Kết nối dữ liệu", "Chỉ đọc dữ liệu, không thay đổi phần mềm của shop.")}${ro(own)}<div class="box">${u.map(k => srcRow(k, own)).join("")}</div>
    ${u.some(k => how(k) && how(k).kind === "file" && !offSrc()[k]) ? '<p class="note w">File không tự cập nhật. Nên tải file mới mỗi tuần.</p>' : ""}`;
}
function feeTab(own) {
  const rows = [...D.shops[S.shop].fees, ...(S.fee[S.shop] || [])], G = [...new Set(rows.map(r => r.g))];
  return `${head("Biểu phí đối tác", S.feeok[S.shop] ? `Dùng để tính số tiền dự kiến nhận của từng đơn. Đã xác nhận ngày ${S.feeok[S.shop]}.` : "Dùng để tính số tiền dự kiến nhận của từng đơn.", own ? `<div class="acts0">${S.feeok[S.shop] ? "" : '<button class="btn p sm" data-do="feeok">Xác nhận biểu phí</button>'}<button class="btn sm" data-do="feeadd">Thêm biểu phí</button></div>` : "")}${ro(own)}
    ${G.map(g => `<h3 class="grp">${g}</h3><div class="box">${rows.filter(r => r.g === g).map(r => `<div class="line fee"><div><b>${esc(r.p)}</b>${r.chg ? ` <span class="chip ${r.next ? "s" : ""}">${esc(r.chg)}</span>` : ""}<div class="sub small">${r.pay}</div></div><span class="num">${esc(r.fee)}</span></div>`).join("")}</div>`).join("")}
    <p class="sub small">Biểu phí giả lập theo dữ liệu đề.</p>`;
}
const MEMS = () => [{ini: "HN", name: "Hoàng Nam", role: "Chủ shop", note: "Toàn quyền", chip: "Chủ sở hữu"},
  {ini: "LP", name: "Lan Phương", role: "Kế toán", note: "Lập yêu cầu, duyệt trong hạn mức"},
  ...(S.mem[S.shop] || []).map(m => ({ini: m.name.split(" ").slice(-2).map(x => x[0]).join("").toUpperCase(), name: m.name, role: m.role === "acc" ? "Kế toán" : "Người xem", note: m.role === "acc" ? "Lập yêu cầu, duyệt trong hạn mức" : "Chỉ xem", chip: "Chờ chấp nhận", wait: true}))];
function memTab(own) {
  return `${head("Nhân viên và phân quyền", "", own ? '<button class="btn sm" data-do="invite">Mời nhân viên</button>' : "")}${ro(own)}
    <div class="box">${MEMS().map(m => `<div class="line"><i class="av">${esc(m.ini)}</i><div><b>${esc(m.name)}</b>${m.chip ? ` <span class="chip ${m.wait ? "o" : ""}">${m.chip}</span>` : ""}<div class="sub small">${m.role} · ${m.note}</div></div></div>`).join("")}</div>
    <h3 class="grp">Quy tắc duyệt</h3><div class="box"><label class="line"><div><b>Hạn mức kế toán tự duyệt</b><div class="sub small">Vượt hạn mức cần chủ shop duyệt. Tối đa ${f(MAX)} VND</div></div><input class="in num" data-set="lim" inputmode="numeric" value="${f(limit())}" ${own ? "" : "disabled"}></label>
    <div class="line"><div><b>Sửa sổ kế toán</b><div class="sub small">Kế toán và chủ shop cùng duyệt</div></div><span class="swt on">Bắt buộc</span></div></div>`;
}
const NOTI = [["daily", "Tóm tắt hằng ngày", "8:00 mỗi sáng"], ["wait", "Việc chờ duyệt", "Yêu cầu cần bạn duyệt"], ["late", "Khoản quá hạn", "Đối tác chưa trả sau hạn thanh toán"], ["diff", "Tiền về khác dự kiến", "Số tiền nhận khác số tính theo biểu phí"]];
const VIA = [["app", "Ứng dụng", "Luôn bật"], ["email", "Email", ""], ["zalo", "Zalo", ""]];
const notiOf = () => S.noti[S.role] = S.noti[S.role] || {daily: true, wait: true, late: true, diff: S.role === "acc", app: true, email: true, zalo: false};
const swRow = (k, t, d, on, lock, act) => `<div class="line"><div><b>${t}</b>${d ? `<div class="sub small">${d}</div>` : ""}</div><button class="sw" role="switch" aria-checked="${!!on}" aria-label="${t}" data-do="${act}" data-n="${k}" ${lock ? "disabled" : ""}></button></div>`;
function notiTab() {
  const n = notiOf();
  return `${head("Thông báo", "Áp dụng cho tài khoản của bạn.")}<div class="box">${NOTI.map(([k, t, d]) => swRow(k, t, d, n[k], false, "noti")).join("")}</div>
    <h3 class="grp">Kênh nhận</h3><div class="box">${VIA.map(([k, t, d]) => swRow(k, t, d, n[k], k === "app", "noti")).join("")}</div>`;
}
const CONTACT = {acc: ["lan.phuong@•••••.vn", "09•• ••• 218"], own: ["hoang.nam@•••••.vn", "09•• ••• 547"]};
function profileTab() {
  const w = WHO[S.role], c = CONTACT[S.role] || ["", ""];
  return `${head("Hồ sơ")}<div class="prof"><i class="av lg">${w.ini}</i><div><b>${w.name}</b><div class="sub small">${w.title} · ${esc(D.shops[S.shop].name)}</div></div></div>
    ${kv([["Họ tên", w.name], ["Vai trò", w.title], ["Email", c[0]], ["Số điện thoại", c[1]]])}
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
  return `${head("Chia sẻ dữ liệu", "VPBank chỉ xem doanh thu đã xác minh khi chủ shop đồng ý.")}${ro(own)}
    <h3 class="grp">Doanh thu với VPBank</h3>${fin ? `${kv([["Trạng thái", '<span class="chip g">Đang chia sẻ</span>'], ["Mục đích", esc(fin.purpose)], ["Phạm vi", "Doanh thu đã xác minh theo kênh"], ["Ngày đồng ý", fin.at], ["Hết hạn", fin.exp]])}${own ? '<div class="acts"><button class="btn sm x" data-do="unshare">Ngừng chia sẻ</button></div>' : ""}`
      : `${kv([["Trạng thái", '<span class="chip">Chưa chia sẻ</span>'], ["VPBank đang xem", "Số lượng đơn"]])}${own ? '<div class="acts"><button class="btn sm" data-do="share">Chia sẻ doanh thu</button></div>' : ""}`}
    <h3 class="grp">Dữ liệu người mua</h3><div class="box"><div class="line"><div><b>Ẩn thông tin người mua</b><div class="sub small">Tên, số điện thoại, địa chỉ</div></div><span class="swt on">Luôn bật</span></div></div>`;
}
function settings() {
  const own = S.role === "own", t = SET_TABS[S.st] ? S.st : "profile";
  const body = {profile: profileTab, security: securityTab, noti: notiTab, store: storeTab, mem: memTab, src: srcTab, fee: feeTab, share: shareTab}[t](own);
  return `<div class="hi"><h1>Cài đặt</h1></div><div class="setl"><nav class="snav card" aria-label="Cài đặt">${SET_NAV.map(([g, l]) => `<h3 class="grp">${g}</h3>${l.map(([k, v]) => `<button data-do="stab" data-t="${k}" ${t === k ? 'aria-current="page"' : ""}>${v}</button>`).join("")}`).join("")}
    <h3 class="grp">Khác</h3><a href="#/nhat-ky">Nhật ký hoạt động</a><button class="out" data-do="logout">Đăng xuất</button></nav><section class="card stab">${body}</section></div>`;
}
function loginView() {
  return `<div class="setup login"><section class="card big"><h1>Đăng nhập</h1><p class="sub small">Bản demo: nhập bất kỳ, không cần tài khoản thật.</p>
    <form id="login" novalidate><label>Email hoặc số điện thoại<input class="in" name="u" autocomplete="off"></label><label>Mật khẩu<input class="in" type="password" name="p" autocomplete="off"></label>
    <p class="err" role="alert" hidden></p><div class="lrow"><button type="button" class="link" data-do="forgot">Quên mật khẩu?</button></div>
    <button class="btn p wide">Đăng nhập</button></form><div class="or"><span>hoặc</span></div><button class="btn wide" data-do="neo">Đăng nhập bằng VPBank NEO</button></section></div>`;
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
  sheet.innerHTML = `<header><h2>${title}</h2><button class="link" data-x>Đóng</button></header><form class="body" novalidate>${body}<p class="err" role="alert" hidden></p><button class="btn p">${label}</button></form>`;
  $("[data-x]", sheet).onclick = () => sheet.close();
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
  S.acts[o.id + id] = {id, oid: o.id, kind: "book", rcpt: true, name: i > 1 ? `Ghi sổ tiền ${o.p} trả, lần ${i}` : `Ghi sổ tiền ${o.p} trả`, amt: n, to: "Sổ kế toán", note: `Báo Có ngân hàng, đơn ${o.id}`, msg: "",
    entry: [["Nợ", "112", "Tiền gửi ngân hàng", o.id, n], ["Có", "131", "Phải thu khách hàng", o.id, n]], st: "p1", by: []};
  say("Soạn bút toán ghi sổ", `${f(n)} VND`, o.id, BOT); return true;
}

const DO = {
  yes(a, o) {
    const r = rule(a), me = WHO[S.role];
    ask("Duyệt yêu cầu", `<div><span class="sub">${a.name}</span><div class="amt num">${vnd(a.amt)}</div></div>${kv([["Đơn hàng", o.id], ["Người duyệt", `${me.name}, ${me.title.toLowerCase()}`], ["Lần duyệt", r.two ? `${S.role === "acc" ? 1 : 2}/2` : "1/1"]])}<p class="sub small">${r.two && S.role === "acc" ? "Cần chủ shop duyệt lần 2." : "Hệ thống không tự gửi yêu cầu hoặc chuyển tiền."}</p>`, "Duyệt", () => {
      a.by.push(S.role); Object.assign(a, {two: r.two, why: r.why});
      say(`Duyệt ${r.two ? `lần ${a.by.length}` : ""}`.trim(), `${a.name}, ${f(a.amt)} VND`, o.id);
      if (r.two && a.by.length < 2) { a.st = "p2"; toast("Đã duyệt. Chờ chủ shop duyệt lần 2."); return; }
      if (a.early) { const m = openAmt(o); a.st = "cancel"; recover(o, Math.abs(o.exp)); say("Hủy yêu cầu", "tiền đã về", o.id, BOT); toast(receipt(o, m) ? "Tiền đã về, yêu cầu đã tự hủy. Cần ghi sổ khoản đã nhận." : "Tiền đã về, yêu cầu đã tự hủy."); return; }
      a.st = "ok"; say("Kiểm tra trước khi thực hiện", "chênh lệch chưa thay đổi", o.id, BOT); toast("Đã duyệt.");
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
      Object.assign(a, {st: "back", ques: w, ans: ""}); say("Yêu cầu bổ sung", `${a.name}. ${w}`, o.id); toast("Đã gửi kế toán.");
    });
  },
  reply(a, o) {
    const w = $(`[data-ans="${a.oid + a.id}"]`).value.trim(); if (!w) return toast("Nhập nội dung bổ sung.");
    Object.assign(a, {st: "p2", ans: w}); say("Bổ sung thông tin", a.name, o.id); toast("Đã gửi chủ shop."); render(true);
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
    a.st = "closed"; if (a.kind === "claim" && receipt(o, m)) { say("Tiền đã về ngân hàng", a.name, o.id, BOT); toast("Đã lưu. Cần ghi sổ khoản đã nhận."); render(true); return; } say(a.kind === "refund" ? "Khách đã nhận tiền hoàn" : a.to === "Cửa hàng" ? "Đã tìm ra khoản thiếu" : "Tiền đã về ngân hàng", a.name, o.id, BOT);
    toast(ended(o) ? "Đơn đã hoàn tất." : "Đã lưu. Đơn còn việc chưa xong."); render(true);
  },
  half(a, o) {
    ask(`${a.to} trả một phần`, `<label>Số tiền đã nhận<input class="in num" name="m" inputmode="numeric" value="${f(Math.max(1, Math.round(openAmt(o) / 2000) * 1000))}"></label>`, "Lưu", d => {
      const m = int(d.get("m")); if (!m || m >= openAmt(o)) return `Số tiền phải nhỏ hơn ${f(openAmt(o))}.`;
      recover(o, m); Object.assign(a, {st: "part", esc: 0}); say("Đã thu một phần", `${f(m)} VND, còn thiếu ${f(openAmt(o))} VND`, o.id, BOT); receipt(o, m); toast(`Đã lưu. Còn thiếu ${f(openAmt(o))}.`);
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
function rerun() {
  if (offSrc().oms || offSrc().bank) return toast("Cần bật nguồn phần mềm bán hàng và ngân hàng.");
  sheet.innerHTML = `<header><h2>Đang đối soát</h2></header><div class="body">${runList()}</div>`; sheet.showModal();
  run(() => { if (sheet.open) sheet.close(); const n = cnt(live()), N = cnt(whole()); say("Đối soát lại", `${N} đơn, ${n} đơn cần xử lý`); render(true); toast(`Đã đối soát ${N} đơn, ${n} đơn cần xử lý.`); });
}
const CMD = {
  reset() { reset(); open_("#/bat-dau"); }, run: rerun, ai() { S.aiDown = false; render(true); }, back() { history.length > 1 ? history.back() : open_("#/hom-nay"); },
  allon() { S.how = S.how || {}; used().forEach(k => { if (!S.on[k]) { S.on[k] = true; S.how[k] = k === "bank" ? {kind: isVP() ? "neo" : "file"} : {kind: "api", name: pick(k)[0]}; } }); render(true); },
  link(el) {
    const k = el.dataset.s; S.how = S.how || {};
    if (k === "bank") return ask("Kết nối VPBank", `<p>Chủ tài khoản xác nhận chia sẻ sao kê trong ứng dụng VPBank NEO.</p>${kv([["Dữ liệu", "Giao dịch tiền vào, tiền ra"], ["Quyền", "Chỉ đọc"]])}<p class="sub small">Có thể ngừng chia sẻ trong VPBank NEO hoặc trong Cài đặt.</p>`, "Xác nhận", () => linked("bank", {kind: "neo"}));
    if (k === "market") {
      const mine = Object.keys(D.shops[S.shop].ch).map(c => CH[c]), opts = ["Shopee", "TikTok Shop", "Lazada"];
      return ask("Kết nối sàn thương mại điện tử", `<fieldset class="pick"><legend>Tài khoản người bán</legend>${opts.map(x => `<label><input type="checkbox" name="v" value="${x}" ${mine.includes(x) ? "checked" : ""}> ${x}</label>`).join("")}</fieldset>${kv([["Dữ liệu", SRC[k][1]], ["Quyền", "Chỉ đọc"]])}<p class="sub small">Mỗi sàn mở trang đăng nhập riêng để chủ shop cấp quyền. Bản demo bỏ qua bước đăng nhập.</p>`, "Cấp quyền", d => { const v = d.getAll("v"); if (!v.length) return "Chọn ít nhất một sàn."; linked(k, {kind: "api", name: v.join(", ")}); });
    }
    ask(`Kết nối ${SRC[k][0].toLowerCase()}`, `<label>Phần mềm<select class="in" name="v">${pick(k).map(x => `<option>${x}</option>`).join("")}</select></label>${kv([["Dữ liệu", SRC[k][1]], ["Quyền", "Chỉ đọc"]])}<p class="sub small">Hệ thống mở trang đăng nhập của phần mềm để chủ shop cấp quyền. Bản demo bỏ qua bước đăng nhập.</p>`, "Cấp quyền", d => linked(k, {kind: "api", name: d.get("v")}));
  },
  upl(el) {
    const k = el.dataset.s; S.how = S.how || {};
    const again = route()[0] === "cai-dat" && how(k) && how(k).kind === "file";
    ask(again ? `Tải file mới: ${SRC[k][0].toLowerCase()}` : `Tải file lên: ${SRC[k][0].toLowerCase()}`, `<label>File CSV hoặc Excel<input class="in" type="file" name="f" accept=".csv,.xlsx,.xls"></label><p class="sub small">Xuất file từ ${k === "bank" ? "ngân hàng " + D.shops[S.shop].bank : SRC[k][2]}. Bản demo dùng dữ liệu mẫu từ ${D.shops[S.shop].from} đến ${D.cutoff}, không đọc nội dung file.</p>`, "Tải lên", d => { const f = d.get("f"); linked(k, {kind: "file", name: f && f.name ? f.name : ""}); if (again) (S.fresh[S.shop] = S.fresh[S.shop] || {})[k] = now() + " hôm nay"; });
  },
  fb() {
    const [r, id] = route(), name = r === "bat-dau" ? "Thiết lập" : r === "don" ? `Đơn ${id}` : (NAV.find(x => x[0] === r) || [, , "Tổng quan"])[2];
    sheet.innerHTML = `<header><h2>Góp ý</h2><button class="link" data-x>Đóng</button></header><form class="body" novalidate>
      ${kv([["Màn hình", name], ["Shop", D.shops[S.shop].name], ...(r === "bat-dau" ? [] : [["Vai trò", WHO[S.role].title]])])}
      <label>Nội dung<textarea class="in" name="m" maxlength="2000" placeholder="Chỗ nào khó hiểu, thiếu gì, nên sửa thế nào"></textarea></label>
      <label>Tên của bạn (không bắt buộc)<input class="in" name="n" maxlength="60" autocomplete="name"></label>
      <p class="err" role="alert" hidden></p><button class="btn p">Gửi góp ý</button></form>`;
    $("[data-x]", sheet).onclick = () => sheet.close();
    $("form", sheet).onsubmit = async e => {
      e.preventDefault(); const f = new FormData(e.target), m = f.get("m").trim(), err = $(".err", sheet), b = $("form .btn", sheet);
      if (m.length < 3) { err.textContent = "Nhập nội dung góp ý."; err.hidden = false; return; }
      b.disabled = true; b.textContent = "Đang gửi…"; err.hidden = true;
      try {
        const res = await fetch("/api/feedback", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({screen: r, shop: S.shop, role: S.role, order: r === "don" && /^ORD-\d{5}$/.test(id || "") ? id : null, name: f.get("n").trim(), message: m})});
        if (!res.ok) throw new Error(res.status);
        sheet.close(); toast("Đã gửi góp ý. Cảm ơn bạn.");
      } catch { b.disabled = false; b.textContent = "Gửi góp ý"; err.textContent = "Chưa gửi được. Kiểm tra mạng rồi thử lại."; err.hidden = false; }
    };
    sheet.showModal(); $("textarea", sheet).focus();
  },
  unlink(el) { const k = el.dataset.s; S.on[k] = false; if (S.how) delete S.how[k]; render(true); }, next() { S.step++; render(); }, prev() { S.step--; render(); },
  skip() { S.ready = true; S.role = "acc"; open_("#/hom-nay"); },
  first() {
    document.querySelectorAll(".setup button").forEach(b => b.disabled = true);
    const go = $('[data-do="first"]'); go.classList.add("busy"); go.innerHTML = `<span class="spin" aria-hidden="true"></span>Đang đối soát…`;
    run(() => { S.role = "own"; S.ready = true; const x = {}; used().forEach(k => { if (!S.on[k]) x[k] = true; }); S.off[S.shop] = x; say("Đồng ý nguồn dữ liệu", used().filter(k => S.on[k]).map(k => SRC[k][0]).join(", ")); say("Đối soát lần đầu", `${cnt(whole())} đơn, ${cnt(live())} đơn cần xử lý`, "", BOT); open_("#/hom-nay"); toast("Đã đối soát xong. Chọn vai trò Kế toán để duyệt."); });
  },
  srcall() { S.off[S.shop] = {}; say("Đồng ý tất cả nguồn dữ liệu", ""); render(true); },
  share() {
    ask("Chia sẻ doanh thu với VPBank", `<label>Mục đích<select class="in" name="p"><option>Xem xét hạn mức thấu chi</option><option>Xem xét ứng tiền trước</option></select></label><label>Ngày hết hạn<input class="in" type="date" name="x" value="2027-03-02" min="2026-12-03"></label><p class="sub small">VPBank xem được doanh thu đã xác minh theo kênh, không xem được chi tiết đơn hàng và người mua.</p>`, "Đồng ý chia sẻ", q => {
      const x = q.get("x"); if (!x || x < "2026-12-03") return "Ngày hết hạn phải sau 02/12/2026.";
      S.fin[S.shop] = {purpose: q.get("p"), exp: dmy(x), at: D.cutoff}; say("Đồng ý chia sẻ doanh thu", `${q.get("p")}, tới ${dmy(x)}`); toast("Đã lưu.");
    });
  },
  ckfold() { S.ckshut[S.shop] = !S.ckshut[S.shop]; render(true); },
  ckopen(el) { S.ck = el.dataset.k; render(true); },
  ckgo(el) { S.st = el.dataset.k; open_("#/cai-dat"); },
  feeok() { S.feeok[S.shop] = D.cutoff; say("Xác nhận biểu phí đối tác", ""); toast("Đã xác nhận biểu phí."); render(true); },
  stab(el) { S.st = el.dataset.t; render(true); },
  shopsw(el) { if (el.dataset.s !== S.shop) { setShop(el.dataset.s); toast(`Đã chuyển sang ${D.shops[S.shop].name}`); } else $("details.who").open = false; },
  goset() { $("details.who").open = false; open_("#/cai-dat"); },
  logout() { S.auth = false; open_("#/dang-nhap"); },
  forgot() { toast("Bản demo chưa hỗ trợ khôi phục mật khẩu."); },
  neo() { signin(); },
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
  feeadd() {
    const rows = D.shops[S.shop].fees;
    ask("Thêm biểu phí", `<label>Đối tác<select class="in" name="p">${rows.map((r, i) => `<option value="${i}">${r.p}</option>`).join("")}</select></label>
      <div class="fg2"><label>Phí theo % giá trị đơn<input class="in num" name="r" inputmode="decimal" placeholder="1,5"></label><label>Phí cố định (VND/đơn)<input class="in num" name="x" inputmode="numeric" placeholder="0"></label></div>
      <label>Áp dụng từ ngày<input class="in" type="date" name="d" value="2027-01-01" min="2026-12-03"></label><p class="sub small">Đơn trước ngày áp dụng giữ biểu phí cũ.</p>`, "Lưu", q => {
      const r = parseFloat(String(q.get("r")).replace(",", ".")), x = int(q.get("x")), d = q.get("d"), b = rows[+q.get("p")];
      if (!(r >= 0 && r < 30)) return "Nhập phí % từ 0 đến 30.";
      if (!d || d < "2026-12-03") return "Ngày áp dụng phải sau 02/12/2026.";
      const fee = [`Phí ${String(r).replace(".", ",")}%`, x ? `${f(x)} VND/đơn` : ""].filter(Boolean).join(", ");
      (S.fee[S.shop] = S.fee[S.shop] || []).push({...b, fee, chg: `Áp dụng từ ${dmy(d)}`, next: true});
      say("Thêm biểu phí", `${b.p}: ${fee}, từ ${dmy(d)}`); toast("Đã lưu biểu phí.");
    });
  },
  invite() {
    ask("Mời nhân viên", `<label>Họ tên<input class="in" name="n" maxlength="60" autocomplete="off"></label><label>Số điện thoại hoặc email<input class="in" name="c" maxlength="80" autocomplete="off"></label>
      <label>Vai trò<select class="in" name="r"><option value="acc">Kế toán</option><option value="view">Người xem</option></select></label><p class="sub small">Bản demo không gửi lời mời.</p>`, "Gửi lời mời", q => {
      const n = q.get("n").trim(), c = q.get("c").trim();
      if (n.length < 2) return "Nhập họ tên."; if (!/^(\+?\d[\d ]{8,}|[^@\s]+@[^@\s]+\.[^@\s]+)$/.test(c)) return "Nhập số điện thoại hoặc email hợp lệ.";
      (S.mem[S.shop] = S.mem[S.shop] || []).push({name: n, role: q.get("r")}); say("Mời nhân viên", `${n}, ${q.get("r") === "acc" ? "Kế toán" : "Người xem"}`); toast("Đã gửi lời mời.");
    });
  },
  unshare() { delete S.fin[S.shop]; say("Ngừng chia sẻ doanh thu", ""); render(true); }};

function setShop(v) { S.shop = v; S.q = S.ch = S.p = S.wt = ""; S.on = {}; S.how = {}; S.step = 0; route()[0] === "don" ? open_("#/hom-nay") : render(); }
function signin() { S.auth = true; say("Đăng nhập", ""); open_(S.ready ? "#/hom-nay" : "#/bat-dau"); }
document.addEventListener("submit", e => {
  if (e.target.id !== "login") return; e.preventDefault(); const q = new FormData(e.target), err = $(".err", e.target);
  if (!q.get("u").trim() || !q.get("p")) { err.textContent = "Nhập email hoặc số điện thoại và mật khẩu."; err.hidden = false; return; }
  signin();
});
/* ---------- events ---------- */
document.addEventListener("click", e => { const m = $("details.who[open]"); if (m && (!m.contains(e.target) || e.target.closest(".menu [role^=menuitem]"))) m.open = false; });
document.addEventListener("click", e => {
  const el = e.target.closest("[data-act],[data-do],[data-src],[data-tab],[data-wt],[data-ask],[data-go]"); if (!el || sheet.contains(el)) return;
  const d = el.dataset;
  if (d.act) { const a = S.acts[d.k], m = $(`[data-msg="${d.k}"]`); if (m) a.msg = m.value; DO[d.act](a, byId(a.oid)); }
  else if (d.do) CMD[d.do](el);
  else if (d.src) {
    if (route()[0] === "bat-dau") S.on[d.src] = !S.on[d.src];
    else { const s = S.off[S.shop] = S.off[S.shop] || {}; s[d.src] = !s[d.src]; say(s[d.src] ? "Tắt nguồn dữ liệu" : "Đồng ý nguồn dữ liệu", SRC[d.src][0]); }
    render(true); const b = $(`[data-src="${d.src}"]`); if (b) b.focus();
  }
  else if (d.wt) { S.wt = d.wt; render(true); }
  else if (d.ask) { const id = route()[1]; S.ask[id] = S.ask[id] === d.ask ? "" : d.ask; render(true); }
  else if (d.tab) { S.tab = d.tab; S.q = S.ch = S.p = ""; route()[0] === "don-hang" ? render(true) : open_("#/don-hang"); }
  else if (d.go && !e.target.closest("a")) location.hash = "#/don/" + d.go;
});
document.addEventListener("input", e => { if (e.target.dataset.set === "q") { S.q = e.target.value; $("#list").innerHTML = listHtml(); } });
document.addEventListener("change", e => {
  const d = e.target.dataset, v = e.target.value;
  if (d.early) { S.acts[d.early].early = e.target.checked; return; }
  if (d.msg) { S.acts[d.msg].msg = v; return; }
  if (!d.set || d.set === "q") return;
  if (d.set === "ai") { S.aiDown = e.target.checked; render(true); }
  else if (d.set === "role") { S.role = v; S.wt = ""; render(true); }
  else if (d.set === "shop") setShop(v);
  else if (d.set === "lim") { const n = int(v); if (!n || n > MAX) toast(`Hạn mức từ 1 đến ${f(MAX)}.`); else if (n !== limit()) { S.lim[S.shop] = n; say("Đổi hạn mức kế toán tự duyệt", `${f(n)} VND`, "", WHO.own); toast("Đã lưu."); } render(true); }
  else { S[d.set] = v; $("#list").innerHTML = listHtml(); }
});
addEventListener("hashchange", () => { if (!["bat-dau", "dang-nhap"].includes(route()[0])) S.ready = true; render(); $("#main").focus({preventScroll: true}); });
if (!["bat-dau", "dang-nhap"].includes(route()[0])) S.ready = true;
render();
