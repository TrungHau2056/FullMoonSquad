/* Who may approve first. Use a disposable local demo with the official dataset: it approves tasks and resets one shop. */
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try {
    const p = await browser.newPage({viewport: {width: 390, height: 850}}), errors = [];
    p.on("pageerror", e => errors.push(e.message)); p.on("dialog", d => d.accept()); p.setDefaultTimeout(8000);
    await p.route("https://**", r => r.abort());
    const shot = async n => { if (process.env.SHOTS) await p.screenshot({path: `${process.env.SHOTS}/${n}.png`, fullPage: true}); };
    const idle = () => p.waitForFunction(() => !LIVE.busy());
    const role = async r => { await p.selectOption("[data-set=role]", r); await p.waitForTimeout(150); };
    const open = async o => { await p.evaluate(o => { location.hash = "#/don/" + o; }, o); await p.waitForSelector(".prop"); };
    const acts = k => p.$$eval(`.prop [data-act][data-k="${k}"]`, e => e.map(x => x.dataset.act).filter(x => !["copy", "draft"].includes(x)));
    const st = k => p.evaluate(k => S.acts[k].st, k);
    const yes = async k => { await p.click(`[data-act=yes][data-k="${k}"]`); const c = p.locator("#sheet input[name=c]"); if (await c.count()) await c.check(); await p.click("#sheet form button.btn.p"); await idle(); };
    const pick = two => p.evaluate(two => { const a = shopActs().find(a => a.st === "p1" && !!rule(a).two === two); return [a.oid, a.oid + a.id]; }, two);
    const setup = async () => {
      await p.evaluate(() => { S.step = 1; location.hash = "#/bat-dau"; render(); });
      await p.waitForSelector("[data-do=first]");
      assert.equal(await p.locator("#main [name=ord]").count(), 0); // the approval rule is only asked in Settings
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await shot("setup");
      await p.click("[data-do=first]");
      await p.waitForFunction(() => location.hash === "#/hom-nay" && !LIVE.busy(), null, {timeout: 20000});
    };
    await p.goto(`http://127.0.0.1:${port}/#/bat-dau`);
    await p.fill("#companyName", "Shop thử"); await p.fill("#fullName", "Chủ shop demo"); await p.fill("#phone", "0912345678");
    await p.check("#consent"); await p.click("#submit");
    await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok); await p.evaluate(() => LIVE.ready);
    await p.evaluate(() => setShop("MCH-011")); await idle(); await p.waitForTimeout(500);
    assert.equal(await p.evaluate(() => ord()), "any");
    await setup();

    // within the limit: the owner alone is enough, and may finish the accountant's task
    let [o, k] = await pick(false); await role("own"); await open(o);
    assert.deepEqual(await acts(k), ["yes", "ask", "no"]); await shot("owner-small");
    await yes(k); assert.equal(await st(k), "ok"); assert.deepEqual(await acts(k), ["did"]);

    // two people: owner first, then the accountant; the owner cannot sign twice
    [o, k] = await pick(true); await open(o); await yes(k);
    assert.equal(await st(k), "p2"); assert(!(await acts(k)).includes("yes"));
    assert.match(await p.innerText(".tasks"), /Chờ kế toán đồng ý/); await shot("owner-signed");
    await role("acc"); assert.deepEqual(await acts(k), ["yes", "no"]); await yes(k); assert.equal(await st(k), "ok");

    // the owner asks before anything is saved; the accountant answers; the owner agrees
    [o, k] = await pick(true); await role("own"); await open(o);
    await p.click(`[data-act=ask][data-k="${k}"]`); await p.fill("#sheet [name=w]", "Cần thêm chứng từ"); await p.click("#sheet form button.btn.p"); await idle();
    assert.equal(await st(k), "back"); assert((await acts(k)).includes("yes"));
    await role("acc"); await p.fill(`[data-ans="${k}"]`, "Đã kiểm tra"); await p.click(`[data-act=reply][data-k="${k}"]`); await idle();
    assert.equal(await st(k), "p2"); await role("own"); await yes(k); assert.equal(await st(k), "ok");

    // changing the choice in Settings only takes effect on Save
    await p.evaluate(() => { S.sy = "mem"; location.hash = "#/he-thong"; }); await p.click("[data-do=limedit]");
    await p.check("#sheet [name=ord][value=accountant_first]"); assert.equal(await p.evaluate(() => ord()), "any"); await shot("settings-form");
    await p.click("#sheet form button.btn.p"); await p.waitForFunction(() => ord() === "accountant_first" && !sheet.open);
    assert.match(await p.innerText(".rul"), /Kế toán trước, chủ shop sau/);
    await p.evaluate(() => setShop("MCH-015")); await idle(); await p.waitForTimeout(500); // other shops keep their own choice
    assert.equal(await p.evaluate(() => ord()), "any");
    await setup(); assert.equal(await p.evaluate(() => ord()), "any");
    await p.evaluate(() => { S.sy = "mem"; location.hash = "#/he-thong"; }); await p.click("[data-do=limedit]");
    await p.check("#sheet [name=ord][value=accountant_first]"); await p.click("#sheet form button.btn.p"); await p.waitForFunction(() => ord() === "accountant_first" && !sheet.open);
    [o, k] = await pick(true); await open(o); assert.deepEqual(await acts(k), ["ask", "no"]);
    await role("acc"); assert.deepEqual(await acts(k), ["yes", "no"]); await yes(k); assert.equal(await st(k), "p2");
    await role("own"); await yes(k); assert.equal(await st(k), "ok");
    await p.reload(); await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok); await p.evaluate(() => LIVE.ready);
    assert.deepEqual(await p.evaluate(() => [S.ord["MCH-011"], S.ord["MCH-015"], S.ord["MCH-018"]]), ["accountant_first", "accountant_first", "any"]);
    assert.deepEqual(errors, []);
    console.log("Approval order passed");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
