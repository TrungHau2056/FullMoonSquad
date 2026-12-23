/* Opening or reloading the app must show the right numbers at once: no early draw that changes a moment later, same shop and role after a reload.
   Needs the server at OWNER_PORT with the official data (disposable demo: it saves a task and a payment). */
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const url = `http://127.0.0.1:${Number(process.env.OWNER_PORT || 8000)}/`;
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try {
    const p = await browser.newPage({viewport: {width: 1366, height: 900}}), errors = [];
    p.on("pageerror", e => errors.push(e.message)); p.setDefaultTimeout(20000);
    // every different set of numbers the user could see, frame by frame
    await p.addInitScript(() => { const seen = window.__seen = []; (function look() {
      const s = [document.querySelector("#nav"), document.querySelector("#main")].map(x => (x?.innerText.match(/\d[\d,.]*/g) || []).join(" ")).join(" | ");
      if (/\d/.test(s) && s !== seen.at(-1)) seen.push(s); requestAnimationFrame(look); })(); });
    const ready = async () => { await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok && !API_BRIDGE.hold); await p.waitForTimeout(700); };
    await p.goto(url + "#/bat-dau"); await p.waitForSelector("#profile-form"); await p.click("#sample"); await p.check("#consent"); await p.click("#submit"); await ready();
    const post = (path, body) => p.evaluate(([path, body]) => API_BRIDGE.post("u-018-acct", path, body), [path, body]);
    await post("/findings/ORD-00047/draft", {});
    const id = "ACT-ORD-00047-1";
    await post(`/actions/${id}/approve`, {approver_id: "u-018-acct", decision: "approve", comment: ""});
    await post(`/actions/${id}/outcome`, {kind: "executed", external_ref: "YC-1"});
    await post("/demo/receipts", {order_id: "ORD-00047", kind: "bank_credit", amount_vnd: 418460});

    await p.route("**/api/v1/**", async r => { await new Promise(z => setTimeout(z, 250)); await r.continue().catch(() => {}); }); // slow connection
    for (const h of ["#/hom-nay", "#/viec", "#/kenh", "#/don-hang"]) {
      await p.evaluate(h => { location.hash = h; }, h); await p.reload(); await ready();
      const seen = await p.evaluate(() => window.__seen); assert.equal(seen.length, 1, `${h} đổi số khi đang mở:\n${seen.join("\n")}`);
      if (h === "#/hom-nay") assert.match(await p.innerText("#main"), /1,435,430 VND/); // the payment is already counted
    }
    await p.evaluate(() => { location.hash = "#/hom-nay"; });
    await p.selectOption("[data-set=shop]", "MCH-011"); await p.selectOption("[data-set=role]", "acc"); await p.waitForTimeout(300);
    await p.reload(); await ready();
    assert.deepEqual(await p.evaluate(() => [S.shop, S.role, window.__seen.length]), ["MCH-011", "acc", 1]);

    // after a demo reset, a new owner profile opens as the owner, also after a reload
    p.on("dialog", d => d.accept());
    await p.evaluate(() => CMD.reset()); await p.waitForSelector("#profile-form"); await p.click("#sample"); await p.check("#consent"); await p.click("#submit");
    await p.waitForFunction(() => !document.querySelector("#fms-merchant-onboarding") && S.profile); assert.equal(await p.evaluate(() => S.role), "own");
    const shop = await p.evaluate(() => S.shop); await p.evaluate(() => { location.hash = "#/hom-nay"; }); await p.reload(); await ready();
    assert.deepEqual(await p.evaluate(() => [S.shop, S.role]), [shop, "own"]);

    // the server has no shared storage: live.js stops early, the page must not wait for it
    await p.route("**/api/v1/system", async r => { const x = await r.fetch(); await r.fulfill({response: x, json: {...await x.json(), state_shared: false}}); });
    const t = Date.now(); await p.reload(); await p.waitForFunction(() => /VND/.test(document.querySelector("#main").innerText)); assert.ok(Date.now() - t < 9000);
    await p.unroute("**/api/v1/system");

    // saved work cannot be read: the page still opens and says so
    await p.route("**/api/v1/actions**", r => r.abort()); await p.reload(); await ready();
    assert.match(await p.innerText("#main"), /VND/);
    assert.deepEqual(errors, []); console.log("No jump passed");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
