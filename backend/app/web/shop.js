/* Phần shop tự làm: thiết lập lần đầu, nguồn dữ liệu, nhập file, biểu phí, đối soát lại, quy tắc duyệt, nhân viên, đánh giá AI.
   Nạp sau live.js. Thay các hàm cùng tên trong app.js (bản mẫu chỉ lưu trong trình duyệt) bằng bản đọc và ghi qua API v1.
   Không tính toán gì ở đây: số đơn bị ảnh hưởng, dòng trùng, dòng lỗi và kết quả đối soát đều do backend trả về. */
"use strict";
(() => {
  if (!window.LIVE) return; // chưa có database chung: live.js để app.js chạy tạm trong trình duyệt
  const bridge = window.API_BRIDGE, L = window.LIVE;
  const API_KEY = { market: "marketplace" }, UI_KEY = { marketplace: "market" };
  const toApi = k => API_KEY[k] || k, toUi = k => UI_KEY[k] || k;
  const CHANNEL = { WEB: "Website", SHOPEE: "Shopee", TIKTOK: "TikTok Shop", LAZADA: "Lazada", FACEBOOK: "Facebook" };
  const FEED = { oms: "Phần mềm bán hàng", marketplace: "Sàn thương mại điện tử", file: "Tải file lên" };
  const TASK_ST = { TODO: "ok", WAITING: "track", DONE: "closed" }, TASK_LANE = { lam: "TODO", cho: "WAITING", xong: "DONE" };
  const STAFF = { accountant: ["Kế toán", "Lập yêu cầu, duyệt trong hạn mức"], approver2: ["Người duyệt thay", "Duyệt lần 2 khi shop không có kế toán"], viewer: ["Người xem", "Chỉ xem"] };
  const FROM = { CONTRACT: "Hợp đồng", PARTNER_NOTICE: "Thông báo của đối tác", MANUAL: "Nhập tay" };
  const SHARE = "VPBank tham khảo khi xem xét hạn mức thấu chi, ứng tiền trước. Đây không phải đơn vay", MAX_MB = 3;
  const stamp = iso => (iso ? `${iso.slice(11, 16)} ngày ${dmy(iso.slice(0, 10))}` : "");
  const data = () => L.store[S.shop] || {};
  const own = () => S.role === "own" || route()[0] === "bat-dau";
  const me = () => L.uid(own() ? "own" : "acc");
  const get = (q, root = sheet) => root.querySelector(q);
  const wait = fn => { let t; return () => { clearTimeout(t); t = setTimeout(fn, 350); }; };

  document.head.insertAdjacentHTML("beforeend", `<style>
.sheet label,.sheet .in,.fg2>*{min-width:0} .sheet label>.in{width:100%}
.err.busy{color:var(--sub)}
.terms{font-size:14px;line-height:1.6;color:#3d454d} .terms summary{cursor:pointer;font-weight:600;color:var(--green-d);padding:10px 0} .terms li{margin:6px 0 6px 18px;list-style:disc}
.rul{width:100%;border-collapse:collapse;font-size:14.5px;margin-top:4px} .rul th,.rul td{text-align:left;padding:11px 8px 11px 0;border-top:1px solid var(--line);vertical-align:top} .rul th{font-weight:500;color:var(--sub);font-size:13px;border-top:0}
.mapw td:first-child{width:38%} .prevt{width:100%;font-size:13.5px;border-collapse:collapse} .prevt th,.prevt td{padding:7px 6px;border-top:1px solid var(--line);text-align:left;vertical-align:top} .prevt th{font-size:12.5px;color:var(--sub);font-weight:500;border-top:0} .prevt .num{text-align:right;white-space:nowrap} .prevt td:not(.num){overflow-wrap:anywhere}
.cnts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px} .cnts div{background:#f5f7f8;border-radius:10px;padding:10px 12px;font-size:13px;color:var(--sub)} .cnts b{display:block;font-size:20px;color:var(--ink)} .cnts .bad b{color:var(--red)} .cnts .good b{color:var(--green-d)}
.sub .chip{margin-left:0} .line.ver{padding-left:16px;border-top-style:dashed} .qrow{display:grid;gap:6px;padding:12px 0;border-top:1px solid var(--line)} .qrow:first-child{border-top:0} .qrow>div{display:flex;gap:18px} .sheet .qrow label{display:flex;gap:8px;align-items:center;font-weight:400} .qrow p{font-weight:500;font-size:14.5px}
.rate{display:flex;align-items:center;gap:2px;margin-top:10px;font-size:13px;color:var(--sub)} .rate>span{margin-right:6px} .rate .rt-done{color:var(--green-d)} .rt{display:inline-grid;place-items:center;width:30px;height:30px;border:0;border-radius:8px;background:none;color:var(--sub);cursor:pointer;transition:background .15s,color .15s,transform .1s} .rt:hover:not([disabled]){background:#eef1f3;color:var(--ink)} .rt:active:not([disabled]){transform:scale(.92)} .rt.on{color:var(--green-d);background:var(--green-l)} .rt[disabled]:not(.on){display:none} .rt.on svg{fill:currentColor;fill-opacity:.18} .pills{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 14px} .pill input{position:absolute;opacity:0;pointer-events:none} .pill span{display:inline-block;padding:7px 14px;border:1px solid #d8dde2;border-radius:999px;font-size:14px;cursor:pointer;transition:all .15s} .pill span:hover{border-color:#aab3bb} .pill input:checked+span{background:var(--ink);border-color:var(--ink);color:#fff} .pill input:focus-visible+span{outline:2px solid var(--green-d);outline-offset:2px} .meter{height:6px;border-radius:3px;background:#e9edf0;overflow:hidden;margin-top:6px} .meter i{display:block;height:100%;background:var(--green-d)}
.pcard .btn.sm[disabled]{opacity:.5} .pcard .more{font-size:13px}
@media (max-width:860px){#toast{bottom:148px} .main{padding-bottom:164px} .bare .main{padding-bottom:110px} body .fb{display:none} body .fb.low{display:flex;right:14px;bottom:20px} .line.fee .num{flex-basis:100%} .sheet .line>.in{width:130px}}
@media (max-width:520px){.sheet .fg2{grid-template-columns:minmax(0,1fr)} .cnts{gap:6px} .cnts div{padding:8px} .rul td:first-child{width:46%}}
</style>`);

  /* ---------- đọc cài đặt đã lưu vào trạng thái của app.js ---------- */
  const SHOP = (window.SHOP = { fill });
  const paused = {}; // shop → nguồn đang tạm dừng hoặc đã ngắt
  function fill(shop, d) {
    if (!d || !d.settings) return;
    const { settings, sources } = d;
    S.lim[shop] = settings.approval.single_approver_limit_vnd;
    S.ord[shop] = settings.approval.approval_order;
    S.mem[shop] = settings.staff;
    S.own[shop] = (d.tasks || []).map(t => ({ id: t.task_id, name: t.title, asg: t.assignee === "owner" ? "own" : "acc", due: t.due_on, rem: dmy(t.due_on), oid: t.order_id || "", st: TASK_ST[t.status] }));
    S.newch[shop] = settings.channels.map(c => ({ c: CHANNEL[c.channel] || c.channel, s: FEED[c.data_source] }));
    const ok = settings.setup && settings.setup.fee_confirmed_at;
    S.feeok[shop] = ok ? dmy(ok.slice(0, 10)) : "";
    S.off[shop] = {}; paused[shop] = {}; S.sync[shop] = {}; S.fresh[shop] = {}; // S.off để trống: tạm dừng chỉ ngừng lấy dữ liệu mới, đơn đã đối soát vẫn còn
    for (const s of sources) if (s.imports[0]) S.fresh[shop][toUi(s.source_type)] = stamp(s.imports[0].created_at);
    const on = {}, by = {};
    for (const s of settings.sources) {
      const k = toUi(s.source_type);
      if (s.status !== "ACTIVE") paused[shop][k] = s.status;
      if (s.last_synced_at) S.sync[shop][k] = stamp(s.last_synced_at);
      if (s.status === "DISCONNECTED") continue;
      on[k] = s.status === "ACTIVE";
      if (s.mode !== "sample") by[k] = { kind: s.mode, name: s.partner_names.join(", "), names: s.partner_names };
    }
    if (shop === S.shop) { S.on = on; S.how = by; if (settings.setup && settings.setup.completed_at) S.ready = true; }
  }
  const saveSources = (rows, say) => L.commit(() => {}, async () => { await L.api(bridge.put(L.uid("own"), "/settings/sources", { sources: rows })); return say; });
  const srcBody = (k, status) => { const h = how(k); return { source_type: toApi(k), mode: h ? h.kind : "sample", partner_names: (h && h.names) || [], status }; };

  /* Hộp thoại có bước gửi: giữ nguyên hộp thoại tới khi backend trả lời. Backend từ chối thì báo ngay trong hộp, không mất chữ đã nhập. */
  function form(title, body, label, check, send) {
    ask(title, body, label, q => {
      const bad = check && check(q);
      if (bad) { get(".err").classList.remove("busy"); return bad; }
      const b = get("form>.btn"), err = get(".err");
      b.disabled = true;
      err.classList.add("busy");
      const here = () => sheet.open && b.isConnected; // người dùng có thể đã đóng hộp này hoặc mở hộp khác trong lúc chờ
      send(q).then(async say => { if (here()) sheet.close(); await L.after(say); },
        e => { if (!here()) return L.toast(L.money(e.message)); b.disabled = false; err.classList.remove("busy"); err.textContent = L.money(e.message); });
      return "Đang lưu…";
    });
  }
  const post = (path, body) => L.api(bridge.post(me(), path, body));

  /* ---------- thiết lập lần đầu: hồ sơ, nhập dữ liệu, đối soát ---------- */
  const TERMS = `<details class="terms"><summary>Đọc điều khoản</summary>${FMSOnboarding.TERMS}</details>`;
  /* hai mục đích, hai lần đồng ý riêng: cho tư vấn dịch vụ không có nghĩa là cho dùng doanh thu để xét vốn */
  const PURPOSE = {
    adv: { api: "RM_VIEW", name: "Tư vấn dịch vụ thu tiền", see: "Doanh thu, số đơn, tiền đã về và đang về, tỷ lệ đơn khớp, tiền quá hạn, vấn đề đang gặp, tên ngân hàng nhận tiền", why: "Cán bộ VPBank liên hệ shop để gợi ý dịch vụ phù hợp", now: () => (S.adv || {})[S.shop] },
    fin: { api: "FINANCING", name: "Xem xét vốn", see: "Tổng tiền đã nhận của các đơn đã khớp. Chỉ xem được khi shop chọn cả Tư vấn dịch vụ thu tiền", why: SHARE, now: () => S.fin[S.shop] },
  };
  const shared = p => kv([["VPBank được xem", p.see], ["VPBank không được xem", "Mã đơn, người mua, hợp đồng phí"], ["Mục đích", p.why], ["Thời hạn", "12 tháng, rút lại được"]]);
  const STEPS = ["Hồ sơ", "Nguồn dữ liệu", "Đối soát lần đầu"];
  const FILES = `CSV hoặc Excel (.xlsx), tối đa ${MAX_MB} MB`;

  window.srcStat = k => {
    const h = S.on[k] && how(k);
    const st = !S.on[k] ? `<button class="btn sm" data-do="upl" data-s="${k}">${ic("up", 16, 2)}Tải lên</button>`
      : `<span class="chip ${h ? (h.kind === "file" ? "s" : "g") : ""}">${h ? (h.kind === "file" ? "File" : "API") : "Dữ liệu mẫu"}</span>${h ? `<span class="swt on">${esc(h.kind === "file" ? "Đã tải lên" : h.name)}</span>` : ""}<button class="link" data-do="unlink" data-s="${k}">Gỡ</button>`;
    return `<div class="line src"><div><b>${SRC[k][0]}</b><div class="sub small">${SRC[k][1]}</div></div><div class="srcact">${st}</div></div>`;
  };
  /* one upload button on the setup screen; the sources are listed in this window */
  CMD.uplpick = () => {
    sheet.className = "sheet wide";
    sheet.innerHTML = `<header><h2>Tải file lên</h2><button class="link" data-x>Đóng</button></header><div class="body"><div class="box">${used().map(srcStat).join("")}</div><p class="sub small">${FILES}</p><div class="acts"><button class="btn p" data-done>Xong</button></div></div>`;
    get("[data-x]").onclick = get("[data-done]").onclick = () => sheet.close();
    sheet.querySelectorAll("[data-do]").forEach(b => { b.onclick = e => { e.stopPropagation(); if (b.dataset.do === "upl") return wizard(b.dataset.s); sheet.close(); CMD.unlink(b); }; });
    if (!sheet.open) sheet.showModal();
  };
  window.setupView = () => {
    const n = Math.min(S.step + 1, 2), all = used(), on = all.filter(k => S.on[k]), api = all.filter(k => S.on[k] && how(k) && how(k).kind === "api").length;
    const body = n === 1 ? `<h1>Kết nối dữ liệu bán hàng</h1>
        <p class="sub">Chỉ dùng tệp thử đã ẩn thông tin người mua. Bạn cũng có thể xem thử ngay với dữ liệu mẫu.</p>
        <div class="apicta"><span class="apii">${ic("sync", 22, 2)}</span><div><b>${api ? `Đã kết nối ${api}/${all.length} nguồn` : "Kết nối phần mềm"}</b><small>Mỗi nguồn nối được nhiều đối tác, ví dụ cả GHN và J&T</small></div><button class="btn" data-do="apiwin">${api ? "Quản lý" : "Kết nối"}</button></div>
        <div class="apicta upcta"><span class="apii">${ic("up", 22, 2)}</span><div><b>Hoặc tải file lên</b><small>Đã có dữ liệu ${on.length}/${all.length} nguồn. Nguồn chưa có sẽ dùng dữ liệu mẫu</small></div><button class="btn" data-do="uplpick">Tải file lên</button></div>
        <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="next">${on.length ? "Tiếp tục" : "Dùng dữ liệu mẫu"}</button></div>`
      : `<h1>Đối soát lần đầu</h1><p class="sub">Tìm thấy ${cnt(whole())} đơn từ ${D.shops[S.shop].from} đến ${D.cutoff}. Xong bước này, màn Tổng quan sẽ mở với kết quả.</p>
        <h2 class="runh">Hệ thống sẽ thực hiện</h2>${runList()}
        <h2 class="runh">Chia sẻ với VPBank (không bắt buộc)</h2>
        ${Object.entries(PURPOSE).map(([k, p]) => `<label class="chk"><input type="checkbox" data-agree="${k}" ${(S.pick || {})[S.shop + k] ?? !!p.now() ? "checked" : ""}> <span><b>${p.name}.</b> <span class="sub">${p.why}. VPBank xem: ${p.see.charAt(0).toLowerCase() + p.see.slice(1)}.</span></span></label>`).join("")}
        <p class="sub small">VPBank không xem được mã đơn, thông tin người mua và hợp đồng phí. Mỗi đồng ý có hạn 12 tháng.<br>Không chọn vẫn dùng được mọi tính năng. Bạn có thể đổi lại bất cứ lúc nào trong Thiết lập.</p>
        <div class="acts"><button class="btn" data-do="prev">Quay lại</button><button class="btn p" data-do="first">Bắt đầu đối soát</button></div>`;
    return `<div class="setup"><div class="obar"><div class="obh"><b>Thiết lập cửa hàng</b><span>Bước ${n + 1}/${STEPS.length}: ${STEPS[n]}</span></div><div class="ckbar" role="progressbar" aria-label="Tiến độ thiết lập" aria-valuemin="0" aria-valuemax="${STEPS.length}" aria-valuenow="${n + 1}"><i style="width:${(n + 1) / STEPS.length * 100}%"></i></div></div>
      <section class="card big">${body}</section></div>`;
  };
  document.addEventListener("change", e => { const k = e.target.dataset?.agree; if (k) (S.pick ||= {})[S.shop + k] = e.target.checked; }); // màn vẽ lại vẫn giữ lựa chọn
  const agree = (p, u = L.uid("own")) => L.api(bridge.post(u, "/consent", { purpose: p.api, scope: p.why, days: 365 }));
  CMD.unshare = el => {
    const p = PURPOSE[el.dataset.p || "fin"], fin = p.now(); if (!fin || L.busy()) return;
    form("Rút lại đồng ý", "<p>VPBank sẽ không xem được số liệu này của shop nữa. Kết quả đối soát và lịch sử duyệt giữ nguyên.</p>", "Rút lại đồng ý", null,
      async () => { await L.api(bridge.post(L.uid("own"), `/consent/${fin.id}/revoke`)); return "Đã rút lại đồng ý."; });
  };
  CMD.share = el => { const p = PURPOSE[el?.dataset.p || "fin"]; form(`Chia sẻ với VPBank: ${p.name.toLowerCase()}`, `${shared(p)}${TERMS}`, "Đồng ý", null, async () => { await agree(p); return "Đã lưu đồng ý."; }); };
  CMD.first = () => {
    if (L.busy()) return;
    const boxes = [...document.querySelectorAll(".setup [data-agree]")].map(x => { const k = x.dataset.agree, p = PURPOSE[k]; return { k, p, on: x.checked, old: p.now() }; });
    document.querySelectorAll(".setup button, .setup [data-agree]").forEach(b => { b.disabled = true; });
    const go = document.querySelector('[data-do="first"]');
    go.innerHTML = '<span class="spin" aria-hidden="true"></span>Đang đối soát…';
    const shop = S.shop, lo = iso(D.shops[shop].from), hi = iso(D.cutoff), u = L.uid("own", shop);
    L.hold(); // khóa đổi shop từ lúc hoạt ảnh bắt đầu
    run(() => L.commit(() => {}, async () => {
      const gone = data().settings.sources.filter(s => s.status === "DISCONNECTED");
      if (gone.length) await L.api(bridge.put(u, "/settings/sources", { sources: gone.map(s => ({ source_type: s.source_type, mode: "sample", partner_names: [], status: "ACTIVE" })) }));
      const r = await L.api(bridge.post(u, "/runs", { date_from: lo, date_to: hi, scope: "ALL" }));
      await L.api(bridge.put(u, "/settings/setup"));
      for (const { k, p, on, old } of boxes) { // chỉ lưu mục vừa đổi: đánh dấu là đồng ý, bỏ dấu là rút lại
        if (on && !old) await agree(p, u);
        if (!on && old) await L.api(bridge.post(u, `/consent/${old.id}/revoke`));
        if (S.pick) delete S.pick[shop + k]; // lần sau lấy theo trạng thái đã lưu
      }
      S.ready = true; S.step = 0; S.ckshut[shop] = false;
      open_("#/hom-nay");
      return `Đã đối soát ${r.orders_processed} đơn, ${r.need_action} đơn cần xử lý.`;
    }));
  };
  CMD.unlink = el => { if (!L.busy()) saveSources([srcBody(el.dataset.s, "DISCONNECTED")], "Đã gỡ nguồn dữ liệu."); };

  /* Việc nên làm sau khi đã đối soát lần đầu. Không gọi là "hoàn tất thiết lập" vì thiết lập đã xong. */
  window.checklist = () => {
    if (S.role !== "own") return "";
    const u = used(), n = u.filter(k => S.on[k] && how(k)).length;
    const list = [["src", "Kết nối nguồn dữ liệu thật", `Đã kết nối ${n}/${u.length} nguồn, còn lại dùng dữ liệu mẫu.`, n === u.length, "Kết nối dữ liệu"],
      ["fee", "Kiểm tra biểu phí đối tác", "Đối chiếu với hợp đồng.", !!S.feeok[S.shop], "Xem biểu phí"],
      ["mem", "Mời nhân viên", "Khoản lớn, sửa sổ, ghi lỗ cần hai người duyệt.", (S.mem[S.shop] || []).length > 0, "Mời nhân viên"]];
    const done = list.filter(x => x[3]).length; if (done === list.length) return "";
    const cur = list.find(x => x[0] === S.ck && !x[3]) || list.find(x => !x[3]), shut = !S.ckshut[S.shop];
    return `<section class="card ck"><button class="ckh" data-do="ckfold" aria-expanded="${!shut}"><span><b>Hoàn thiện cài đặt shop</b><small>Đã xong ${done}/${list.length}</small></span>${ic(shut ? "go" : "back", 18)}</button>
      <div class="ckbar"><i style="width:${done / list.length * 100}%"></i></div>
      ${shut ? "" : `<ol class="cklist">${list.map(([k, h, d, ok, b]) => `<li class="${ok ? "y" : ""}${k === cur[0] ? " open" : ""}"><button class="cki" data-do="ckopen" data-k="${k}" ${ok ? "disabled" : ""}><i>${ok ? ic("ok", 13, 3) : ""}</i><span>${h}</span></button>${k === cur[0] ? `<div class="ckd"><p class="sub small">${d}</p><button class="btn p sm" data-do="ckgo" data-k="${k}">${b}</button></div>` : ""}</li>`).join("")}</ol>`}</section>`;
  };
  CMD.ckgo = el => { const k = el.dataset.k; if (k === "src") return open_("#/ket-noi"); if (k === "fee") { S.kt = "phi"; return open_("#/kenh"); } S.sy = "mem"; open_("#/he-thong"); };

  /* ---------- cửa sổ kết nối API: nhiều đối tác cho mỗi nguồn, giữ nguyên vị trí đang xem ---------- */
  window.apiWin = focus => {
    const list = used(), bank = D.shops[S.shop].bank;
    const opts = k => (k === "bank" ? (isVP() ? ["VPBank NEO"] : []) : k === "market" ? Object.keys(D.shops[S.shop].ch).filter(c => ["SHOPEE", "TIKTOK"].includes(c)).map(c => CH[c]) : pick(k));
    const now_ = k => (S.on[k] && how(k) && how(k).kind === "api" ? how(k).names : []);
    const was = Object.fromEntries(list.map(k => [k, now_(k).join()])), set = Object.fromEntries(list.map(k => [k, new Set(now_(k))]));
    const group = k => {
      const n = set[k].size, file = S.on[k] && how(k) && how(k).kind === "file";
      return `<section class="pgrp" id="api-${k}"><div class="ghd"><div><b>${SRC[k][0]}</b><small>${SRC[k][1]}</small></div>${n ? `<span class="chip g">${ic("ok", 14, 2.4)}Đã chọn ${n}</span>` : file ? '<span class="chip s">Đang dùng file</span>' : ""}</div><div class="pgrid">${opts(k).map(name => {
        const on = set[k].has(name);
        return `<div class="pcard ${on ? "on" : ""}">${plogo(name)}<div><b>${esc(name)}</b><small>${on ? "Chỉ đọc, đồng bộ 23:59 hằng ngày" : "Chỉ đọc"}</small></div><button class="${on ? "link" : "btn sm"}" data-k="${k}" data-n="${esc(name)}" aria-pressed="${on}" aria-label="${on ? "Ngắt" : "Kết nối"} ${esc(name)}">${on ? "Ngắt" : "Kết nối"}</button></div>`;
      }).join("") || `<div class="pcard off">${plogo(bank)}<div><b>${esc(bank)}</b><small>Chưa có kết nối API. Tải sao kê lên thay thế.</small></div><button class="btn sm" data-file="${k}">Tải sao kê</button></div>`}</div></section>`;
    };
    sheet.className = "sheet wide api";
    sheet.innerHTML = `<header><div><h2>Kết nối API</h2><p class="sub small">Bản demo mô phỏng kết nối, không gọi tới đối tác thật.</p></div><button class="link" data-x>Đóng</button></header><div class="body"></div>
      <footer class="pfoot"><span class="sub small">${ic("lock", 15, 2)}Quyền chỉ đọc</span><span class="pcount"></span><button class="btn p" data-done>Xong</button></footer>`;
    const body = get(".body"), draw = () => { const at = body.scrollTop; body.innerHTML = list.map(group).join(""); body.scrollTop = at; get(".pcount").textContent = `${list.filter(k => set[k].size).length}/${list.length} nguồn`; };
    body.onclick = e => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.file) { save(); return wizard(b.dataset.file); }
      const { k, n } = b.dataset;
      set[k].has(n) ? set[k].delete(n) : set[k].add(n);
      draw();
      const again = [...body.querySelectorAll("button")].find(x => x.dataset.k === k && x.dataset.n === n); if (again) again.focus({ preventScroll: true });
    };
    const save = () => {
      sheet.classList.remove("api"); sheet.removeEventListener("close", save);
      const rows = list.filter(k => [...set[k]].join() !== was[k]).map(k => ({ source_type: toApi(k), mode: set[k].size ? "api" : "sample", partner_names: [...set[k]], status: set[k].size ? "ACTIVE" : "DISCONNECTED" }));
      if (rows.length) saveSources(rows, "Đã lưu kết nối."); else render(true);
    };
    get("[data-x]").onclick = get("[data-done]").onclick = () => sheet.close();
    sheet.addEventListener("close", save);
    draw();
    if (!sheet.open) sheet.showModal();
    if (typeof focus === "string") { const el = document.getElementById("api-" + focus); if (el) body.scrollTop = el.offsetTop - body.offsetTop; }
  };
  CMD.apiwin = () => apiWin();
  CMD.link = el => apiWin(el.dataset.s);
  CMD.pause = el => { if (!L.busy()) saveSources([srcBody(el.dataset.s, "PAUSED")], "Đã tạm dừng."); };
  CMD.resume = el => { if (!L.busy()) saveSources([srcBody(el.dataset.s, "ACTIVE")], "Đã bật lại."); };
  const syncNow = k => { if (L.busy()) return; const u = me(); sheet.close(); L.commit(() => {}, async () => { const r = await L.api(bridge.post(u, `/sources/${toApi(k)}/sync`)); return r.rows_new ? `${SRC[k][0]}: ${r.rows_new} dòng mới.` : `${SRC[k][0]}: không có dữ liệu mới${r.since ? ` từ ${stamp(r.since)}` : ""}.`; }); };

  const isApi = k => S.on[k] && how(k) && how(k).kind === "api";
  CMD.add = el => {
    const k = el.dataset.s, api = isApi(k), can = k !== "bank" || isVP();
    sheet.className = "sheet";
    sheet.innerHTML = `<header><h2>Thêm dữ liệu: ${SRC[k][0].toLowerCase()}</h2><button class="link" data-x>Đóng</button></header><div class="body opts">
      ${can ? `<button class="opt" data-o="api">${ic("plug", 22)}<span><b>${api ? "Đồng bộ ngay" : "Kết nối phần mềm"}</b><small>${api ? `Chỉ lấy dữ liệu mới sau ${lastSync(k)}` : "Tự đồng bộ hằng ngày"}</small></span></button>` : ""}
      <button class="opt" data-o="file">${ic("up", 22)}<span><b>Tải file lên</b><small>${FILES}</small></span></button></div>`;
    get("[data-x]").onclick = () => sheet.close();
    sheet.querySelectorAll(".opt").forEach(b => { b.onclick = () => { if (b.dataset.o === "file") return wizard(k); if (api) return syncNow(k); sheet.close(); if (S.role !== "own") return toast("Chỉ chủ shop kết nối được API."); apiWin(k); }; });
    sheet.showModal();
  };
  CMD.upd = () => {
    sheet.className = "sheet wide";
    sheet.innerHTML = `<header><h2>Cập nhật dữ liệu</h2><button class="link" data-x>Đóng</button></header><div class="body"><div class="box">${used().map(k => { const api = isApi(k), h = how(k);
      return `<div class="line src"><div><b>${SRC[k][0]}</b> ${h ? `<span class="chip ${api ? "g" : "s"}">${api ? "API" : "File"}</span>` : '<span class="chip">Dữ liệu mẫu</span>'}<div class="sub small">${api ? `Đồng bộ lần cuối ${lastSync(k)}` : (S.fresh[S.shop] || {})[k] ? `Tải lên lúc ${S.fresh[S.shop][k]}` : `Dữ liệu đến ${D.cutoff}`}</div></div><div class="srcact"><button class="btn sm" data-${api ? "us" : "uf"}="${k}">${ic(api ? "sync" : "up", 15, 2)}${api ? "Đồng bộ ngay" : "Tải file lên"}</button></div></div>`; }).join("")}</div></div>`;
    get("[data-x]").onclick = () => sheet.close();
    sheet.querySelectorAll("[data-uf]").forEach(b => { b.onclick = () => wizard(b.dataset.uf); });
    sheet.querySelectorAll("[data-us]").forEach(b => { b.onclick = () => syncNow(b.dataset.us); });
    if (!sheet.open) sheet.showModal();
  };
  /* thẻ nguồn của app.js đọc S.off; cho nó thấy trạng thái tạm dừng chỉ trong lúc vẽ thẻ */
  const srcRow0 = srcRow;
  window.srcRow = (k, mine_) => {
    const st = (paused[S.shop] || {})[k];
    S.off[S.shop] = paused[S.shop] || {};
    try {
      const h = srcRow0(k, mine_).replace("Không đối soát đơn từ nguồn này", "Không lấy dữ liệu mới. Kết quả đã đối soát vẫn giữ").replace("Chưa đối soát đơn từ nguồn này", "Không lấy dữ liệu mới");
      if (st !== "PAUSED" || how(k)) return h;
      return h.replace("Chưa kết nối</span>", "Tạm dừng</span>") // đang dùng dữ liệu mẫu thì cũng phải bật lại được
        .replace('<div class="srcact">', `<div class="srcact"><button class="btn sm" data-do="resume" data-s="${k}">Bật lại</button>`);
    } finally { S.off[S.shop] = {}; }
  };
  const connView0 = connView;
  window.connView = () => {
    const rows = (data().sources || []).flatMap(s => s.imports).sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 10);
    return `${connView0()}${rows.length ? `<section class="card"><h2>File đã nhập</h2><div class="wrap"><table class="prevt"><thead><tr><th>File</th><th>Nguồn</th><th class="num">Dòng mới</th><th class="num">Trùng</th><th class="num">Lỗi</th><th>Lúc</th></tr></thead><tbody>${rows.map(b => `<tr><td>${esc(b.file_name)}</td><td>${SRC[toUi(b.source_type)][0]}</td><td class="num">${f(b.rows_new)}</td><td class="num">${f(b.rows_duplicate)}</td><td class="num">${f(b.rows_error)}</td><td>${stamp(b.created_at)}</td></tr>`).join("")}</tbody></table></div></section>` : ""}`;
  };

  /* ---------- nhập file: chọn file, ghép cột, kiểm tra rồi nhập ---------- */
  const b64 = file => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1] || ""); r.onerror = () => no(new Error("Không đọc được file.")); r.readAsDataURL(file); });
  function down(name, text) { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }
  /* File ví dụ để thử: một khoản đối tác đang nợ vừa về, chính dòng đó lặp lại, và một dòng thiếu số tiền. */
  function example() {
    const o = whole().filter(x => x.state === "issue" && OWED.includes(x.rc) && openAmt(x) > 0).sort((a, b) => openAmt(b) - openAmt(a))[0]; if (!o) return "";
    const line = `01/12/2026,${openAmt(o)},,${o.p} tra tien don ${o.id},FT-${o.id.slice(4)}`;
    /* khoản thứ hai không ghi mã đơn, để thử gợi ý theo số tiền */
    const o2 = whole().filter(x => x !== o && x.state === "issue" && OWED.includes(x.rc) && !atCounter(x) && openAmt(x) > 0).sort((a, b) => openAmt(b) - openAmt(a))[0];
    return [TPL.bank.join(","), line, ...(o2 ? [`01/12/2026,${openAmt(o2)},,${o2.p} CHUYEN TIEN COD,FT-${+o2.id.slice(4)}9`] : []), line, "02/12/2026,,,Dong nay thieu so tien,FT-THIEU-TIEN"].join("\n") + "\n";
  }
  window.wizard = (k0, choose) => {
    const W = { k: k0, step: 1, name: "", raw: "", map: null, fix: {}, p: null, busy: false, who: me() };
    const send = confirm => L.api(bridge.post(W.who, `/sources/${toApi(W.k)}/uploads`, { filename: W.name, content_base64: W.raw, mapping: W.map, fixes: W.fix, confirm }));
    const work = async (fn, label) => {
      if (W.busy) return;
      W.busy = true;
      const mark = get(".wz");
      sheet.querySelectorAll("[data-m], [data-bk]").forEach(x => { x.disabled = true; }); // chọn tiếp cột khác lúc này sẽ bị ghi đè
      const b = get("[data-nx]"); if (b) { b.disabled = true; b.textContent = label; }
      let bad = "";
      try { await fn(); } catch (e) { bad = L.money(e.message); }
      W.busy = false;
      const here = sheet.open && sheet.contains(mark);
      if (W.done) { if (here) sheet.close(); return L.after(W.done); }
      if (!here) return bad ? L.toast(bad) : undefined;
      draw();
      if (bad) { const p = get(".err"); p.textContent = bad; p.hidden = false; }
    };
    const check = async () => { W.p = await send(false); W.map = W.p.mapping; };

    const one = () => `${choose ? `<label>Nguồn dữ liệu<select class="in" data-pick>${used().map(x => `<option value="${x}" ${x === W.k ? "selected" : ""}>${SRC[x][0]}</option>`).join("")}</select></label>` : ""}
      <label>${W.raw ? `File đã chọn: ${esc(W.name)}` : "File CSV hoặc Excel"}<input class="in" type="file" data-file accept=".csv,.xlsx"></label><p class="sub small">${FILES}, 5,000 dòng. File có tên cột khác vẫn nhập được, hệ thống sẽ hỏi cách ghép cột.</p>
      <div class="lh"><button type="button" class="link" data-tpl>${ic("copy", 15, 2)} Tải file mẫu</button>${W.k === "bank" && example() ? '<button type="button" class="link" data-ex>Tải file ví dụ để thử</button>' : ""}</div>`;
    const two = () => `<p class="sub small">Chọn cột trong file tương ứng với từng trường. Hệ thống đã ghép sẵn các cột nhận ra được.</p>
      <div class="wrap"><table class="mapt mapw"><thead><tr><th>Trường</th><th>Cột trong file</th></tr></thead><tbody>${W.p.template.map(t => { const x = W.p.examples[t.field];
        return `<tr><td><b>${t.label}</b>${t.required ? ' <span class="chip o">Cần có</span>' : ""}${x ? `<small>${esc(x.raw)}${t.type === "text" ? "" : ` → ${x.value === null ? "không đọc được" : t.type === "money" ? f(x.value) + " VND" : dmy(String(x.value))}`}</small>` : ""}</td><td><select class="in" data-m="${t.field}" aria-label="Cột cho ${t.label}"><option value="">Không có trong file</option>${W.p.columns.filter(Boolean).map(c => `<option ${W.map[t.field] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></td></tr>`; }).join("")}</tbody></table></div>`;
    const three = () => {
      const p = W.p, bad = p.problems.filter(x => x.status === "error"), dup = p.problems.filter(x => x.status === "duplicate"), label = Object.fromEntries(p.template.map(t => [t.field, t.label]));
      const fees = W.k === "bank" ? versions().filter(v => v.verified_at && !v.voided_at && !v.applied).length : 0;
      return `<p class="sub small">Chưa có gì được lưu. Xem các dòng dưới đây, đúng thì bấm nhập.</p>
      <div class="cnts"><div class="good"><b class="num">${f(p.rows_new)}</b>dòng mới, sẽ nhập</div><div><b class="num">${f(p.rows_duplicate)}</b>dòng trùng, bỏ qua</div><div class="${p.rows_error ? "bad" : ""}"><b class="num">${f(p.rows_error)}</b>dòng lỗi, không nhập</div></div>
      ${p.records.length ? `<div><h3 class="grp">Dòng sẽ nhập</h3><div class="wrap"><table class="prevt"><thead><tr><th>Dòng</th><th>Ngày</th><th class="num">Số tiền (VND)</th><th>Nội dung</th><th>Đơn</th></tr></thead><tbody>${p.records.slice(0, 5).map(r => `<tr><td>${r.line_no}</td><td>${dmy(r.record_date)}</td><td class="num">${r.amount_vnd === null ? "" : sg(r.amount_vnd)}</td><td>${esc(r.description || "")}</td><td>${r.order_id || '<span class="sub">Không có mã</span>'}</td></tr>`).join("")}</tbody></table></div>${p.records.length > 5 ? `<p class="sub small">Và ${f(p.records.length - 5)} dòng khác.</p>` : ""}</div>` : ""}
      ${bad.length ? `<div><h3 class="grp">Dòng lỗi</h3><div class="box">${bad.slice(0, 20).map(x => `<div class="line"><div><b>Dòng ${x.line_no}</b><div class="sub small">${esc(x.reason)}</div></div>${x.field && x.field !== "code" ? `<input class="in" data-fix="${x.line_no}" data-f="${x.field}" placeholder="${label[x.field]}" aria-label="Sửa ${label[x.field]} dòng ${x.line_no}" value="${esc((W.fix[x.line_no] || {})[x.field] || "")}">` : ""}</div>`).join("")}</div>${bad.length > 20 ? `<p class="sub small">Và ${bad.length - 20} dòng lỗi khác. Sửa trong file rồi tải lại.</p>` : ""}<button class="btn sm" data-re>Kiểm tra lại</button></div>` : ""}
      ${dup.length ? `<details class="terms"><summary>Dòng trùng (${dup.length})</summary><p class="small">${dup.slice(0, 30).map(x => `Dòng ${x.line_no}: ${esc(x.reason).toLowerCase()}`).join("<br>")}</p></details>` : ""}
      ${W.k === "bank" ? `<div class="note ${p.changes.length ? "g" : ""}"><b>Sau khi nhập:</b> ${p.changes.length ? p.changes.slice(0, 6).map(c => c.received_after_vnd === c.received_before_vnd ? `${c.order_id} đổi kết quả theo mức phí mới` : `${c.order_id} nhận ${f(c.received_after_vnd)} VND${c.missing_after_vnd ? `, còn thiếu ${f(c.missing_after_vnd)} VND` : ", đủ tiền"}`).join("; ") + "." : "không đơn nào đổi kết quả."}${fees ? ` Lần đối soát này cũng áp dụng ${fees} mức phí đã xác nhận.` : ""}</div>${p.rows_outgoing ? `<p class="note">${f(p.rows_outgoing)} dòng tiền ra có nhắc mã đơn. Hệ thống không tự trừ vào đơn vì không biết đó là hoàn khách hay đối tác thu lại. Kiểm tra lại các dòng này.</p>` : ""}` : '<p class="note">Dữ liệu này dùng để tra cứu theo đơn. Kết quả đối soát chỉ đổi khi có sao kê ngân hàng mới.</p>'}`;
    };
    const loose = () => W.p.records.filter(r => !r.order_id && r.amount_vnd > 0).length;
    const draw = () => {
      const at = get(".body") ? get(".body").scrollTop : 0;
      sheet.className = "sheet wide";
      sheet.innerHTML = `<header><h2>${choose ? "Tải file lên" : `Tải file lên: ${SRC[W.k][0].toLowerCase()}`}</h2><button class="link" data-x>Đóng</button></header><div class="body"><p class="wz">Bước ${W.step}/3: ${["chọn file", "ghép cột", "kiểm tra các dòng trước khi nhập"][W.step - 1]}</p>
        ${[one, two, three][W.step - 1]()}<p class="err" role="alert" hidden></p>${W.step === 3 ? FILE_OK : ""}
        <div class="acts">${W.step > 1 ? '<button class="btn" data-bk>Quay lại</button>' : ""}<button class="btn p" data-nx ${(W.step === 1 && !W.raw) || (W.step === 3 && !W.p.rows_new) ? "disabled" : ""}>${W.step === 3 ? `Nhập ${f(W.p.rows_new)} dòng` : "Tiếp tục"}</button></div></div>`;
      if (W.step === W.was) get(".body").scrollTop = at;
      W.was = W.step;
      const on = (q, ev, fn) => { const el = get(q); if (el) el[ev] = fn; };
      on("[data-x]", "onclick", () => sheet.close());
      on("[data-pick]", "onchange", e => { W.k = e.target.value; W.map = null; draw(); });
      on("[data-tpl]", "onclick", () => down(`mau-${W.k}.csv`, TPL[W.k].join(",") + "\n"));
      on("[data-ex]", "onclick", () => down("vi-du-sao-ke.csv", example()));
      on("[data-file]", "onchange", async e => {
        const file = e.target.files[0], say = m => { const p = get(".err"); p.textContent = m; p.hidden = false; };
        W.raw = ""; get("[data-nx]").disabled = true;
        if (!file) return;
        if (!/\.(csv|xlsx)$/i.test(file.name)) return say("Chỉ nhận file .csv hoặc .xlsx. File .xls cũ: mở bằng Excel rồi lưu lại thành .xlsx.");
        if (file.size > MAX_MB * 1e6) return say(`File lớn hơn ${MAX_MB} MB. Tách file theo tháng rồi tải từng file.`);
        let raw; try { raw = await b64(file); } catch (x) { return say(x.message); }
        Object.assign(W, { raw, name: file.name, map: null, fix: {} });
        get("[data-nx]").disabled = !W.raw;
        if (!W.raw) say("File trống.");
      });
      on("[data-bk]", "onclick", () => { W.step = W.step === 3 && W.p.matches_template ? 1 : W.step - 1; draw(); });
      sheet.querySelectorAll("[data-m]").forEach(x => { x.onchange = () => { x.value ? (W.map[x.dataset.m] = x.value) : delete W.map[x.dataset.m]; const c = Object.values(W.map); if (new Set(c).size === c.length) work(check, "Đang kiểm tra…"); }; });
      sheet.querySelectorAll("[data-fix]").forEach(x => { x.oninput = () => { (W.fix[x.dataset.fix] ||= {})[x.dataset.f] = x.value.trim(); }; });
      on("[data-re]", "onclick", () => work(check, "Đang kiểm tra…"));
      on("[data-nx]", "onclick", () => work(async () => {
        if (W.step === 1) { await check(); W.step = W.p.matches_template ? 3 : 2; return; }
        if (W.step === 2) { await check(); if (W.p.missing_fields.length) throw new Error(`Chưa ghép cột: ${W.p.missing_fields.join(", ").toLowerCase()}.`); W.step = 3; return; }
        const r = await send(true), n = r.run ? r.run.orders_changed : 0;
        W.done = `Đã nhập ${f(r.rows_new)} dòng.${r.run ? ` ${n ? `${n} đơn đổi kết quả` : "Không đơn nào đổi kết quả"}, còn ${r.run.need_action} đơn cần xử lý.` : ""}${r.run && loose() ? ` ${loose()} khoản tiền chưa rõ đơn, xem ở mục Đơn hàng.` : ""}`;
      }, W.step === 3 ? "Đang nhập…" : "Đang đọc file…"));
    };
    draw();
    if (!sheet.open) sheet.showModal();
  };
  CMD.upl = el => wizard(el.dataset.s);
  CMD.uplwin = () => wizard("bank", true);

  /* ---------- biểu phí ---------- */
  const contracts = () => data().contracts || [];
  const versions = () => contracts().flatMap(c => c.versions.map(v => ({ ...v, c })));
  const bps = n => `${String(n / 100).replace(".", ",")}%`;
  const feeOf = (v, c) => (c.method === "ESCROW" ? `Hoa hồng ${bps(v.commission_bps)}, Phí thanh toán ${bps(c.payment_fee_bps)}` : [v.percent_bps ? `Phí ${bps(v.percent_bps)}` : "", v.fixed_fee_vnd ? `${f(v.fixed_fee_vnd)} VND/đơn` : ""].filter(Boolean).join(", ") || "Không mất phí");
  const stateOf = v => (v.voided_at ? ["Đã hủy", ""] : !v.verified_at ? ["Chờ chủ shop xác nhận", "o"] : !v.applied ? ["Chờ đối soát lại", "o"] : ["Đang áp dụng", "g"]);
  const span = v => `từ ${dmy(v.effective_from)}${v.effective_to ? ` đến ${dmy(v.effective_to)}` : ""}`;
  const person = id => (/-owner$/.test(id) ? WHO.own.name : WHO.acc.name);

  window.feeBlock = mine_ => {
    const rows = D.shops[S.shop].fees, groups = [...new Set(rows.map(r => r.g))], V = versions(), off = V.filter(v => !v.verified_at && !v.voided_at), todo = V.filter(v => v.verified_at && !v.voided_at && !v.applied);
    const base = r => contracts().find(c => c.contract_id === r.id);
    const line = r => `<div class="line fee"><div><b>${esc(r.p)}</b>${r.chg ? ` <span class="chip">${esc(r.chg)}</span>` : ""}<div class="sub small">${r.pay}${r.p === "MoMo" ? ". Giả định thẻ nội địa" : ""}</div></div><span class="num">${esc(r.fee)}</span></div>
      ${V.filter(v => v.base_contract_id === r.id && !v.voided_at).map(v => `<div class="line fee ver"><div><b>Mức mới</b> <span class="chip ${stateOf(v)[1]}">${stateOf(v)[0]}</span><div class="sub small">Áp dụng ${span(v)}</div></div><span class="num">${feeOf(v, v.c)}</span>${mine_ ? `<button class="link" data-do="feevoid" data-v="${v.fee_version_id}">Hủy</button>` : ""}</div>`).join("")}`;
    const old = v => { const prev = V.filter(x => x.base_contract_id === v.base_contract_id && !x.voided_at && x.effective_from < v.effective_from).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0];
      if (prev) return feeOf(prev, prev.c);
      const r = rows.find(x => x.id === v.base_contract_id); return r && r.hist && v.effective_from < r.hist.from ? r.hist.old : r ? r.fee : ""; };
    const hist = [...V].sort((a, b) => b.created_at.localeCompare(a.created_at)).map(v => `<li><b>${esc(v.c.provider_name)}</b>: ${esc(old(v))} → ${feeOf(v, v.c)} <span class="chip ${stateOf(v)[1]}">${stateOf(v)[0]}</span><small>Áp dụng ${span(v)}. Nguồn: ${FROM[v.source].toLowerCase()}. Ảnh hưởng ${v.affected_orders} đơn. ${person(v.created_by)} nhập lúc ${stamp(v.created_at)}${v.voided_at ? `. Hủy vì: ${esc(v.void_reason || "")}` : ""}</small></li>`)
      .concat(rows.filter(r => r.hist && base(r)).map(r => `<li><b>${esc(r.p)}</b>: ${esc(r.hist.old)} → ${esc(r.hist.new)}<small>Từ ${dmy(r.hist.from)}. Nguồn: hợp đồng ${r.hist.ct}. Giả định thẻ nội địa</small></li>`));
    return `<div class="dpad">${todo.length ? `<p class="note w">${todo.length} mức phí mới đã xác nhận, chưa tính vào đơn nào. <button class="link" data-do="run">Đối soát lại</button></p>` : ""}
      ${off.length && !mine_ ? `<p class="note">${off.length} mức phí mới đang chờ chủ shop xác nhận.</p>` : ""}
      ${mine_ && (!S.feeok[S.shop] || off.length) ? `<div class="fok"><button class="btn p sm" data-do="feeok">Xác nhận biểu phí${off.length ? ` (${off.length} mức mới)` : ""}</button></div>` : S.feeok[S.shop] ? `<p class="sub small">Chủ shop đã xác nhận ngày ${S.feeok[S.shop]}</p>` : ""}
      ${groups.map(g => `<h3 class="grp">${g}</h3><div class="box">${rows.filter(r => r.g === g).map(line).join("")}</div>`).join("")}
      <h3 class="grp">Lịch sử thay đổi</h3><ol class="hist">${hist.join("") || '<li class="sub">Chưa có thay đổi.</li>'}</ol></div>`;
  };
  CMD.feeok = () => { if (!L.busy()) L.commit(() => {}, async () => { const r = await L.api(bridge.post(L.uid("own"), "/contracts/confirm")); return r.fee_version_ids.length ? "Đã xác nhận biểu phí. Bấm Đối soát lại để áp dụng mức mới." : "Đã xác nhận biểu phí."; }); };
  CMD.feevoid = el => { const v = versions().find(x => x.fee_version_id === el.dataset.v);
    form("Hủy mức phí", `<p>${esc(v.c.provider_name)}: ${feeOf(v, v.c)}, ${span(v)}</p><label>Lý do<input class="in" name="w" maxlength="300" placeholder="Ví dụ: nhập nhầm ngày"></label>${v.applied ? '<p class="sub small">Các đơn đã tính theo mức này sẽ đổi lại ở lần đối soát sau.</p>' : ""}`, "Hủy mức phí",
      q => (q.get("w").trim().length < 3 ? "Nhập lý do." : ""), async q => { await L.api(bridge.post(L.uid("own"), `/contracts/versions/${v.fee_version_id}/void`, { reason: q.get("w").trim() })); return "Đã hủy mức phí."; }); };
  CMD.feeedit = () => {
    const rows = D.shops[S.shop].fees.filter(r => contracts().some(c => c.contract_id === r.id)), first = iso(D.cutoff).slice(0, 8) + "01";
    const read = q => { const r = rows[+q.get("p")], c = contracts().find(x => x.contract_id === r.id), t = String(q.get("r")).trim(), x = String(q.get("x") || "").trim(), n = t === "" ? null : Number(t.replace(",", "."));
      return { bad: t && !(n >= 0 && n <= (c.method === "ESCROW" ? 50 : 30)) ? `Phí % từ 0 đến ${c.method === "ESCROW" ? 50 : 30}.` : !t && !x ? "Nhập phí mới." : !q.get("d") ? "Chọn ngày áp dụng." : q.get("e") && q.get("e") < q.get("d") ? "Ngày kết thúc phải sau ngày áp dụng." : "",
        body: { base_contract_id: r.id, [c.method === "ESCROW" ? "commission_bps" : "percent_bps"]: n === null ? null : Math.round(n * 100), fixed_fee_vnd: x ? int(x) : null, effective_from: q.get("d"), effective_to: q.get("e") || null, source: q.get("s") } }; };
    form("Sửa biểu phí", `<label>Đối tác<select class="in" name="p">${rows.map((r, i) => `<option value="${i}">${esc(r.p)}</option>`).join("")}</select></label><p class="sub small" id="fcur"></p>
      <div class="fg2"><label><span id="flab"></span><input class="in num" name="r" inputmode="decimal" autocomplete="off"></label><label id="ffix">Phí cố định (VND/đơn)<input class="in num" name="x" inputmode="numeric" autocomplete="off"></label></div>
      <div class="fg2"><label>Áp dụng từ ngày<input class="in" type="date" name="d" value="${first}"></label><label>Đến ngày (không bắt buộc)<input class="in" type="date" name="e"></label></div>
      <label>Nguồn<select class="in" name="s">${Object.entries(FROM).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label><p class="note" id="faff"></p>`, "Lưu", q => read(q).bad,
      async q => { const v = await post("/contracts", read(q).body); return !v.verified_at ? "Đã lưu. Chờ chủ shop xác nhận." : v.affected_orders ? `Đã lưu. Đối soát lại để áp dụng cho ${v.affected_orders} đơn.` : "Đã lưu biểu phí."; });
    const fm = get("form"), say = t => { const p = get("#faff"); if (p) p.textContent = t; };
    let turn = 0;
    const look = wait(async () => {
      const x = read(new FormData(fm)), n = ++turn;
      if (x.bad) return say("Nhập phí mới để xem số đơn bị ảnh hưởng. Ô để trống giữ nguyên mức hiện tại.");
      const r = await bridge.post(me(), "/contracts", { ...x.body, dry_run: true }).catch(() => null);
      if (n !== turn || !r) return;
      say(!r.ok ? r.data.detail : r.data.affected_orders ? `Ảnh hưởng ${r.data.affected_orders} đơn đã có. Kết quả chỉ đổi sau khi xác nhận và đối soát lại. Đơn đã được trả theo phí cũ sẽ chuyển sang Cần xử lý.` : "Chưa có đơn trong khoảng ngày này. Áp dụng cho đơn mới.");
    });
    const show = () => { const r = rows[+fm.elements.p.value], c = contracts().find(x => x.contract_id === r.id), sale = c.method === "ESCROW";
      get("#fcur").textContent = `Hiện tại: ${r.fee}`; get("#flab").textContent = sale ? "Hoa hồng sàn (%)" : "Phí theo % giá trị đơn"; get("#ffix").hidden = sale;
      fm.elements.r.placeholder = String((sale ? c.commission_bps : c.percent_bps) / 100).replace(".", ","); fm.elements.x.placeholder = f(c.fixed_fee_vnd || 0); if (sale) fm.elements.x.value = ""; look(); };
    fm.elements.p.onchange = () => { fm.elements.r.value = fm.elements.x.value = ""; show(); };
    fm.addEventListener("input", look); show();
  };

  /* ---------- tiền về chưa rõ đơn: gợi ý đơn đang thiếu đúng số tiền, người dùng chọn ---------- */
  const credits = () => data().credits || { unknown: [], linked: [] };
  const credit = id => credits().unknown.find(x => x.line_id === id);
  const canLink = () => S.role === "own" || S.role === "acc";
  const pickLine = (x, c) => `<div class="line"><div><a class="link" href="#/don/${c.order_id}"><b>${c.order_id}</b></a><div class="sub small">${[CH[c.channel], NAME_(c.provider), `đặt ${dmy(c.order_date)}`, c.in_transit ? "Đang về" : ""].filter(Boolean).join(" · ")}</div></div>${canLink() ? `<button class="btn sm" data-do="crlink" data-v="${x.line_id}" data-k="${c.order_id}">Gắn vào đơn</button>` : ""}</div>`;
  const NAME_ = p => (byProvider(p) || {}).p || p;
  const byProvider = p => D.orders.find(o => o.shop === S.shop && (bridge.findings[o.id] || {}).provider === p);
  const creditCard = () => {
    const { unknown, linked } = credits(); if (!unknown.length && !linked.length) return "";
    return `<section class="card" id="credits"><header><div><h2>Tiền về chưa rõ đơn</h2>${unknown.length ? '<p class="sub small">Gợi ý các đơn đang thiếu đúng số tiền</p>' : ""}</div>${unknown.length ? `<span class="chip o">${unknown.length} khoản</span>` : ""}</header>
      ${unknown.map(x => `<div class="crd"><div class="crt"><span>${esc(x.description || "Không có nội dung")}<span class="sub small"> · ${dmy(x.value_date)}</span></span><b class="num">+${f(x.amount_vnd)}</b></div>${x.candidates.map(c => pickLine(x, c)).join("") || '<p class="sub small">Không có đơn nào thiếu đúng số tiền này.</p>'}${x.candidates_total > x.candidates.length ? `<p class="sub small">Và ${x.candidates_total - x.candidates.length} đơn khác cùng số tiền.</p>` : ""}</div>`).join("")}
      ${linked.length ? `<details class="terms" ${unknown.length ? "" : "open"}><summary>Đã gắn (${linked.length})</summary>${linked.map(x => `<div class="line"><div><a class="link" href="#/don/${x.order_id}"><b>${x.order_id}</b></a><div class="sub small">${f(x.amount_vnd)} VND · ${dmy(x.value_date)} · ${person(x.linked_by)} gắn lúc ${stamp(x.linked_at)}</div></div>${x.can_unlink && canLink() && !isLocked(x.value_date) ? `<button class="link" data-do="crunlink" data-v="${x.line_id}">Gỡ</button>` : ""}</div>`).join("")}</details>` : ""}</section>`;
  };
  CMD.crlink = el => {
    const x = credit(el.dataset.v), id = el.dataset.k; if (!x || L.busy()) return;
    const others = x.candidates_total - 1;
    form("Gắn tiền vào đơn", `${kv([["Đơn hàng", id], ["Số tiền", vnd(x.amount_vnd)], ["Ngày tiền về", dmy(x.value_date)], ["Nội dung", esc(x.description || "")]])}${others ? `<p class="note w">Có ${others} đơn khác cũng thiếu số tiền này. Kiểm tra chứng từ trước khi gắn.</p>` : ""}`, "Gắn vào đơn", null,
      async () => { await post(`/credits/${x.line_id}/link`, { order_id: id }); return `Đã gắn ${f(x.amount_vnd)} VND vào ${id}.`; });
  };
  CMD.crunlink = el => { if (L.busy()) return; const u = me(), id = el.dataset.v; L.commit(() => {}, async () => { const r = await L.api(bridge.post(u, `/credits/${id}/unlink`)); return `Đã gỡ khoản tiền khỏi ${r.order_id}.`; }); };
  const ordersView0 = ordersView;
  window.ordersView = () => { const h = ordersView0(), c = ["issue", "all"].includes(S.tab) ? creditCard() : ""; return c ? h.replace('<section class="card">', `${c}<section class="card">`) : h; };
  const detail0 = detail;
  window.detail = id => {
    const o = byId(id); let h = detail0(id); if (!o || o.shop !== S.shop) return h;
    if (isLocked(iso(o.date))) h = h.replace("</h1>", ' <span class="chip">Kỳ đã khóa</span></h1>');
    const x = credits().unknown.find(u => u.candidates.some(c => c.order_id === id)); if (!x) return h;
    const box = `<section class="card"><h2>Tiền về trùng số tiền</h2>${kv([["Số tiền", vnd(x.amount_vnd)], ["Ngày tiền về", dmy(x.value_date)], ["Nội dung", esc(x.description || "")]])}${canLink() ? `<div class="acts"><button class="btn sm" data-do="crlink" data-v="${x.line_id}" data-k="${id}">Gắn vào đơn</button></div>` : ""}</section>`;
    return h.replace('<div class="g2">', `<div class="g2">${box}`);
  };

  /* ---------- khóa kỳ đối soát ---------- */
  const period = () => data().period || {};
  const isLocked = day => !!period().locked_until && day <= period().locked_until;
  const nextDay = d => { const x = new Date(`${d}T00:00:00Z`); x.setUTCDate(x.getUTCDate() + 1); return x.toISOString().slice(0, 10); };
  const openFrom = () => (period().locked_until ? nextDay(period().locked_until) : iso(D.shops[S.shop].from));
  const closing = s => kv([["Đơn trong kỳ", f(s.orders)], ["Đã khớp", f(s.matched)], ["Đang về", `${f(s.in_transit)} đơn, ${vnd(s.in_transit_vnd)}`], ["Chưa khớp, chuyển sang kỳ sau", `${f(s.open)} đơn, ${vnd(s.missing_vnd)}`]]);
  const lockTab = mine_ => {
    const p = period(), all = p.locked_until && p.locked_until >= p.last_date;
    return `${head("Khóa kỳ đối soát", "Sau khi khóa, số liệu của kỳ không thay đổi", S.role === "own" || S.role === "acc" ? (all ? "" : '<button class="btn sm" data-do="lock">${p.locked_until ? "Khóa kỳ tiếp theo" : "Khóa kỳ"}</button>') : "")}
      ${p.locked_until ? `${kv([["Đã khóa đến hết", dmy(p.locked_until)], ["Người khóa", `${person(p.locked_by)}, ${stamp(p.locked_at)}`]])}<h3 class="grp">Số liệu khi khóa</h3>${closing(p.lock_snapshot)}${mine_ ? '<p class="small"><button class="link" data-do="unlock">Mở khóa</button></p>' : ""}` : '<p class="note">Chưa khóa kỳ nào.</p>'}
      <h3 class="grp">Trong kỳ đã khóa</h3><table class="rul"><tbody><tr><td>Nhập chứng từ, sao kê</td><td>Không được</td></tr><tr><td>Sửa hoặc hủy biểu phí</td><td>Không được</td></tr><tr><td>Đối soát lại</td><td>Không được</td></tr><tr><td>Ghi nhận tiền về sau ngày khóa</td><td>Được, tính vào kỳ sau</td></tr><tr><td>Mở khóa</td><td>Chủ shop, cần ghi lý do</td></tr></tbody></table>`;
  };
  CMD.lock = () => {
    const p = period(), lo = openFrom(), hi = p.last_date, end = new Date(Date.UTC(+lo.slice(0, 4), +lo.slice(5, 7), 0)).toISOString().slice(0, 10);
    form("Khóa kỳ đối soát", `<label>Khóa đến hết ngày<input class="in" type="date" name="d" value="${end < hi ? end : hi}" min="${lo}" max="${hi}"></label><div id="lprev"><p class="sub small">Đang tải số liệu…</p></div>`, "Khóa kỳ", q => (q.get("d") ? "" : "Chọn ngày khóa."),
      async q => { await post("/period/lock", { until: q.get("d") }); return `Đã khóa kỳ đến hết ${dmy(q.get("d"))}.`; });
    const fm = get("form"); let turn = 0;
    const look = wait(async () => {
      const d = new FormData(fm).get("d"), n = ++turn; if (!d) return;
      const r = await bridge.post(me(), "/period/lock", { until: d, dry_run: true }).catch(() => null), box = get("#lprev");
      if (n !== turn || !r || !box) return;
      box.innerHTML = r.ok ? closing(r.data.snapshot) : `<p class="note w">${esc(r.data.detail)}</p>`; get("form>.btn").disabled = !r.ok;
    });
    fm.addEventListener("input", look); look();
  };
  CMD.unlock = () => form("Mở khóa kỳ", `<p>Kỳ đến hết ${dmy(period().locked_until)} sẽ sửa được trở lại.</p><label>Lý do<input class="in" name="r" maxlength="200" autocomplete="off"></label>`, "Mở khóa", q => (q.get("r").trim().length < 3 ? "Nhập lý do mở khóa." : ""),
    async q => { await L.api(bridge.post(L.uid("own"), "/period/unlock", { reason: q.get("r").trim() })); return "Đã mở khóa kỳ."; });
  const home0 = window.home;
  window.home = () => { const u = period().locked_until, h = home0(); return u ? h.replace(`Dữ liệu đến hết ${D.cutoff}</p>`, `Dữ liệu đến hết ${D.cutoff} · Đã khóa kỳ đến ${dmy(u)}</p>`) : h; };

  /* ---------- đối soát lại ---------- */
  window.rerun = () => {
    if (openFrom() > iso(D.cutoff)) return toast("Các kỳ đã khóa. Chủ shop cần mở khóa trước khi đối soát lại.");
    const lo = openFrom(), hi = iso(D.cutoff), body = q => ({ date_from: q.get("a"), date_to: q.get("b"), scope: q.get("s") });
    const bad = q => (!q.get("a") || !q.get("b") || q.get("a") > q.get("b") ? "Khoảng ngày không hợp lệ." : "");
    form("Đối soát lại", `<div class="fg2"><label>Từ ngày<input class="in" type="date" name="a" value="${lo}" min="${lo}" max="${hi}"></label><label>Đến ngày<input class="in" type="date" name="b" value="${hi}" min="${lo}" max="${hi}"></label></div>
      <fieldset class="pick"><legend>Phạm vi</legend><label><input type="radio" name="s" value="CHANGED" checked> Đơn mới, đơn chưa khớp và đơn có thay đổi</label><label><input type="radio" name="s" value="ALL"> Tất cả đơn trong khoảng ngày</label></fieldset><p class="note" id="rprev">Đang đếm số đơn…</p>`, "Bắt đầu đối soát", bad,
      async q => { const r = await post("/runs", body(q)); return `Đã đối soát ${r.orders_processed} đơn, ${r.orders_changed} đơn đổi kết quả, ${r.need_action} đơn cần xử lý.`; });
    const fm = get("form");
    let turn = 0;
    const look = wait(async () => {
      const q = new FormData(fm), n = ++turn, b = bad(q), say = t => { const p = get("#rprev"); if (p) p.textContent = t; };
      if (b) return say(b);
      const r = await bridge.post(me(), "/runs", { ...body(q), dry_run: true }).catch(() => null);
      if (n !== turn || !r) return;
      const x = r.data;
      say(!r.ok ? x.detail : q.get("s") === "ALL" ? `Sẽ đối soát ${x.orders_total} đơn. ${x.orders_changed} đơn sẽ đổi kết quả.`
        : `Sẽ đối soát ${x.orders_processed} đơn: ${x.orders_unmatched} đơn chưa khớp${x.orders_fee_changed ? `, ${x.orders_fee_changed} đơn đã khớp nhưng có thay đổi` : ""}. Bỏ qua ${x.orders_skipped} đơn đã khớp. ${x.orders_changed} đơn sẽ đổi kết quả.`);
    });
    fm.addEventListener("input", look); look();
  };
  CMD.run = rerun;

  /* ---------- kênh bán, nhân viên, quy tắc duyệt ---------- */
  CMD.chadd = () => {
    const have = [...Object.keys(D.shops[S.shop].ch), ...(data().settings.channels || []).map(c => c.channel)], opts = Object.entries(CHANNEL).filter(([k]) => !have.includes(k));
    if (!opts.length) return toast("Shop đã có đủ các kênh online đang hỗ trợ.");
    form("Thêm kênh bán", `<label>Kênh<select class="in" name="c">${opts.map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label><label>Nguồn dữ liệu đơn hàng<select class="in" name="s">${Object.entries(FEED).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>`, "Thêm kênh", null,
      async q => { await post("/channels", { channel: q.get("c"), data_source: q.get("s") }); return "Đã thêm kênh bán. Kết nối dữ liệu để bắt đầu đối soát."; });
  };
  /* ---------- việc shop tự ghi ---------- */
  CMD.addtask = () => { if (L.busy()) return; ownWarned = ""; form("Thêm việc", ownForm(), "Thêm việc", ownCheck, async q => {
    const v = ownValues(q); await L.api(bridge.post(me(), "/tasks", { title: v.name, assignee: v.asg === "own" ? "owner" : "accountant", due_on: v.due, order_id: v.oid || null })); return "Đã thêm việc."; }); };
  window.moveOwn = (id, lane) => { const t = ownById(id); if (!t || L.busy() || TASK_ST[TASK_LANE[lane]] === t.st) return;
    L.commit(() => {}, async () => { await L.api(bridge.put(me(), `/tasks/${id}`, { status: TASK_LANE[lane] })); return `Đã chuyển sang ${laneName(lane)}.`; }); };
  window.removeOwn = id => { if (!L.busy()) L.commit(() => {}, async () => { await L.api(bridge.del(me(), `/tasks/${id}`)); return "Đã xóa việc."; }); };

  CMD.invite = () => form("Mời nhân viên", `<label>Họ tên<input class="in" name="n" maxlength="60" autocomplete="off"></label><label>Số điện thoại hoặc email<input class="in" name="c" maxlength="80" autocomplete="off"></label>
      <label>Vai trò<select class="in" name="r">${Object.entries(STAFF).map(([k, [t, d]]) => `<option value="${k}">${t}: ${d.toLowerCase()}</option>`).join("")}</select></label><p class="sub small">Bản demo chỉ lưu lời mời, không gửi tin nhắn.</p>`, "Lưu lời mời",
    q => (q.get("n").trim().length < 2 ? "Nhập họ tên." : !/^(\+?\d[\d ]{8,18}|[^@\s]+@[^@\s]+\.[^@\s]+)$/.test(q.get("c").trim()) ? "Nhập số điện thoại hoặc email hợp lệ." : ""),
    async q => { await L.api(bridge.post(L.uid("own"), "/staff/invitations", { name: q.get("n").trim(), contact: q.get("c").trim(), role: q.get("r") })); return "Đã lưu lời mời."; });
  CMD.limedit = () => {
    const a = data().settings.approval, alt = (S.mem[S.shop] || []).filter(m => m.role === "approver2");
    form("Quy tắc duyệt", `<fieldset class="pick"><legend>Ai được duyệt việc?</legend><div class="box">${ordPick(a.approval_order, false, true)}</div></fieldset><label>Một người duyệt đến (VND)<input class="in num" name="l" inputmode="numeric" value="${f(a.single_approver_limit_vnd)}"></label><p class="sub small">Tối đa ${f(MAX)} VND. Áp dụng cho yêu cầu lập sau khi lưu.</p>
      <label>Người duyệt thay khi không có kế toán<select class="in" name="s"><option value="">Chưa chỉ định</option>${alt.map(m => `<option value="${m.invitation_id}" ${m.invitation_id === a.second_approver_invite_id ? "selected" : ""}>${esc(m.display_name)}</option>`).join("")}</select></label>${alt.length ? "" : '<p class="sub small">Mời một nhân viên với vai trò người duyệt thay để chỉ định.</p>'}`, "Lưu",
      q => { const n = int(q.get("l")); return !n || n > MAX ? `Hạn mức từ 1 đến ${f(MAX)} VND.` : ""; },
      async q => { await L.api(bridge.put(L.uid("own"), "/settings/approval", { single_approver_limit_vnd: int(q.get("l")), second_approver_invite_id: q.get("s") || null, approval_order: q.get("ord") })); return "Đã lưu quy tắc duyệt."; });
  };

  /* ---------- Thiết lập: cửa hàng, nhân viên, quy tắc duyệt, dữ liệu, hoạt động ---------- */
  SYS_NAV.splice(0, SYS_NAV.length, ["Cửa hàng", [["store", "Thông tin cửa hàng"], ["mem", "Nhân viên và phân quyền"], ["terms", "Điều khoản và chia sẻ dữ liệu"], ["lock", "Khóa kỳ đối soát"]]],
    ["Hoạt động", [["log", "Nhật ký"], ["qa", "Chất lượng AI"]]]);
  window.memTab = mine_ => {
    const staff = S.mem[S.shop] || [], a = (data().settings || {}).approval || {}, alt = staff.find(m => m.invitation_id === a.second_approver_invite_id), lim = f(limit()), both = free() ? "Cả hai, ai duyệt trước cũng được" : "Kế toán trước, chủ shop sau";
    const person_ = (ini, name, chip_, note) => `<div class="line"><i class="av">${esc(ini)}</i><div><b>${esc(name)}</b>${chip_}<div class="sub small">${esc(note)}</div></div></div>`;
    return `${head("Nhân viên", "", mine_ ? '<button class="btn sm" data-do="invite">Mời nhân viên</button>' : "")}${ro(mine_)}
      <div class="box">${person_(WHO.own.ini, WHO.own.name, "", "Chủ shop. Toàn quyền")}${person_(WHO.acc.ini, WHO.acc.name, "", "Kế toán. Lập yêu cầu, duyệt trong hạn mức")}
      ${staff.map(m => person_(m.display_name.split(" ").slice(-2).map(x => x[0]).join("").toUpperCase(), m.display_name, ' <span class="chip o">Chờ chấp nhận</span>', `${STAFF[m.role][0]}. ${STAFF[m.role][1]}. ${m.contact_masked}`)).join("")}</div>
      <div class="rhd"><h3 class="grp">Ai duyệt khoản nào</h3>${mine_ ? '<button class="link" data-do="limedit">Sửa quy tắc</button>' : ""}</div>
      <table class="rul"><thead><tr><th>Yêu cầu</th><th>Người duyệt</th></tr></thead><tbody>
      <tr><td>Đến ${lim} VND</td><td>${free() ? "Kế toán hoặc chủ shop" : "Kế toán"}</td></tr><tr><td>Trên ${lim} VND</td><td>${both}</td></tr><tr><td>Sửa sổ kế toán, ghi lỗ</td><td>${both}</td></tr>
      <tr><td>Shop không có kế toán</td><td>Chủ shop trước, ${alt ? `<b>${esc(alt.display_name)}</b> sau` : "người duyệt thay sau. Chưa chỉ định"}</td></tr></tbody></table>`;
  };
  const termsTab = mine_ => {
    const one = ([k, p]) => { const on = p.now(); return `<h3 class="grp">${p.name}</h3>${kv([["Trạng thái", on ? '<span class="chip g">Đã đồng ý</span>' : '<span class="chip">Chưa đồng ý</span>'], ...(on ? [["Ngày đồng ý", on.at], ["Hết hạn", on.exp]] : []), ["VPBank được xem", on ? p.see : "Không có số liệu nào"], ["Mục đích", p.why]])}
      ${mine_ ? (on ? `<p class="small"><button class="link" data-do="unshare" data-p="${k}">Rút lại đồng ý</button></p>` : `<div class="acts"><button class="btn sm" data-do="share" data-p="${k}">Đồng ý chia sẻ</button></div>`) : ""}`; };
    return `${head("Điều khoản và chia sẻ dữ liệu")}${ro(mine_)}${Object.entries(PURPOSE).map(one).join("")}${TERMS}
      <h3 class="grp">Dữ liệu người mua</h3><div class="box"><div class="line"><div><b>Ẩn thông tin người mua</b><div class="sub small">Tên, số điện thoại, địa chỉ</div></div><span class="swt on">Luôn bật</span></div></div>`;
  };
  const qaTab = () => {
    const r = data().reviews; if (!r) return head("Chất lượng AI");
    const back = { amounts_ok: "số tiền", cause_ok: "nguyên nhân", evidence_ok: "chứng từ", action_ok: "việc đề xuất" };
    return `${head("Chất lượng AI", "Góp ý 👍/👎 của chủ shop và kế toán cho câu trả lời và bản nháp của AI")}
      ${r.reviewed ? `<div class="cnts"><div><b class="num">${r.reviewed}</b>lần đánh giá</div><div class="good"><b class="num">${r.passed}</b>đạt cả 4 câu</div><div class="${r.reviewed - r.passed ? "bad" : ""}"><b class="num">${r.reviewed - r.passed}</b>chưa đạt</div></div>` : '<p class="note">Chưa có góp ý nào. Bấm 👍 hoặc 👎 dưới câu trả lời của trợ lý AI hoặc dưới bản nháp AI viết.</p>'}
      <h3 class="grp">Bốn câu hỏi</h3><div class="box">${r.questions.map(q => `<div class="line"><div><b>${q.question}</b>${q.total ? `<div class="meter"><i style="width:${q.yes / q.total * 100}%"></i></div>` : ""}</div>${q.total ? `<span class="swt on">${q.yes}/${q.total}</span>` : ""}</div>`).join("")}</div>
      ${r.not_passed.length ? `<h3 class="grp">Chưa đạt</h3><div class="box">${r.not_passed.map(x => `<div class="line"><div><b>${x.subject_type === "chat" ? "Câu trả lời" : "Bản nháp"}${x.order_id ? ` về ${x.order_id}` : ""}</b><div class="sub small">Sai ${Object.keys(back).filter(k => !x[k]).map(k => back[k]).join(", ")}${x.note ? `. ${esc(x.note)}` : ""}</div></div></div>`).join("")}</div>` : ""}`;
  };
  window.settings = (kind, force) => {
    const acc = kind === "acc", nav = acc ? ACC_NAV : SYS_NAV, key = acc ? "st" : "sy", tabs = Object.fromEntries(nav.flatMap(g => g[1])), title = acc ? "Tài khoản" : "Thiết lập";
    if (force) S[key] = force;
    const t = tabs[S[key]] ? S[key] : nav[0][1][0][0];
    const body = { profile: profileTab, security: securityTab, noti: notiTab, store: storeTab, mem: memTab, terms: termsTab, log: logTab, qa: qaTab, lock: lockTab }[t](S.role === "own");
    return `<div class="hi"><h1>${title}</h1></div><div class="setl"><nav class="snav card" aria-label="${title}">${nav.map(([g, l]) => `<h3 class="grp">${g}</h3>${l.map(([k, v]) => `<button data-do="stab" data-g="${key}" data-t="${k}" ${t === k ? 'aria-current="page"' : ""}>${v}</button>`).join("")}`).join("")}</nav><section class="card stab">${body}</section></div>`;
  };

  /* ---------- tài khoản: bản demo chưa có đăng nhập thật, nên không báo là đã làm ---------- */
  const soon = html => html.replace("</header>", '</header><p class="note">Bản demo chưa có đăng nhập và gửi tin thật. Các mục dưới đây để xem trước, chưa thay đổi được.</p>');
  const securityTab0 = securityTab, notiTab0 = notiTab, later = what => () => toast(`Bản demo chưa hỗ trợ ${what}.`);
  window.securityTab = () => soon(securityTab0()); window.notiTab = () => soon(notiTab0());
  Object.assign(CMD, { mfa: later("xác thực 2 bước"), devout: later("đăng xuất thiết bị"), devall: later("đăng xuất thiết bị"), noti: later("gửi thông báo") });

  /* ---------- 👍/👎 dưới câu trả lời và bản nháp của AI. 👎 mở hộp nhỏ hỏi sai ở đâu ---------- */
  const THUMB = d => `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"${d ? ' style="transform:scaleY(-1)"' : ""}><path d="M7 10v11H4a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h3zm0 0 4-8a2.5 2.5 0 0 1 2.5 2.5V9h5.6a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 17.7 21H7"/></svg>`;
  const WRONG = [["amounts_ok", "Sai số tiền hoặc ngày"], ["cause_ok", "Sai nguyên nhân"], ["evidence_ok", "Thiếu chứng từ"], ["action_ok", "Đề xuất chưa hợp lý"]];
  S.rated = S.rated || {};
  window.rateBar = (kind, id) => {
    if (!id || !["acc", "own"].includes(S.role)) return "";
    const v = S.rated[id];
    return `<div class="rate" data-kind="${kind}" data-id="${id}">${v ? `<span class="rt-done">${v === "up" ? "Cảm ơn bạn đã xác nhận." : "Cảm ơn bạn. Góp ý đã được ghi lại."}</span>` : `<span>${kind === "chat" ? "Câu trả lời này có đúng không?" : "Bản nháp này có đúng không?"}</span>`}
      <button type="button" class="rt${v === "up" ? " on" : ""}" data-rt="up" aria-label="Đúng" title="Đúng" ${v ? "disabled" : ""}>${THUMB()}</button><button type="button" class="rt${v === "down" ? " on" : ""}" data-rt="down" aria-label="Chưa đúng" title="Chưa đúng" ${v ? "disabled" : ""}>${THUMB(1)}</button></div>`;
  };
  const send = (kind, id, bad, note) => post("/ai/reviews", { subject_type: kind, subject_id: id, note, ...Object.fromEntries(WRONG.map(([k]) => [k, !bad.includes(k)])) });
  window.RATE = (b, then) => {
    const bar = b.closest(".rate"), { kind, id } = bar.dataset, done = v => { S.rated[id] = v; if (bar.isConnected) bar.outerHTML = rateBar(kind, id); if (then) then(); };
    if (b.dataset.rt === "up") { b.classList.add("on"); send(kind, id, [], "").then(() => done("up"), e => { b.classList.remove("on"); toast(L.money(e.message)); }); return; }
    form("Điều gì chưa đúng?", `<p class="sub small">Chọn một hoặc nhiều ý. Góp ý giúp AI trả lời đúng hơn cho shop của bạn.</p>
      <div class="pills">${WRONG.map(([k, t]) => `<label class="pill"><input type="checkbox" name="w" value="${k}"><span>${t}</span></label>`).join("")}</div>
      <label>Cho chúng tôi biết thêm (không bắt buộc)<textarea class="in" name="note" maxlength="500" placeholder="Ví dụ: phí COD đúng ra là 1.5%, không phải 2%"></textarea></label>`, "Gửi góp ý",
      q => (q.getAll("w").length ? "" : "Chọn ít nhất một ý."),
      async q => { await send(kind, id, q.getAll("w"), q.get("note").trim()); done("down"); return "Cảm ơn bạn. Góp ý đã được ghi lại."; });
  };
  document.addEventListener("click", e => { const b = e.target.closest("[data-rt]"); if (b && !b.disabled) RATE(b); });

  /* ---------- nối vào app.js ---------- */
  for (const shop of Object.keys(L.store)) fill(shop, L.store[shop]);
  render(true);
})();
