/* Consent -> VPBank staff overview -> shop -> advice stage -> consent withdrawn.
   Needs the server at OWNER_PORT with the official data (disposable demo: it saves consent and one advice stage). */
const assert = require("assert"), { chromium } = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);
(async () => {
  const b = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  for (const width of [1366, 390]) {
    const p = await b.newPage({ viewport: { width, height: 850 } }), errors = [];
    p.setDefaultTimeout(15000); p.on("pageerror", e => errors.push(e.message));
    const text = s => p.locator("#main").filter({ hasText: s }).waitFor(), role = r => p.selectOption("[data-set=role]", r);
    const fits = async () => assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "page is wider than the screen");
    await p.goto(`http://127.0.0.1:${port}/#/bat-dau`);
    await p.fill("#companyName", "Organic Góc Bếp"); await p.fill("#fullName", "Chủ shop demo"); await p.fill("#phone", "0912345678"); await p.check("#consent"); await p.click("#submit");
    await p.waitForFunction(() => window.LIVE && window.SHOP && window.BANKNAV); await p.evaluate(() => LIVE.ready);
    await p.locator("[data-do=skip]").first().click();
    await p.waitForFunction(() => location.hash === "#/hom-nay");

    await role("rm"); await text("Tổng quan khách hàng"); await fits();
    await p.evaluate(() => { location.hash = "#/khach/MCH-018"; }); await text("chưa đồng ý chia sẻ");

    await role("own"); await p.evaluate(() => { location.hash = "#/he-thong"; });
    await p.click("[data-do=stab][data-t=terms]"); await p.click("[data-do=share][data-p=adv]"); await p.click("#sheet form button.btn.p"); await p.waitForSelector("[data-do=unshare][data-p=adv]");
    assert.equal(await p.locator("[data-do=unshare][data-p=fin]").count(), 0, "advice consent must not open financing");

    await role("rm"); await text("Organic Góc Bếp"); await fits();
    await p.evaluate(() => { location.hash = "#/khach/MCH-018"; }); await text("Vấn đề chính"); await fits(); if (width < 500) assert.deepEqual(await p.evaluate(() => [...document.querySelectorAll(".money-tiles .tile b")].filter(b => b.offsetHeight > parseFloat(getComputedStyle(b).fontSize) * 2).map(b => b.innerText)), [], "amount and VND on one line");
    assert(!/ORD-\d/.test(await p.innerText("#main")), "no order code for bank staff");
    await p.selectOption("[data-lead=MerchantQR]", "CONTACTED"); await p.waitForFunction(() => window.BANKTODO() === 6);
    await p.selectOption("[data-lead=MerchantQR]", "NEW"); await p.waitForFunction(() => window.BANKTODO() === 7);

    const job020 = s => p.locator(`[data-stage=${s}] [data-job='MCH-020/MerchantQR']`);
    // board: move by the select, then by dragging; "Kết thúc" must ask which result
    await p.evaluate(() => { location.hash = "#/viec"; });
    const lane = s => p.locator(`[data-stage=${s}]`), job = s => lane(s).locator("[data-job='MCH-018/MerchantQR']");
    await job("NEW").waitFor(); await fits();
    await job("NEW").locator("select").selectOption("CONTACTED"); await job("CONTACTED").waitFor();
    const drag = async (from, to) => { // real mouse steps: dragTo() scrolls between press and move, which cancels the drag
      const a = await from.boundingBox(), z = await to.boundingBox();
      await p.mouse.move(a.x + 60, a.y + 30); await p.mouse.down(); await p.mouse.move(a.x + 80, a.y + 40, { steps: 4 });
      await p.mouse.move(z.x + 90, z.y + 90, { steps: 8 }); await p.mouse.up(); };
    if (width > 860) { await drag(job("CONTACTED"), lane("PILOT")); await job("PILOT").waitFor(); await drag(job("PILOT"), lane("DONE")); await p.click("[data-end=DECLINED]"); await job("DONE").filter({ hasText: "Shop từ chối" }).waitFor(); }
    await p.locator("[data-job='MCH-018/MerchantQR'] select").selectOption("NEW"); await job("NEW").waitFor();

    await role("own"); await p.evaluate(() => { location.hash = "#/he-thong"; });
    await p.click("[data-do=stab][data-t=terms]"); await p.click("[data-do=unshare][data-p=adv]");
    await p.click("#sheet form button.btn.p");
    await p.waitForSelector("[data-do=share][data-p=adv]");
    await role("rm"); await p.evaluate(() => { location.hash = "#/khach/MCH-018"; }); await text("chưa đồng ý chia sẻ");
    // a change made while the list is still loading must not jump back when the older response arrives
    await p.evaluate(() => { location.hash = "#/viec"; }); await job020("NEW").waitFor();
    await p.route("**/rm/portfolio", async r => { const old = await r.fetch(); await new Promise(f => setTimeout(f, 700)); await r.fulfill({ response: old }); }, { times: 1 });
    await p.evaluate(() => { location.hash = "#/hom-nay"; }); await p.waitForTimeout(250); await p.evaluate(() => { history.replaceState(null, "", "#/viec"); render(true); });
    await job020("NEW").locator("select").selectOption("PILOT"); await p.waitForTimeout(1500); assert.equal(await job020("PILOT").count(), 1, "the card jumped back");
    // sample shops have no login of their own: a demo reset must clear their advice stage too
    const stage = await p.evaluate(async () => {
      const get = async () => (await API_BRIDGE.get("u-rm", "/rm/merchants/MCH-020")).data.offers.find(o => o.product === "MerchantQR").stage;
      await API_BRIDGE.put("u-rm", "/rm/merchants/MCH-020/leads/MerchantQR", { stage: "DECLINED" }); const before = await get();
      await API_BRIDGE.post("u-018-acct", "/demo/reset"); return [before, await get()]; });
    assert.deepEqual(stage, ["DECLINED", "NEW"]);
    assert.deepEqual(errors, []); console.log(`Bank view passed at width ${width}`); await p.close();
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
