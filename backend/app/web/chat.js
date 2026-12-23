/* Khung hỏi đáp về đơn hàng. Nạp sau app.js, dùng biến S và route() của app.js, gọi API qua window.API_BRIDGE.
   Chỉ hiển thị: câu trả lời, kiểm tra số liệu và hạn mức đều do backend quyết định. */
"use strict";
(() => {
  const USERS = { "MCH-018": "u-018-", "MCH-011": "u-011-", "MCH-015": "u-015-" }, ROLE = { own: "owner", acc: "acct" };
  const ASK_SHOP = ["Việc gì cần làm trước?", "Đối tác nào chưa chuyển nhiều nhất?", "Tiền nào sắp về?", "Đơn nào quá hạn lâu nhất?", "Việc nào đang chờ duyệt?", "Kênh nào tốn phí nhất?", "Có nên đổi cổng thanh toán không?"];
  /* Câu gợi ý theo tình trạng của đơn. */
  function askOrder(id) {
    const o = byId(id), v = o ? openAmt(o) : 0, p = o && o.p && !["Tiền mặt", "Chuyển khoản"].includes(o.p) ? o.p : "";
    const first = !o ? ["Đơn này có vấn đề gì?"] : o.state === "ok" ? ["Đơn này đã nhận đủ tiền chưa?"] : o.state === "wait" ? ["Khi nào tiền về?", "Nếu quá hạn thì làm gì?"]
      : v > 0 ? ["Vì sao thiếu tiền?", ...(o.age > 0 ? ["Đơn này trễ bao nhiêu ngày?"] : [])] : v < 0 ? ["Vì sao thừa tiền?", "Cần hoàn khách bao nhiêu?"] : ["Vì sao cần xử lý đơn này?"];
    return [first[0], "Cần xem chứng từ nào?", ...(o && o.state === "issue" ? ["Nên làm gì tiếp?"] : []), ...first.slice(1), "Số tiền phải về tính thế nào?", ...(o && o.state === "issue" ? ["Đơn này đã xử lý tới đâu?"] : []), ...(p ? [`${p} chưa chuyển cho shop bao nhiêu?`, `Phí và hạn trả tiền của ${p}?`] : [])];
  }
  /* Ba câu chưa hỏi; câu trả lời vừa nhắc tới đơn nào thì mời hỏi tiếp đơn đó. */
  function suggest(t, o) {
    const asked = new Set(t.items.filter(m => m.q).map(m => m.q)), last = t.items.at(-1);
    const named = !o && last && last.a ? [...new Set(last.a.match(/ORD-\d{5}/g) || [])].filter(mine).slice(0, 1).map(x => `Giải thích đơn ${x}`) : [];
    return [...named, ...(o ? askOrder(o) : ASK_SHOP)].filter(q => !asked.has(q)).slice(0, 3);
  }
  const bridge = window.API_BRIDGE, threads = {};
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const el = (tag, cls, html) => { const e = document.createElement(tag); e.className = cls || ""; if (html !== undefined) e.innerHTML = html; return e; };
  const user = () => (USERS[S.shop] && ROLE[S.role] ? USERS[S.shop] + ROLE[S.role] : null);
  const pageOrder = () => { const [a, b] = route(); return a === "don" && bridge.findings[b]?.merchant_id === S.shop ? b : null; };

  /* Hình trợ lý: đầu robot, để không lẫn với bong bóng của nút Góp ý. */
  const BOT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 7V4.4"/><circle cx="12" cy="3.1" r="1.3" fill="currentColor" stroke="none"/><rect x="4.5" y="7" width="15" height="12.5" rx="3.6"/><path d="M2 12v3M22 12v3"/><circle cx="9" cy="12.3" r="1.45" fill="currentColor" stroke="none"/><circle cx="15" cy="12.3" r="1.45" fill="currentColor" stroke="none"/><path d="M9.6 16.1h4.8"/></svg>';
  const UP = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>';
  const PEN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-6"/><path d="M18.4 3.6a1.8 1.8 0 0 1 2.5 2.5L13 14l-3.4.9.9-3.4z"/></svg>';

  const css = el("style");
  css.textContent = `
.cb{display:flex;align-items:center;gap:6px;height:42px;margin-left:auto;padding:0 14px;border:0;border-radius:26px;background:linear-gradient(90deg,#1b6aa0,var(--green-d));color:#fff;font:inherit;font-size:15px;font-weight:600;white-space:nowrap;box-shadow:0 6px 18px rgba(20,60,50,.28)}
.cb:hover{filter:brightness(.92)} .cb svg{width:28px;height:28px} .cb[hidden]{display:none} body .fb:not(.low){display:none} .head .cb:not([hidden])+.who{margin-left:0}
.cp{position:fixed;right:24px;bottom:24px;z-index:6;width:min(420px,calc(100vw - 48px));height:min(680px,calc(100vh - 48px));display:flex;flex-direction:column;background:#f5f7f8;border-radius:20px;box-shadow:0 20px 60px rgba(20,28,36,.32);overflow:hidden}
.cp header{display:flex;align-items:center;gap:10px;padding:12px 10px 12px 16px;color:#fff;background:linear-gradient(90deg,#1b6aa0,var(--green-d))}
.cp-id{flex:1;min-width:0} .cp-id h2{font-size:16px;line-height:1.35} .cp-id span{display:block;font-size:13px;opacity:.92}
.cp-av{flex:none;display:grid;place-items:center;width:30px;height:30px;border-radius:50%;background:linear-gradient(135deg,#1b6aa0,var(--green-d));color:#fff} .cp-av svg{width:19px;height:19px}
.cp header .cp-av{width:40px;height:40px;background:#fff;color:var(--green-d)} .cp header .cp-av svg{width:26px;height:26px}
.cp header button{display:grid;place-items:center;width:40px;height:40px;border:0;background:none;border-radius:50%;color:#fff;font-size:16px} .cp header button svg{width:20px;height:20px} .cp header button:hover{background:rgba(255,255,255,.18)}
.cp :focus-visible{outline:2px solid #1b6aa0;outline-offset:2px} .cp header :focus-visible{outline-color:#fff}
.cp-log{flex:1;overflow-y:auto;padding:16px 14px;display:flex;flex-direction:column;gap:14px;overscroll-behavior:contain}
.cp-q{align-self:flex-end;max-width:80%;background:var(--green-d);color:#fff;border-radius:18px 18px 4px 18px;padding:9px 15px;overflow-wrap:anywhere}
.cp-r{display:flex;align-items:flex-start;gap:8px;max-width:94%} .cp-r>div:last-child{min-width:0}
.cp-a,.cp-wait,.cp-off{background:#fff;border-radius:4px 18px 18px 18px;padding:11px 15px;box-shadow:0 1px 3px rgba(25,35,45,.1)}
.cp-a{display:grid;gap:8px;overflow-wrap:anywhere} .cp-a ul{display:grid;gap:6px;padding-left:18px;list-style:disc} .cp-a a{color:var(--green-d);font-weight:600} .cp-a strong{font-weight:700;color:#11202b} .cp-a .m,.cp-a .m strong{font-weight:700;color:#11202b;white-space:nowrap} .cp-a .m.neg,.cp-a .m.neg strong{color:#b3261e} .cp-a .m.pos,.cp-a .m.pos strong{color:var(--green-d)} .cp-a .m.wait,.cp-a .m.wait strong{color:#8a5a00}
.cp-n{font-size:13px;color:var(--sub);border-top:1px solid var(--line);padding-top:7px}
.cp-off{display:grid;gap:8px;justify-items:start;background:#e8ecef;color:#4d555d}
.cp-wait{display:flex;align-items:center;gap:5px;min-height:44px} .cp-wait i{width:8px;height:8px;border-radius:50%;background:var(--green-d);animation:cpd 1.2s ease-in-out infinite} .cp-wait i:nth-child(2){animation-delay:.16s} .cp-wait i:nth-child(3){animation-delay:.32s} .cp-wait span{margin-left:7px;font-size:14px;color:var(--sub)}
@keyframes cpd{0%,60%,100%{opacity:.3;transform:none}30%{opacity:1;transform:translateY(-4px)}}
.cp-live .cp-a>p:last-child::after,.cp-live .cp-a>ul:last-child>li:last-child::after{content:"";display:inline-block;width:8px;height:16px;margin-left:3px;border-radius:2px;vertical-align:-2px;background:var(--green-d);animation:cpc 1s steps(2) infinite}
@keyframes cpc{50%{opacity:0}}
.cp-s{display:flex;flex-wrap:wrap;gap:8px;padding-left:38px} .cp-s .pill{border-color:#9fcdb3;color:var(--green-d);font-weight:500;text-align:left} .cp-s .pill:hover{background:var(--green-l)}
.cp form{display:flex;gap:6px;align-items:flex-end;margin:4px 12px 0;padding:4px 4px 4px 6px;background:#fff;border:1px solid #cdd3d9;border-radius:26px} .cp form:focus-within{border-color:var(--green-d);box-shadow:0 0 0 3px var(--green-l)}
.cp textarea{flex:1;min-width:0;resize:none;border:0;outline:0!important;background:none;padding:9px 10px;min-height:42px;max-height:120px;line-height:1.5}
.cp-go{flex:none;display:grid;place-items:center;width:42px;height:42px;border:0;border-radius:50%;background:var(--green-d);color:#fff} .cp-go svg{width:20px;height:20px} .cp-go:hover{background:#00632c} .cp-go:disabled{background:#c3cbd1;cursor:default}
.cp-task{display:grid;gap:4px;border:1px solid #b9dcc6;background:#f3faf5;border-radius:12px;padding:10px 12px;font-size:14px} .cp-task span{color:var(--sub);font-size:13px} .cp-task .btn{justify-self:start;margin-top:4px}
.cp-rv{border:0;background:none;padding:8px 0;font:inherit;font-size:13px;color:var(--green-d);text-align:left;justify-self:start;text-decoration:underline;text-underline-offset:3px}
.cp-say{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.cp-f{padding:7px 18px 10px;font-size:13px;color:var(--sub);display:flex;justify-content:space-between;gap:10px}
@media (max-width:860px){.cb{height:44px;padding:0 10px;font-size:14px}.cb svg{width:20px}.head .shop{min-width:0}.head .shop b{overflow-wrap:anywhere} .cp{inset:0 0 auto;width:auto;height:var(--vvh,100dvh);border-radius:0}}
@media (prefers-reduced-motion:reduce){.cp-wait i,.cp-live .cp-a *::after{animation:none!important}}`;
  document.head.appendChild(css);

  const btn = el("button", "cb", BOT + "<span>Trợ lý AI</span>"), box = el("section", "cp");
  btn.type = "button";
  btn.title = "Hỏi trợ lý AI";
  btn.setAttribute("aria-label", "Hỏi trợ lý AI");
  box.hidden = true;
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-labelledby", "cp-t");
  box.innerHTML = `<header><div class="cp-av">${BOT}</div><div class="cp-id"><h2 id="cp-t">Trợ lý AI</h2><span>AI trả lời từ số liệu của shop</span></div><button type="button" data-c="new" aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">${PEN}</button><button type="button" data-c="close" aria-label="Đóng">✕</button></header>
    <div class="cp-log"></div><p class="cp-say" role="status"></p>
    <form><textarea rows="1" maxlength="500" aria-label="Câu hỏi" placeholder="Hỏi về đơn hàng, tiền về, phí"></textarea><button class="cp-go" type="submit" aria-label="Gửi" disabled>${UP}</button></form>
    <div class="cp-f"><span data-c="ctx"></span><span data-c="left"></span></div>`;
  document.body.append(box);
  const log = box.querySelector(".cp-log"), ta = box.querySelector("textarea"), send = box.querySelector(".cp-go"), part = k => box.querySelector(`[data-c=${k}]`);

  /* Bàn phím điện thoại thu nhỏ phần nhìn thấy: khung chat theo đúng phần đó, nếu không nút Đóng trôi khỏi màn hình. */
  const fit = () => { const v = window.visualViewport; if (v) { box.style.setProperty("--vvh", `${v.height}px`); if (innerWidth <= 860) box.style.top = `${v.offsetTop}px`; else box.style.top = ""; } };
  window.visualViewport?.addEventListener("resize", fit); window.visualViewport?.addEventListener("scroll", fit); fit();

  /* Mỗi người dùng (shop + vai trò) một cuộc trò chuyện riêng. */
  const thread = () => (threads[user()] ||= { id: null, items: [], busy: false, usage: null });

  // Cách viết số tiền theo các màn hình khác: 418,460 VND.
  const money = s => s.replace(/(\d{1,3}(?:\.\d{3})+|\d+)\s?₫/g, (_, n) => n.replace(/\./g, ",") + " VND");
  const mine = o => bridge.findings[o]?.merchant_id === S.shop;

  /* Màu theo ý nghĩa, do code tô: đỏ là thiếu hoặc trễ, xanh là đã về, vàng nâu là đang về. Không rõ thì chỉ in đậm. */
  const TONE = [["neg", /thiếu|nợ|đòi|chưa (?:nộp|trả|chuyển|về|thu)|bị trừ/gi], ["pos", /đã (?:về|nhận|thu|trả|chuyển|nộp)|thu đủ|trả đủ|không thiếu/gi], ["wait", /đang về|sắp về|dự kiến/gi]];
  function tone(before) {
    const clause = before.replace(/<[^>]*>/g, "").split(/[.;:!?]\s|,\s|\s(?:nhưng|còn lại)\s/).pop();
    let best = "", at = -1;
    for (const [k, rx] of TONE) for (const m of clause.matchAll(rx)) if (m.index > at) { at = m.index; best = k; }
    return best;
  }
  const paintMoney = h => h.replace(/(?:<strong>)?\d[\d,]* VND(?:<\/strong>)?/g, (m, i) => `<span class="m ${tone(h.slice(0, i))}">${m}</span>`)
    .replace(/((?:trễ|quá hạn)\s+(?:<strong>)?)(\d+ ngày)/gi, '$1<span class="m neg">$2</span>');

  function answer(text) {
    const line = s => paintMoney(esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/ORD-\d{5}/g, o => (mine(o) ? `<a href="#/don/${o}">${o}</a>` : o)));
    let out = "", list = false;
    for (const raw of text.split("\n").map(s => s.trim()).filter(s => s && s !== "-")) {
      const item = /^[-•*] /.test(raw);
      if (item !== list) { out += item ? "<ul>" : "</ul>"; list = item; }
      out += item ? `<li>${line(raw.slice(2))}</li>` : `<p>${line(raw)}</p>`;
    }
    return out + (list ? "</ul>" : "");
  }
  const day = iso => `${iso.slice(11, 16)} ngày ${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

  const hello = o => `<div class="cp-a"><p>Chào ${esc(WHO[S.role].name)}, tôi là trợ lý AI của ${esc(D.shops[S.shop].name)}.</p><p>${o ? `Bạn đang xem đơn ${o}. Bạn muốn biết gì về đơn này?` : "Tôi tìm đơn thiếu tiền, giải thích lý do và chuẩn bị việc để bạn duyệt."}</p></div>`;
  const view = (m, i) => (m.q ? `<div class="cp-q">${esc(m.q)}</div>` : bot(reply(m, i), m.live));
  const bot = (html, live) => `<div class="cp-r${live ? " cp-live" : ""}"><div class="cp-av">${BOT}</div>${html}</div>`;

  function reply(m, i) {
    if (m.live) return m.n ? `<div class="cp-a">${answer(m.a.slice(0, m.n))}</div>` : `<div class="cp-wait"><i></i><i></i><i></i><span>${esc(m.step)}</span></div>`;
    if (m.limit) return `<div class="cp-off"><b>Hết lượt hỏi hôm nay</b><span>Mở lại lúc ${day(m.limit)}.</span><button class="btn sm" type="button" data-sales>Liên hệ kinh doanh</button></div>`;
    if (m.off) return `<div class="cp-off"><b>AI tạm ngừng</b><span>${esc(m.off)}</span><button class="btn sm" type="button" data-retry="${i}">Thử lại</button></div>`;
    return `<div class="cp-a">${answer(m.a)}${(m.tasks || []).map((t, j) => task(t, i, j)).join("")}${m.turn ? window.rateBar("chat", m.turn) : ""}${m.src.length ? `<span class="cp-n">Nguồn: ${esc(m.src.join(", ").toLowerCase())}</span>` : ""}</div>`;
  }

  /* Việc AI chuẩn bị theo đề xuất của rule. Chưa lưu gì: người dùng bấm "Gửi đi duyệt" thì mới lưu, và vẫn phải duyệt như mọi yêu cầu. */
  const task = (t, i, j) => `<div class="cp-task"><b>${esc(t.label)}</b><span>${t.order_id}, ${t.amount_vnd.toLocaleString("en-US")} VND${t.partner ? `, ${esc(t.partner)}` : ""}. ${t.step ? `Việc ${esc(t.step)}.` : `Cần ${t.approvals_needed} người duyệt.`}</span>${t.step
    ? `<button class="btn sm" type="button" data-open="${i}.${j}">Mở việc</button>` : t.done
    ? `<span>Đã gửi, đang chờ duyệt.</span><button class="btn sm" type="button" data-open="${i}.${j}">Mở để duyệt</button>` : `<button class="btn sm p" type="button" data-task="${i}.${j}">Gửi đi duyệt</button>`}</div>`;
  /* Mở đúng thẻ việc. Đóng khung chat vì khung che cột việc; cuộc trò chuyện vẫn giữ nguyên. */
  function openTask(key) {
    const [i, j] = key.split("."), t = thread().items[i].tasks[j];
    const a = Object.values(S.acts).find(x => x.oid === t.order_id && (t.action_id ? x.aid === t.action_id : x.type === t.action_type));
    const to = `#/don/${t.order_id}${a ? `/${a.id}` : ""}`;
    close();
    if (location.hash === to) render(); else location.hash = to; // đang ở đúng trang thì đổi hash không vẽ lại
  }
  async function create(key, b) {
    const [i, j] = key.split("."), t = thread().items[i].tasks[j], u = user();
    b.disabled = true;
    const a = Object.values(S.acts).find(x => x.oid === t.order_id && x.type === t.action_type);
    const r = await bridge.post(u, `/findings/${t.order_id}/draft`, { action_type: t.action_type, rule_text: (a && a.msg) || "" }).catch(() => null);
    const had = r && r.data.code === "duplicate_action";
    if (!r || (!r.ok && !had)) { b.disabled = false; return toast((r && r.data.detail) || "Chưa tạo được việc. Thử lại sau."); }
    t.done = true;
    await window.LIVE?.after(had ? "Việc này đã có trong danh sách." : "Đã gửi đi duyệt. Duyệt ở Đơn hàng, tab Chờ duyệt.");
    draw(); // tải xong danh sách việc rồi mới hiện nút mở việc
  }

  function draw() {
    const u = user(), hide = !u || route()[0] === "bat-dau" || !bridge.ok;
    const account = document.querySelector("#head .who");
    if (account && !btn.isConnected) account.before(btn);
    btn.hidden = hide || !box.hidden;
    if (hide) { box.hidden = true; return; }
    if (box.hidden) return;
    const t = thread(), o = pageOrder();
    log.innerHTML = bot(hello(t.items.length ? t.from : o)) + t.items.map(view).join("")
      + (t.busy ? "" : `<div class="cp-s">${suggest(t, o).map(q => `<button class="pill" type="button" data-ask-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>`);
    part("ctx").textContent = o ? `Đang xem ${o}` : "Cả shop";
    part("left").textContent = t.usage ? `Còn ${t.usage.remaining}/${t.usage.limit} lượt hôm nay` : "";
    lock();
    const last = [...log.querySelectorAll(".cp-q")].pop(); // đọc từ đầu câu trả lời, không phải từ cuối
    log.scrollTop = last ? last.offsetTop - log.offsetTop - 12 : 0;
  }
  const lock = () => { send.disabled = thread().busy || ta.value.trim().length < 2; };

  /* Gọi API và đọc từng sự kiện. Trả về như bridge.post: {ok, data}. */
  async function stream(u, path, body, on) {
    const go = async () => fetch("/api/v1" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream", Authorization: "Bearer " + (await bridge.token(u)) },
      body: JSON.stringify(body),
    });
    let r = await go();
    if (r.status === 401) { await bridge.get(u, "/questions"); r = await go(); } // phiên hết hạn: bridge.get đăng nhập lại
    if (!(r.headers.get("content-type") || "").startsWith("text/event-stream")) return { ok: r.ok, data: await r.json() };
    const reader = r.body.getReader(), dec = new TextDecoder();
    for (let buf = ""; ;) {
      const { done, value } = await reader.read();
      if (done) throw new Error("đứt kết nối");
      buf += dec.decode(value, { stream: true });
      for (let i; (i = buf.indexOf("\n\n")) >= 0; buf = buf.slice(i + 2)) {
        const [, event, data] = buf.slice(0, i).match(/^event: (.*)\ndata: (.*)$/), d = JSON.parse(data);
        if (event === "done" || event === "error") return { ok: event === "done", data: d };
        on(event, d);
      }
    }
  }

  /* Câu mới nối tiếp thì gõ tiếp; câu bị viết lại thì lùi về chỗ còn giống nhau. */
  function show(live, text) {
    text = money(text);
    let i = 0;
    while (i < live.n && i < text.length && live.a[i] === text[i]) i++;
    live.a = text;
    live.n = i;
  }
  function paint(t, live) {
    const r = !box.hidden && thread() === t && log.querySelector(".cp-live");
    if (!r) return;
    const q = [...log.querySelectorAll(".cp-q")].pop(), top = q.offsetTop - log.offsetTop - 12;
    const follow = log.scrollTop < top && log.scrollHeight - log.clientHeight - log.scrollTop < 40;
    r.lastElementChild.outerHTML = reply(live);
    if (follow) log.scrollTop = top; // cuộn theo chữ tới khi câu hỏi chạm mép trên
  }
  /* Gõ chữ ra đều tay: còn nhiều chữ thì gõ nhanh hơn. */
  function type(t, live) {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let end = null;
    const id = setInterval(() => {
      const left = live.a.length - live.n;
      if (left > 0) live.n += still ? left : Math.min(left, Math.max(2, Math.ceil(left / 30)));
      if (left > 0 || live.was > live.n) paint(t, live);
      live.was = live.n;
      if (end && live.n >= live.a.length) end();
    }, 24);
    return { finish: () => new Promise(r => { end = r; }), stop: () => clearInterval(id) };
  }

  async function ask(q, order) {
    const u = user(), t = thread();
    q = q.trim();
    if (q.length < 2 || t.busy) return;
    t.busy = true;
    if (!t.items.length) t.from = order;
    const live = { live: true, step: "Đang đọc câu hỏi", a: "", n: 0 };
    t.items.push({ q }, live);
    draw();
    const typing = type(t, live);
    let m;
    try {
      if (S.aiDown) throw new Error("demo");
      const path = order ? `/findings/${order}/questions` : "/questions";
      const r = await stream(u, path, { question: q, ...(t.id ? { conversation_id: t.id } : {}) }, (event, d) => {
        if (event === "status") { live.step = d.label; paint(t, live); }
        else if (event === "text") show(live, d.text);
      }), d = r.data;
      if (d.usage) t.usage = d.usage;
      if (r.ok) { t.id = d.conversation_id; show(live, d.answer); await typing.finish(); m = { a: live.a, src: d.looked_up, turn: d.turn_id, tasks: d.tasks }; }
      else if (d.code === "daily_limit") m = { limit: d.usage.resets_at };
      else m = { off: d.detail || "Chưa gọi được AI.", q0: q, o0: order };
    } catch {
      m = { off: "Chưa gọi được AI. Số liệu đối soát không bị ảnh hưởng.", q0: q, o0: order };
    }
    typing.stop();
    t.items[t.items.length - 1] = m;
    if (thread() === t) box.querySelector(".cp-say").textContent = m.a || m.off || "Hết lượt hỏi hôm nay"; // trình đọc màn hình đọc một lần, không đọc theo từng chữ đang gõ
    t.busy = false;
    draw();
  }

  async function open() {
    box.hidden = false;
    draw();
    if (innerWidth > 860) ta.focus(); else box.querySelector("[data-c=close]").focus({ preventScroll: true }); // điện thoại: đừng bật bàn phím che lời chào
    const u = user(), t = thread();
    if (t.usage) return;
    try {
      const r = await bridge.get(u, "/questions");
      if (r.ok) { t.usage = r.data.usage; draw(); }
    } catch { /* chỉ thiếu dòng "còn bao nhiêu lượt" */ }
  }
  /* Hết lượt: gửi lời nhắn cho đội qua đường góp ý đã có. Không hỏi số điện thoại hay email. */
  function sales() {
    window.ask("Liên hệ kinh doanh", `<p class="sub">Shop ${esc(D.shops[S.shop].name)} đã dùng hết lượt hỏi AI hôm nay.</p>
      <label>Nội dung<textarea class="in" name="m" maxlength="1500">Shop cần thêm lượt hỏi AI.</textarea></label>`, "Gửi", d => {
      const m = d.get("m").trim();
      if (m.length < 3) return "Nhập nội dung.";
      fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ screen: "lien-he", shop: S.shop, role: S.role, order: null, name: "", message: `Liên hệ kinh doanh: ${m}` }) })
        .then(r => toast(r.ok ? "Đã gửi yêu cầu." : "Chưa gửi được. Thử lại sau."), () => toast("Chưa gửi được. Thử lại sau."));
    });
  }
  function close() { box.hidden = true; draw(); btn.focus(); }

  btn.addEventListener("click", open);
  box.addEventListener("click", e => {
    e.stopPropagation(); // app.js nghe click trên toàn trang
    const b = e.target.closest("button, a");
    if (!b) return;
    if (b.dataset.c === "close") close();
    else if (b.dataset.c === "new") { if (!thread().busy) { Object.assign(thread(), { id: null, items: [] }); draw(); ta.focus(); } }
    else if ("sales" in b.dataset) sales();
    else if (b.dataset.task) create(b.dataset.task, b);
    else if (b.dataset.open) openTask(b.dataset.open);
    else if (b.dataset.rt) window.RATE(b, draw);
    else if (b.dataset.askQ) ask(b.dataset.askQ, pageOrder());
    else if (b.dataset.retry) { const t = thread(), m = t.items[+b.dataset.retry]; t.items.splice(+b.dataset.retry - 1, 2); ask(m.q0, m.o0); }
    else if (b.tagName === "A" && innerWidth <= 860) close();
  });
  box.querySelector("form").addEventListener("submit", e => {
    e.preventDefault();
    e.stopPropagation();
    if (thread().busy) return;
    const q = ta.value;
    ta.value = "";
    ta.style.height = "";
    ask(q, pageOrder());
  });
  box.addEventListener("keydown", e => {
    if (e.key === "Escape") close();
    else if (e.target === ta && e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); box.querySelector("form").requestSubmit(); }
  });
  ta.addEventListener("input", () => { lock(); ta.style.height = ""; ta.style.height = Math.min(ta.scrollHeight + 2, 120) + "px"; });
  /* app.js vẽ lại #head mỗi lần đổi trang, shop hoặc vai trò. */
  new MutationObserver(draw).observe(document.getElementById("head"), { childList: true });
  render(true);
  draw();
})();
