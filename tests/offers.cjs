/* VPBank staff sends a service offer -> owner sees the bell and answers -> the advice board follows.
   Needs the server at OWNER_PORT with the official data (disposable demo: it resets the shop). SHOTS=folder saves screenshots. */
const assert = require("assert"), { chromium } = require("playwright-core");
const base = `http://127.0.0.1:${process.env.OWNER_PORT || 8000}`, SHOTS = process.env.SHOTS;
(async () => {
  const b = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  for (const width of [1366, 390]) {
    const p = await b.newPage({ viewport: { width, height: 850 } }), errors = [];
    p.setDefaultTimeout(15000); p.on("pageerror", e => errors.push(e.message));
    const text = s => p.locator("#main").filter({ hasText: s }).waitFor(), pane = s => p.locator('.npanel').filter({ hasText: s }).waitFor(), role = r => p.selectOption("[data-set=role]", r), go = h => p.evaluate(h => { location.hash = h; }, h);
    const fits = async () => assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "page is wider than the screen");
    const shot = async n => { if (SHOTS) { await p.waitForTimeout(400); await p.screenshot({ path: `${SHOTS}/${n}-${width}.png` }); } };
    await p.goto(`${base}/#/bat-dau`);
    await p.fill("#companyName", "Organic Góc Bếp"); await p.fill("#fullName", "Chủ shop demo"); await p.fill("#phone", "0912345678"); await p.check("#consent"); await p.click("#submit");
    await p.waitForFunction(() => window.LIVE && window.OFFER_TITLE); await p.evaluate(() => LIVE.ready);
    await p.evaluate(async () => { await API_BRIDGE.post("u-018-acct", "/demo/reset"); await API_BRIDGE.post("u-018-owner", "/consent", { purpose: "RM_VIEW" }); });
    await p.locator("[data-do=skip]").first().click(); await p.waitForFunction(() => location.hash === "#/hom-nay");
    await p.click(".bell"); await pane("Chưa có thông báo"); await fits(); await p.keyboard.press("Escape"); await p.waitForSelector(".npanel", { state: "detached" });
    // demo button: banners without the backend, answered in place
    for (const n of [1, 2]) { await p.click("[data-of=mock]"); await p.waitForFunction(n => document.querySelector(".bell .badge")?.textContent === String(n), n); }
    await fits(); await shot("mock-banner"); await p.click(".push"); await pane("Nhận thẻ và ví trên website"); assert.equal(await p.locator(".npanel li").count(), 2); assert.equal(await p.locator(".bell .badge").count(), 0);
    await p.locator("[data-of=INTERESTED]").first().click(); await pane("Đã quan tâm"); await fits(); await shot("mock-hop-thu"); await p.click("#demo", { position: { x: 16, y: 16 } }); await p.waitForSelector(".npanel", { state: "detached" });
    await p.evaluate(() => { S.mockOffers = {}; }); await go("#/hom-nay");

    await role("rm"); await go("#/khach/MCH-018"); await text("Dịch vụ nên tư vấn");
    assert.equal(await p.locator(".bell").count(), 0, "no bell for bank staff");
    await p.click("[data-offer=MerchantQR]"); await shot("vpb-gui"); await p.click("#sheet .btn.p");
    await text("shop chưa xem"); assert.equal(await p.locator("[data-offer=MerchantQR]").count(), 0, "one open offer per service"); await fits(); await shot("vpb-da-gui");

    await role("own"); await go("#/hom-nay"); await p.waitForSelector(".bell .badge"); await fits(); await shot("shop-chuong");
    await p.click(".bell"); await pane("Nhận tiền bằng một mã QR"); await p.waitForSelector(".bell .badge", { state: "detached" }); await fits(); await shot("shop-thong-bao");
    await p.click("[data-of=INTERESTED]"); await pane("Đã quan tâm"); await fits(); await shot("shop-da-tra-loi");

    await role("rm"); await go("#/viec"); await p.locator("[data-stage=INTERESTED] [data-job='MCH-018/MerchantQR']").waitFor();
    await go("#/khach/MCH-018"); await text("shop quan tâm");
    await role("acc"); await p.waitForFunction(() => S.role === "acc"); assert.equal(await p.locator(".bell").count(), 0);
    assert.deepEqual(errors, []); await p.evaluate(() => API_BRIDGE.post("u-018-acct", "/demo/reset"));
    console.log(`Offers passed at width ${width}`); await p.close();
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
