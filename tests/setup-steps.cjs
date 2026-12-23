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
    await p.click("[data-do=next]"); await p.click("[data-do=first]"); await p.waitForFunction(() => location.hash === "#/hom-nay" && !LIVE.busy()); // finished once, saved for everyone
    await p.reload(); await p.waitForFunction(() => /đơn đã đối soát/.test(document.querySelector("#main").innerText)); // a returning visitor is not asked again
    await p.context().close();
    for (const hash of ["", "#/hom-nay", "#/bat-dau"]) {
      p = await visit(hash); await step2(p, `shop already set up, opened at "${hash}"`);
      await p.evaluate(() => dispatchEvent(new Event("focus"))); await p.waitForTimeout(600); await step2(p, "stays after a background refresh");
      assert.equal(await p.evaluate(() => history.length), 2, "no extra Back step"); // blank tab + this page
      if (!hash) { await p.click("[data-do=prev]"); await p.waitForSelector("#profile-form"); await p.check("#consent"); await p.click("#submit"); await p.waitForSelector("#fms-merchant-onboarding", {state: "detached"}); await step2(p, "back to step 1 and on again"); }
      assert.deepEqual(p.errors, []); await p.context().close();
    }
    // Sharing with VPBank is optional: a consent already given can be unticked here, and unticking withdraws it
    const saved = () => p.evaluate(() => [!!(S.adv || {})[S.shop], !!S.fin[S.shop]]);
    const boxes = () => p.$$eval("[data-agree]", a => a.map(x => [x.checked, x.disabled]));
    const finish = async () => { await p.click("[data-do=first]"); await p.waitForFunction(() => location.hash === "#/hom-nay" && !LIVE.busy()); };
    p = await visit(""); await p.click("[data-do=next]"); for (const k of ["adv", "fin"]) await p.check(`[data-agree=${k}]`);
    await finish(); assert.deepEqual(await saved(), [true, true], "both consents saved"); await p.context().close();
    p = await visit(""); await p.click("[data-do=next]"); assert.deepEqual(await boxes(), [[true, false], [true, false]], "given consents are ticked and can be changed");
    await p.uncheck("[data-agree=adv]"); await p.click("[data-do=prev]"); await p.click("[data-do=next]"); assert.deepEqual(await boxes(), [[false, false], [true, false]], "the choice survives Back");
    await finish(); assert.deepEqual(await saved(), [false, true], "only the unticked consent is withdrawn"); assert.deepEqual(p.errors, []); await p.context().close();
    p = await visit(""); await p.click("[data-do=next]"); assert.deepEqual(await boxes(), [[false, false], [true, false]], "withdrawn after a new visit too"); await p.uncheck("[data-agree=fin]");
    await finish(); assert.deepEqual(await saved(), [false, false]); await p.context().close();
    p = await visit("#/don/ORD-00047"); assert.match(await p.innerText("#main"), /ORD-00047/); // a shared link to one order still opens it
    console.log("Setup steps passed");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
