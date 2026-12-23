/* Chủ shop nhận đề xuất dịch vụ của VPBank: chuông và danh sách xổ xuống. Nạp sau bank.js.
   Đề xuất và câu trả lời lưu ở backend; cán bộ VPBank thấy câu trả lời ở bảng tư vấn. */
"use strict";
(() => {
  const bridge = window.API_BRIDGE, L = window.LIVE;
  if (!bridge.ok || !L) return;
  const TITLE = window.OFFER_TITLE = { MerchantQR: "Nhận tiền bằng một mã QR", EcomPay: "Nhận thẻ và ví trên website", SmartPOS: "Nhận thẻ ngay tại quầy", ACCOUNT: "Nhận tiền về VPBank" };
  const POLL_MS = 30000, box = {}, known = {}; // shop → đề xuất đọc lần cuối; shop → các mã đã thấy, để chỉ báo cái mới
  const own = () => S.role === "own" && route()[0] !== "bat-dau";
  let open = false, working = false, hide;

  document.head.insertAdjacentHTML("beforeend", `<style>#demo [data-of=mock]+button{margin-left:0}
.bell{position:relative;margin-left:auto;display:grid;place-items:center;width:44px;height:44px;border:0;background:none;border-radius:10px;color:var(--ink);flex:none} #head .bell~*{margin-left:0}
.bell:hover,.bell[aria-expanded=true]{background:#eef2f5} .bell .badge{position:absolute;top:2px;right:0;margin:0;min-width:18px;padding:0 5px;line-height:18px;font-size:11px}
.npanel{position:absolute;z-index:6;width:min(360px,calc(100vw - 28px));max-height:min(460px,70vh);overflow-y:auto;background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:0 12px 36px #0f2a1f33;padding:14px 16px}
.npanel li{padding:12px 0;border-top:1px solid var(--line)} .npanel h2{font-size:15px;margin-bottom:10px} .npanel li p{font-size:14px;color:var(--sub);overflow-wrap:anywhere} .npanel li>div{display:flex;align-items:center;justify-content:space-between;margin-top:8px} .npanel li:last-child{padding-bottom:0}
.push{position:absolute;right:14px;z-index:9;width:min(360px,calc(100vw - 28px));display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 12px;align-items:center;padding:14px 16px;border:0;border-radius:18px;background:#fff;color:var(--ink);text-align:left;box-shadow:0 12px 36px #0f2a1f45;animation:push .35s cubic-bezier(.2,.9,.3,1)}
.push i{grid-row:span 2;width:40px;height:40px;border-radius:10px;background:var(--green-d);color:#fff;display:grid;place-items:center} .push span{font-size:14px;color:var(--sub)} @keyframes push{from{transform:translateY(-24px);opacity:0}} @media (prefers-reduced-motion:reduce){.push{animation:none}}</style>`);

  /* ---------- bản demo: thông báo giả lập, chỉ nằm trong trình duyệt, không gửi lên backend ---------- */
  const MOCK = [["MerchantQR", "MerchantQR nhận cả chuyển khoản và thẻ."], ["EcomPay", "Cổng EcomPay dành cho website bán hàng."], ["SmartPOS", "SmartPOS nhận cả thẻ và mã QR."]];
  const mocks = () => (S.mockOffers ||= {})[S.shop] ||= []; // nằm trong S nên Đặt lại demo là hết
  const all = () => [...mocks(), ...(box[S.shop]?.data || [])], unread = () => all().filter(o => o.status === "SENT").length;
  function mock() {
    const list = mocks(), [product, message] = MOCK[list.length % MOCK.length];
    const o = { offer_id: `MOCK-${list.length}`, product, message, status: "SENT", sent_at: new Date(Date.now() + 7 * 3600e3).toISOString() };
    list.unshift(o); toggle(false); banner(o);
  }

  /* ---------- màn hình ---------- */
  const below = () => document.getElementById("head").getBoundingClientRect().bottom + scrollY;
  function banner(o) { // kiểu thông báo điện thoại, bấm vào thì mở danh sách
    document.querySelector(".push")?.remove(); clearTimeout(hide);
    document.body.insertAdjacentHTML("beforeend", `<button class="push" type="button" role="alert" style="top:${below() + 10}px"><i>${ic("bell", 22)}</i><b>${TITLE[o.product]}</b><span>${esc(o.message)}</span></button>`);
    const el = document.querySelector(".push"); el.onclick = e => { e.stopPropagation(); toggle(true); };
    hide = setTimeout(() => el.remove(), 8000);
  }
  const item = o => `<li><b>${TITLE[o.product]}</b><p>${esc(o.message)}</p><div><span class="sub small">VPBank · ${o.sent_at.slice(11, 16)}, ${o.sent_at.slice(8, 10)}/${o.sent_at.slice(5, 7)}</span>${o.status === "INTERESTED" ? '<span class="chip g">Đã quan tâm</span>'
    : o.status === "DECLINED" ? "" : `<button class="btn sm p" data-of="INTERESTED" data-id="${o.offer_id}" ${working ? "disabled" : ""}>Quan tâm</button>`}</div></li>`;
  function panel() {
    document.querySelector(".npanel")?.remove();
    const bell = document.querySelector(".bell"); if (!bell || !open) return;
    document.body.insertAdjacentHTML("beforeend", `<section class="npanel" id="npanel" aria-label="Thông báo"><h2>Thông báo</h2>${all().length ? `<ul>${all().map(item).join("")}</ul>` : '<p class="sub">Chưa có thông báo.</p>'}</section>`);
    const el = document.querySelector(".npanel"), r = bell.getBoundingClientRect(), w = document.documentElement.clientWidth;
    el.style.top = `${r.bottom + scrollY + 6}px`; el.style.left = `${Math.max(14, Math.min(r.right - el.offsetWidth, w - el.offsetWidth - 14))}px`;
  }
  const frame0 = frame;
  window.frame = () => {
    frame0();
    if (own()) {
      const n = unread();
      document.querySelector("#demo [data-do=reset]").insertAdjacentHTML("beforebegin", '<button type="button" data-of="mock">Giả lập thông báo</button>');
      document.querySelector("#head .who").insertAdjacentHTML("beforebegin", `<button class="bell" type="button" data-of="bell" aria-expanded="${open}" aria-controls="npanel" aria-label="Thông báo${n ? `, ${n} chưa đọc` : ""}">${ic("bell", 22)}${n ? `<span class="badge" aria-hidden="true">${n}</span>` : ""}</button>`);
    } else { open = false; document.querySelector(".push")?.remove(); }
    panel();
  };
  function toggle(on) {
    open = on;
    if (on) {
      document.querySelector(".push")?.remove();
      mocks().forEach(o => { if (o.status === "SENT") o.status = "READ"; });
      if (box[S.shop]?.unread) seen(S.shop);
    }
    frame();
  }
  async function seen(shop) { try { box[shop] = await L.api(bridge.post(L.uid("own", shop), "/offers/read")); if (shop === S.shop) frame(); } catch { /* lần mở sau đánh dấu lại */ } }

  async function load() {
    const shop = S.shop; if (!own() || !S.profile) return;
    const b = await L.api(bridge.get(L.uid("own", shop), "/offers")), same = JSON.stringify(b) === JSON.stringify(box[shop]);
    const fresh = known[shop] && b.data.find(o => o.status === "SENT" && !known[shop].has(o.offer_id));
    known[shop] = new Set(b.data.map(o => o.offer_id)); box[shop] = b;
    if (shop !== S.shop || !own() || same) return;
    frame(); if (open) seen(shop); else if (fresh) banner(fresh);
  }
  const quiet = () => load().catch(() => {}); // lượt sau đọc lại

  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-of]"), k = b?.dataset.of;
    if (!b) { if (open && !e.target.closest(".npanel")) toggle(false); return; }
    if (k === "mock") return mock();
    if (k === "bell") return toggle(!open);
    const id = b.dataset.id, m = mocks().find(o => o.offer_id === id); if (working) return;
    let say = "Đã báo VPBank. Cán bộ sẽ liên hệ bạn.";
    if (m) m.status = k;
    else {
      working = true; panel();
      try { await L.api(bridge.post(L.uid("own"), `/offers/${id}/answer`, { answer: k })); } catch (x) { say = x.message; }
      working = false; await quiet();
    }
    frame(); L.toast(say);
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && open) { toggle(false); document.querySelector(".bell")?.focus(); } });
  addEventListener("resize", panel);
  addEventListener("hashchange", () => { if (open) toggle(false); });
  const setShop0 = setShop;
  window.setShop = v => { open = false; setShop0(v); quiet(); };
  document.addEventListener("change", e => { if (e.target.dataset?.set === "role") quiet(); });
  addEventListener("focus", quiet);
  setInterval(() => { if (!document.hidden) quiet(); }, POLL_MS);
  Promise.resolve(L.ready).then(quiet);
})();
