/* Màn của cán bộ VPBank: doanh thu và tình trạng shop, bảng việc tư vấn, hồ sơ từng shop. Nạp sau shop.js.
   Mọi con số lấy từ /rm/portfolio và /rm/merchants/{id}. Backend chỉ trả số của shop đã đồng ý, nên ở đây không lọc lại quyền. */
"use strict";
(() => {
  const bridge = window.API_BRIDGE, L = window.LIVE, RM = "u-rm";
  if (!bridge.ok || !L) return;
  window.BANKNAV = [["hom-nay", "home", "Tổng quan"], ["viec", "todo", "Việc cần làm", "Việc"], ["khach", "shop", "Khách hàng"]];
  const NAME = { MerchantQR: "MerchantQR", EcomPay: "EcomPay", SmartPOS: "SmartPOS", ACCOUNT: "Nhận tiền về VPBank" };
  const WHAT = { MerchantQR: "Mã QR nhận tiền", EcomPay: "Cổng thanh toán cho website", SmartPOS: "Máy nhận thẻ tại quầy", ACCOUNT: "Đổi tài khoản nhận tiền từ sàn và hãng vận chuyển" };
  const GROUP = { gateway: "Cổng thanh toán, ví, thẻ", qr: "VietQR, chuyển khoản", market: "Sàn thương mại điện tử", carrier: "Tiền COD" };
  const STAGE = { NEW: ["Chưa liên hệ", ""], CONTACTED: ["Đã liên hệ", "s"], INTERESTED: ["Shop quan tâm", "s"], PILOT: ["Chạy thử", "o"], ACTIVE: ["Đang dùng", "g"], DECLINED: ["Shop từ chối", ""] };
  const STATUS = { stuck: ["Đang vướng tiền", "r"], down: ["Doanh thu giảm", "o"], ok: ["Ổn định", "g"] };
  const LANES = [["NEW", "Cần liên hệ", "todo", "Không có shop nào cần gọi."], ["CONTACTED", "Đã liên hệ", "msg", "Gọi xong thì kéo thẻ vào đây."], ["INTERESTED", "Shop quan tâm", "list", "Shop muốn nghe thêm."],
    ["PILOT", "Chạy thử", "clock", "Shop đang thử dịch vụ."], ["DONE", "Kết thúc", "mark", "Đang dùng hoặc từ chối."]];
  const gap = () => (list.cutoff_date === "2026-12-02" ? "Từ 21 đến 27/11 dữ liệu thiếu đơn ở mọi shop, nên mức giảm có thể cao hơn thực tế." : "");
  const TYPE = { household: "Hộ kinh doanh", company: "Công ty" };
  let list = null, one = {}, stale = true, busy = false, error = "", tab = "all", drag = null;

  const chipOf = ([t, c]) => `<span class="chip ${c}">${t}</span>`;
  const day = s => s.slice(0, 10).split("-").reverse().join("/"), pc = (a, b) => (b ? Math.round(a / b * 100) : 0) + "%";
  const lead = r => (r.offers || [])[0], mark = r => `<i class="pt" aria-hidden="true">${esc(r.trade_name.split(" ").slice(0, 2).map(w => w[0]).join("").toUpperCase())}</i>`;
  const why = r => { // một câu: vấn đề lớn nhất, kéo dài bao lâu
    const x = lead(r)?.reasons[0]; if (!x) return "Chưa thấy vấn đề mà dịch vụ thu tiền giải quyết được";
    return `${x.orders} ${x.text}${x.days_overdue ? `, trễ lâu nhất ${x.days_overdue} ngày` : ""}`;
  };
  const about = n => (n ? `Khoảng ${f(n)}` : "Dưới 100,000"), stuck = o => about(o.reasons[0].amount_vnd); // số tiền của đúng vấn đề đang nêu
  const total = r => (r.offers.some(o => o.reasons.length) ? about(r.offers.reduce((t, o) => t + o.stuck_vnd, 0)) : "0");

  async function load() {
    if (busy) return; busy = true; stale = false; error = "";
    const id = route()[0] === "khach" && route()[1];
    try {
      const [a, b] = await Promise.all([L.api(bridge.get(RM, "/rm/portfolio")), id ? L.api(bridge.get(RM, `/rm/merchants/${encodeURIComponent(id)}`)).catch(e => ({ error: e.message })) : null]);
      list = a; one = id ? { [id]: b } : {};
    } catch (e) { error = e.message.replace(", chưa lưu được", ""); }
    busy = false; if (S.role === "rm" && !drag) render(true); // đang kéo thẻ thì chờ thả xong mới vẽ lại
  }
  addEventListener("hashchange", () => { if (S.role === "rm") { stale = true; render(true); } });
  document.addEventListener("change", e => { if (e.target.dataset?.set === "role") { stale = true; if (e.target.value === "rm") { tab = "all"; location.hash = "#/hom-nay"; render(); } } });

  const states = r => r.status.map(k => chipOf(STATUS[k])).join(" ");
  const trend = v => (v.change_pct == null ? "Chưa có kỳ trước" : `${v.change_pct > 0 ? "Tăng" : v.change_pct < 0 ? "Giảm" : "Đi ngang"}${v.change_pct ? ` ${Math.abs(v.change_pct)}%` : ""}`);
  const tone = v => (v.change_pct == null ? "" : v.change_pct <= list.rule.down_pct ? "neg" : v.change_pct > 0 ? "pos" : "");
  const row = r => `<a class="row" href="#/khach/${r.merchant_id}">${mark(r)}<span class="t">${esc(r.trade_name)}</span><span class="a num">${f(r.revenue.last_vnd)}</span><span class="d">${r.status.includes("stuck") ? why(r) : `${r.revenue.last_orders} đơn trong 30 ngày`} · <span class="${tone(r.revenue)}">${trend(r.revenue)}</span></span><span class="e">${states(r)}</span></a>`;
  /* thẻ việc: mỗi shop chỉ có một thẻ "Cần liên hệ" (dịch vụ có lý do mạnh nhất), để không gọi một shop nhiều lần */
  const jobs = () => (list ? list.data.filter(r => r.shared) : []).flatMap(r => {
    const first = r.moment === "now" && r.offers.find(o => o.now && o.stage === "NEW");
    return r.offers.filter(o => o === first || o.stage !== "NEW").map(o => ({ r, o, lane: ["ACTIVE", "DECLINED"].includes(o.stage) ? "DONE" : o.stage }));
  });
  window.BANKTODO = () => jobs().filter(j => j.lane === "NEW").length;

  function home_() {
    const d = list, R = d.revenue, n = d.statuses, now = jobs().filter(j => j.lane === "NEW");
    const change = R.prev_vnd ? Math.round((R.last_vnd / R.prev_vnd - 1) * 100) : null;
    const tile = (k, dot, h, b, s) => `<button class="tile ${dot}" data-bk="${k}"><span>${h}</span><b class="num">${b}</b><small class="sub">${s}</small></button>`;
    const max = Math.max(...Object.values(d.by_group).map(g => g.total_vnd), 1);
    return `<div class="hi"><div><h1>Tổng quan khách hàng</h1><p class="sub">${d.shared}/${d.merchants} shop đồng ý chia sẻ${d.sample ? ` (${d.sample} shop mẫu)` : ""} · Đến hết ${day(d.cutoff_date)}</p></div></div>
      <section class="card"><div class="tiles money-tiles bkt">
        ${tile("all", "", "Doanh thu 30 ngày", vnd(R.last_vnd), `${trend({ change_pct: change })} so với 30 ngày trước`)}
        ${tile("stuck", "refund", "Đang vướng tiền", `${n.stuck} shop`, "Trễ hạn, bị giữ hoặc chưa khớp")}
        ${tile("down", "b", "Doanh thu giảm", `${n.down} shop`, `Giảm từ ${-d.rule.down_pct}% trở lên`)}
        <div class="tile c"><span>Tiền về ngân hàng khác</span><b class="num">${pc(d.elsewhere_vnd, d.inflow_vnd)}</b><small class="sub">${f(d.elsewhere_vnd)} VND</small></div>
      </div>${gap() ? `<p class="sub small bkn">${gap()}</p>` : ""}</section>
      <section class="card"><div class="rhd"><h2>Cần liên hệ</h2><a class="link" href="#/viec">Xem cả ${now.length} việc →</a></div><p class="sub small">Đơn vị: VND</p>
        ${now.length ? now.slice(0, 5).map(({ r, o }) => `<a class="row" href="#/khach/${r.merchant_id}">${mark(r)}<span class="t">${esc(r.trade_name)}</span><span class="a num">${stuck(o)}</span><span class="d">${why(r)}</span><span class="e"><span class="chip g">${NAME[o.product]}</span></span></a>`).join("") : '<p class="sub">Không có shop nào cần gọi lúc này.</p>'}</section>
      <section class="card"><h2>Tiền của shop đang về đâu</h2><p class="sub small">Từ 01/09. Đơn vị: VND</p>
        <ul class="vbs bkf">${Object.entries(d.by_group).map(([k, g]) => `<li><span>${GROUP[k]}</span><i class="trk"><i style="width:${g.total_vnd / max * 100}%"><i style="flex:${g.total_vnd - g.elsewhere_vnd};background:#00a14b"></i><i style="flex:${g.elsewhere_vnd};background:#a9b3bb"></i></i></i><b class="num">${f(g.total_vnd)}</b></li>`).join("")}</ul>
        <p class="vkey bkk"><span class="v1">Về VPBank</span><span class="v2">Về ngân hàng khác</span></p></section>`;
  }

  const pick = (o, id, c = "in") => `<select class="${c}" data-lead="${o.product}" data-m="${id}" aria-label="Tiến độ tư vấn ${NAME[o.product]}">${Object.entries(STAGE).map(([k, [t]]) => `<option value="${k}" ${k === o.stage ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  function card({ r, o, lane }) {
    const x = o.reasons[0], end = lane === "DONE";
    return `<article class="work-card" draggable="true" data-job="${r.merchant_id}/${o.product}"><a class="work-open" draggable="false" href="#/khach/${r.merchant_id}">
        ${end ? `<span class="chip ${STAGE[o.stage][1]}">${STAGE[o.stage][0]}</span>` : ""}<h3>${esc(r.trade_name)}</h3>
        <p class="small">${x && !end ? `${x.orders} ${x.text}` : WHAT[o.product]}</p>
        <div class="work-foot"><div>${x && !end ? `<span class="work-value num">${stuck(o)} VND</span>` : ""}<span class="work-meta"><span>${NAME[o.product]}</span><span>${o.updated_at ? `Cập nhật ${day(o.updated_at).slice(0, 5)}` : x?.days_overdue ? `Trễ ${x.days_overdue} ngày` : ""}</span></span></div></div></a>
      ${pick(o, r.merchant_id, "bkp")}</article>`;
  }
  function board() {
    const all = jobs(), r = list.rule;
    return `<div class="hi work-heading"><h1>Việc cần làm</h1></div>
      <div class="work-board bkb" role="region" aria-label="Bảng tư vấn" tabindex="0">${LANES.map(([k, t, i, empty]) => { const c = all.filter(j => j.lane === k);
        return `<section class="work-lane" data-stage="${k}" aria-label="${t}"><header><span class="lane-icon">${ic(i, 16)}</span><h2>${t}</h2><span class="lane-count">${c.length}</span></header>${c.map(card).join("") || `<p class="lane-empty">${empty}</p>`}</section>`; }).join("")}</div>
      <p class="sub small">Cần liên hệ: tiền vướng từ ${f(r.now_vnd)} VND hoặc từ ${r.now_ratio * 100}% tiền đã nhận (ngưỡng giả định).</p>`;
  }

  const inTab = (r, k) => (k === "all" ? r.shared : k === "none" ? !r.shared : r.shared && r.status.includes(k));
  function clients() {
    const rows = list.data.filter(r => inTab(r, tab)), off = tab === "none";
    if (!off) rows.sort((a, b) => b.revenue.last_vnd - a.revenue.last_vnd);
    const tabs = Object.entries({ all: "Tất cả", stuck: "Đang vướng tiền", down: "Doanh thu giảm", ok: "Ổn định", none: "Chưa đồng ý" });
    const step = r => { const o = r.offers.find(o => o.stage !== "NEW"); return o ? chipOf(STAGE[o.stage]) : r.moment === "now" ? "Cần liên hệ" : '<span class="sub">Chưa cần</span>'; };
    const body = !rows.length ? '<div class="empty"><p>Không có shop nào trong mục này.</p></div>'
      : off ? `<p class="note">Chủ shop chưa đồng ý chia sẻ nên không có số liệu.</p><div class="box">${rows.map(r => `<div class="line"><div><b>${esc(r.trade_name)}</b><div class="sub small">${TYPE[r.business_type]} · ${r.merchant_id}</div></div></div>`).join("")}</div>`
      : `<div class="wrap list"><table class="ordt"><thead><tr><th>Shop</th><th class="num">Doanh thu 30 ngày</th><th class="num">So với 30 ngày trước</th><th>Tình trạng</th><th class="num">Tiền cần xử lý</th><th>Tư vấn</th></tr></thead><tbody>
        ${rows.map(r => `<tr data-bkgo="${r.merchant_id}"><td><a href="#/khach/${r.merchant_id}">${esc(r.trade_name)}</a><div class="sub small">${esc(r.bank_name)}</div></td><td class="num">${f(r.revenue.last_vnd)}<div class="sub small">${r.revenue.last_orders} đơn</div></td><td class="num ${tone(r.revenue)}">${trend(r.revenue)}</td><td><div class="bkc">${states(r)}</div></td><td class="num">${total(r)}</td><td>${step(r)}</td></tr>`).join("")}</tbody></table></div>
        <div class="cards">${rows.map(row).join("")}</div>`;
    return `<div class="hi"><h1>Khách hàng</h1><span class="sub small">Đơn vị: VND</span></div>
      <section class="card"><div class="tabs" role="tablist">${tabs.map(([k, t]) => `<button role="tab" aria-selected="${tab === k}" data-bk="${k}">${t}<em>${list.data.filter(r => inTab(r, k)).length}</em></button>`).join("")}</div>${body}
        ${off ? "" : `<p class="sub small bkn">Doanh thu không gồm đơn hủy và trả lại. ${gap()}</p>`}</section>`;
  }

  /* một dòng mỗi dịch vụ; lý do đã nằm ở thẻ vấn đề chính thì không nhắc lại */
  const SENT = { SENT: "shop chưa xem", READ: "shop đã xem, chưa trả lời", INTERESTED: "shop quan tâm", DECLINED: "shop không cần" };
  const waiting = o => o.sent && ["SENT", "READ"].includes(o.sent.status);
  const sendBox = (o, id, ask) => `${o.sent ? `<p class="small"><b>Đã gửi đề xuất ${day(o.sent.sent_at)}:</b> ${SENT[o.sent.status]}</p>` : ""}${!ask || waiting(o) || ["ACTIVE", "DECLINED"].includes(o.stage) ? "" : `<div class="acts"><button class="btn sm" data-offer="${o.product}" data-m="${id}">Gửi đề xuất</button></div>`}`;
  const offer = (o, id, said, ask) => `<div class="line bko"><div><b>${NAME[o.product]}</b><div class="sub small">${WHAT[o.product]}</div>${o.reasons.filter(x => x !== said).map(x => `<p class="small">${x.orders} ${x.text}${x.amount_vnd ? `, khoảng ${f(x.amount_vnd)} VND` : ""}</p>`).join("")}<p class="sub small">${esc(o.condition)}</p>${sendBox(o, id, ask)}</div>${pick(o, id)}</div>`;
  function client(id) {
    const r = one[id], back = `<a class="link" href="#/khach">${ic("back", 18)}Khách hàng</a>`;
    if (list && !list.data.some(x => x.merchant_id === id)) return `${back}<section class="card"><h2>Không tìm thấy shop này</h2></section>`;
    if (!r) return `${back}<p class="sub">Đang lấy số liệu…</p>`;
    if (r.error) return `${back}<section class="card"><h2>Không xem được shop này</h2><p class="sub">${esc(r.error)}</p></section>`;
    const best = r.offers[0], x = best?.reasons[0], fin = r.financing, tile = (c, h, b, s) => `<div class="tile ${c}"><span>${h}</span><b class="num">${b}</b><small class="sub">${s}</small></div>`;
    const good = r.offers.filter(o => o.reasons.length || o.stage !== "NEW"), rest = r.offers.filter(o => !good.includes(o));
    return `${back}<div class="hi"><div><h1>${esc(r.trade_name)}</h1><p class="sub">${TYPE[r.business_type]} · Nhận tiền ở ${esc(r.bank_name)} · Đến hết ${day(r.cutoff_date)}</p></div><div class="bkc">${states(r)}</div></div>
      ${x ? `<section class="card ${r.status.includes("stuck") ? "bkm" : ""}"><p class="sub small">${r.status.includes("stuck") ? "Vấn đề chính" : "Vấn đề nhỏ, chưa cần gọi"}</p><h2>${why(r)}</h2><p><b>Mở lời:</b> ${x.opener}</p></section>` : `<section class="card"><h2>Chưa có vấn đề cần tư vấn</h2></section>`}
      <section class="card"><div class="tiles money-tiles bkt">
        ${tile("", "Doanh thu 30 ngày", vnd(r.revenue.last_vnd), `${trend(r.revenue)} so với 30 ngày trước`)}
        ${tile("c", "Tiền đã về từ 01/09", vnd(r.inflow_vnd), `Về ${esc(r.bank_name)} · Đang về ${f(r.in_transit_vnd)} VND`)}
        ${tile("", "Đơn đã khớp", pc(r.matched, r.orders), `${r.matched}/${r.orders} đơn`)}
        ${tile("b", "Quá hạn", r.overdue_orders ? `${about(r.overdue_vnd)}\u00a0VND` : "0 VND", `${r.overdue_orders} đơn`)}</div></section>
      <section class="card"><h2>Dịch vụ nên tư vấn</h2>${good.map(o => offer(o, id, x, !r.sample)).join("") || '<p class="sub">Chưa có dịch vụ nào có lý do rõ.</p>'}
        ${rest.length ? `<details class="bkd"><summary>Chưa nên chào lúc này (${rest.length})</summary>${rest.map(o => offer(o, id)).join("")}</details>` : ""}
        <p class="sub small bkn">Phí và thời gian tiền về của VPBank chưa có nguồn chính thức, cần kiểm tra trước khi tư vấn.</p></section>
      ${fin.consent ? `<section class="card"><h2>Xem xét vốn</h2>${kv([["Doanh thu đã xác minh", vnd(fin.verified_received_vnd)], ["Shop đồng ý đến", day(fin.expires_at)]])}<p class="sub small bkn">Chỉ để tham khảo. Ứng dụng không chấm điểm tín dụng.</p></section>` : ""}
      <p class="sub small">${r.sample ? "Shop mẫu của bản demo" : `Shop đồng ý chia sẻ đến ${day(r.shared_until)}`}.</p>`;
  }

  window.bankView = () => {
    if (stale && !busy) setTimeout(load); // tải sau khi vẽ: màn giữ số cũ thay vì nhấp nháy
    if (error) return `<section class="card"><h2>Chưa lấy được số liệu</h2><p class="sub">${esc(error)}</p><div class="acts"><button class="btn" data-bk="retry">Thử lại</button></div></section>`;
    if (!list) return '<p class="sub">Đang lấy số liệu…</p>';
    const [a, id] = route();
    return a === "viec" ? board() : a !== "khach" ? home_() : id ? client(id) : clients();
  };

  document.addEventListener("click", e => {
    const b = e.target.closest("[data-bk]"), g = e.target.closest("[data-bkgo]");
    if (b) { if (b.dataset.bk === "retry") { stale = true; error = ""; return render(true); } tab = b.dataset.bk; if (route()[0] === "khach") render(true); else location.hash = "#/khach"; }
    else if (g && !e.target.closest("a")) location.hash = "#/khach/" + g.dataset.bkgo;
  });
  async function save(id, product, stage) {
    try {
      const x = await L.api(bridge.put(RM, `/rm/merchants/${id}/leads/${product}`, { stage }));
      for (const r of [list?.data.find(r => r.merchant_id === id), one[id]]) { // cập nhật tại chỗ, khỏi tải lại cả danh sách
        const o = r?.offers?.find(o => o.product === product); if (!o) continue;
        Object.assign(o, { stage, updated_at: x.updated_at });
        r.moment = r.offers.some(o => ["CONTACTED", "INTERESTED", "PILOT"].includes(o.stage)) ? "doing" : r.offers.some(o => o.now && o.stage === "NEW") ? "now" : "watch"; // cùng quy tắc với _moment ở backend
      }
      if (busy) stale = true; // lượt tải đang dở mang số cũ về: tải lại một lần nữa
      L.toast(`${NAME[product]}: ${STAGE[stage][0].toLowerCase()}.`);
    } catch (e) { stale = true; L.toast(e.message); }
    render(true);
  }
  document.addEventListener("change", e => { const el = e.target; if (el.dataset?.lead) { el.disabled = true; save(el.dataset.m, el.dataset.lead, el.value); } });

  /* gửi đề xuất tới hộp thông báo của chủ shop; cán bộ xem và sửa lời trước khi gửi */
  function compose(id, product) {
    const o = one[id]?.offers.find(x => x.product === product), box = document.getElementById("sheet"); if (!o) return;
    box.className = "sheet";
    box.innerHTML = `<header><h2>Gửi đề xuất ${NAME[product]}</h2><button class="link" type="button" data-x>Đóng</button></header><form class="body"><p>Gửi tới chủ shop <b>${esc(one[id].trade_name)}</b>.</p>
      <p><b>${OFFER_TITLE[product]}</b></p><label>Mô tả ngắn<textarea class="in" name="m" rows="2" minlength="10" maxlength="120" required>${esc(o.draft)}</textarea></label>
      <p class="err" role="alert"></p><div class="acts"><button class="btn p">Gửi</button></div></form>`;
    const form = box.querySelector("form"), send = form.querySelector(".btn.p"), key = crypto.randomUUID();
    box.querySelector("[data-x]").onclick = () => box.close();
    form.onsubmit = async e => {
      e.preventDefault(); send.disabled = true; form.querySelector(".err").textContent = "";
      try {
        await L.api(bridge.post(RM, `/rm/merchants/${id}/offers`, { product, message: form.m.value }, key));
        box.close(); stale = true; render(true);
        L.toast("Đã gửi tới chủ shop.");
      } catch (err) { send.disabled = false; form.querySelector(".err").textContent = err.message; }
    };
    box.showModal();
  }
  document.addEventListener("click", e => { const b = e.target.closest("[data-offer]"); if (b) compose(b.dataset.m, b.dataset.offer); });

  /* kéo thẻ giữa các cột. Cột Kết thúc có hai kết quả nên phải hỏi, không tự đoán */
  function finish(id, product) {
    const box = document.getElementById("sheet"); box.className = "sheet";
    box.innerHTML = `<header><h2>Kết quả tư vấn ${NAME[product]}</h2><button class="link" data-end="">Đóng</button></header><div class="body"><p>Shop đã quyết định thế nào?</p><div class="acts"><button class="btn p" data-end="ACTIVE">Đang dùng</button><button class="btn" data-end="DECLINED">Shop từ chối</button></div></div>`;
    box.querySelectorAll("[data-end]").forEach(b => { b.onclick = () => { box.close(); if (b.dataset.end) save(id, product, b.dataset.end); }; });
    box.showModal();
  }
  const laneAt = e => drag && e.target.closest?.("[data-stage]"), clear = () => { drag = null; document.querySelectorAll(".bkb .drop-target, .bkb .dragging").forEach(x => x.classList.remove("drop-target", "dragging")); };
  document.addEventListener("dragstart", e => {
    const c = e.target.closest?.("[data-job]"); if (!c) return;
    drag = { job: c.dataset.job.split("/"), from: c.closest("[data-stage]").dataset.stage };
    e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.dataset.job); c.classList.add("dragging");
    document.querySelectorAll(".bkb [data-stage]").forEach(l => l.classList.toggle("drop-target", l.dataset.stage !== drag.from));
  });
  document.addEventListener("dragover", e => { const l = laneAt(e); if (l && l.dataset.stage !== drag.from) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; } });
  document.addEventListener("drop", e => {
    const l = laneAt(e); if (!l || l.dataset.stage === drag.from) return;
    e.preventDefault(); const [id, p] = drag.job, to = l.dataset.stage; clear();
    if (to === "DONE") finish(id, p); else save(id, p, to);
  });
  document.addEventListener("dragend", () => { if (!drag) return; clear(); render(true); });
  if (S.role === "rm") render(true);
})();
