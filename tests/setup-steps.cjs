/* Filling in the profile always leads to step 2, also when the shared shop was already set up by someone else.
   Needs the server at OWNER_PORT with the official data (disposable demo: it marks the setup as finished). */
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const url = `http://127.0.0.1:${Number(process.env.OWNER_PORT || 8000)}/`;
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try {
    const visit = async hash => { // a new tab each time: no saved profile
      const p = await (await browser.newContext({viewport: {width: 1366, height: 850}})).newPage(); p.setDefaultTimeout(15000);
      p.errors = []; p.on("pageerror", e => p.errors.push(e.message));
      await p.goto(url + hash); await p.waitForSelector("#profile-form"); await p.click("#sample"); await p.check("#consent"); await p.click("#submit");
      await p.waitForFunction(() => window.API_BRIDGE?.ok && !API_BRIDGE.hold && window.S !== null && document.querySelector("#main h1, #main h2")); return p;
    };
    const step2 = async (p, why) => assert.match(await p.innerText("#main"), /Kết nối dữ liệu bán hàng/, why);
    let p = await visit(""); await step2(p, "shop not set up yet");
    const grants = [];
    p.on("request", r => { if (r.method() === "POST" && r.url().endsWith("/consent")) grants.push(r.url()); });
    await p.click("[data-do=next]");
    assert.equal(await p.locator(".setup [data-agree]").count(), 0);
    assert.doesNotMatch(await p.innerText("#main"), /Chia sẻ với VPBank/);
    await p.click("[data-do=first]"); await p.waitForFunction(() => location.hash === "#/hom-nay" && !LIVE.busy()); // finished once, saved for everyone
    assert.deepEqual(grants, []);
    await p.evaluate(() => location.hash = "#/he-thong");
    await p.click('[data-do="stab"][data-t="terms"]');
    assert.match(await p.innerText(".stab"), /Tư vấn dịch vụ thu tiền[\s\S]*Xem xét vốn/);
    assert.equal(await p.locator('.stab [data-do="share"], .stab [data-do="unshare"]').count(), 2);
    await p.evaluate(() => location.hash = "#/hom-nay");
    await p.waitForFunction(() => location.hash === "#/hom-nay");
    await p.reload(); await p.waitForFunction(() => /đơn đã đối soát/.test(document.querySelector("#main").innerText)); // a returning visitor is not asked again
    await p.context().close();
    for (const hash of ["", "#/hom-nay", "#/bat-dau"]) {
      p = await visit(hash); await step2(p, `shop already set up, opened at "${hash}"`);
      await p.evaluate(() => dispatchEvent(new Event("focus"))); await p.waitForTimeout(600); await step2(p, "stays after a background refresh");
      assert.equal(await p.evaluate(() => history.length), 2, "no extra Back step"); // blank tab + this page
      if (!hash) { await p.click("[data-do=prev]"); await p.waitForSelector("#profile-form"); await p.check("#consent"); await p.click("#submit"); await p.waitForSelector("#fms-merchant-onboarding", {state: "detached"}); await step2(p, "back to step 1 and on again"); }
      assert.deepEqual(p.errors, []); await p.context().close();
    }
    p = await visit("#/don/ORD-00047"); assert.match(await p.innerText("#main"), /ORD-00047/); // a shared link to one order still opens it
    console.log("Setup steps passed");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
