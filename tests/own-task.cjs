/* The shop's own tasks: add, drag, change by button, delete; the owner may drag the accountant's task.
   Checks the static page, then the server at OWNER_PORT (disposable demo: it saves tasks and resets one shop). */
const assert = require("node:assert/strict");
const path = require("node:path"), {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);
async function check(browser, url, width) {
  const live = url.startsWith("http"), p = await browser.newPage({viewport: {width, height: 850}}), errors = [];
  p.on("pageerror", e => errors.push(e.message)); p.on("dialog", d => d.accept()); p.setDefaultTimeout(10000);
  const idle = () => live ? p.waitForFunction(() => !LIVE.busy()) : p.waitForTimeout(50);
  const lane = id => p.locator(`#lane-${id} .work-card.own h3`).allInnerTexts();
  const boot = async () => { if (live) { await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok); await p.evaluate(() => LIVE.ready); } };
  await p.goto(url + "#/bat-dau");
  await p.waitForSelector("#profile-form"); await p.click("#sample"); await p.check("#consent"); await p.click("#submit");
  await boot();
  await p.evaluate(() => { location.hash = "#/viec"; }); await p.waitForSelector(".work-board");
  const total = await p.evaluate(() => JSON.stringify([Object.keys(S.acts).length, S.rec]));

  const add = async (name, oid, who = "own") => {
    await p.click("[data-do=addtask]"); await p.fill("#sheet [name=t]", name); await p.selectOption("#sheet [name=w]", who); await p.fill("#sheet [name=o]", oid);
  };
  const save = () => p.click("#sheet form > .btn");
  await add("Gọi <b>J&T</b> hỏi lịch", "ORD-99999"); await save();
  assert.match(await p.innerText("#sheet .err"), /không có đơn/);
  await p.fill("#sheet [name=o]", "ord-00047"); await save(); // this order already has a proposed task
  assert.match(await p.innerText("#sheet .err"), /đã có việc/);
  await save(); await p.waitForSelector("#lane-lam .work-card.own"); await idle();
  assert.deepEqual(await lane("lam"), ["Gọi <b>J&T</b> hỏi lịch"]);
  await add("Kiểm kho", "", "acc"); await save(); await p.waitForFunction(() => document.querySelectorAll("#lane-lam .work-card.own").length === 2); await idle();
  if (process.env.SHOTS) await p.screenshot({path: `${process.env.SHOTS}/own-${live ? "srv" : "html"}-${width}.png`, fullPage: true});
  assert.equal(await p.evaluate(() => JSON.stringify([Object.keys(S.acts).length, S.rec])), total); // money and proposals untouched
  assert.equal(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);

  if (width > 900) {
    await p.locator("#lane-lam .work-card.own", {hasText: "Kiểm kho"}).dragTo(p.locator("#lane-duyet")); // approval lane refuses it
    assert.equal((await lane("lam")).length, 2);
    await p.locator("#lane-lam .work-card.own", {hasText: "Kiểm kho"}).dragTo(p.locator("#lane-xong"));
    await p.waitForSelector("#lane-xong .work-card.own"); await idle();
    await p.locator("#lane-xong .work-card.own").dragTo(p.locator("#lane-cho")); await p.waitForSelector("#lane-cho .work-card.own"); await idle();
    // a proposed task given to the accountant: the owner can drag it, and still has to enter the reference
    const key = await p.evaluate(() => { const a = shopActs().find(a => a.kind === "claim" && a.st === "p1"); a.st = "ok"; render(true); return a.oid + a.id; });
    await p.locator(`[data-task="${key}"]`).dragTo(p.locator("#lane-cho")); await p.waitForSelector("#sheet [name=r]");
    await p.click("#sheet [data-x]"); await p.evaluate(k => { S.acts[k].st = "p1"; render(true); }, key);
  } else {
    await p.locator("#lane-lam .work-card.own", {hasText: "Kiểm kho"}).locator("[data-do=ownopen]").click();
    await p.selectOption("#sheet [name=s]", "cho"); await save(); await p.waitForSelector("#lane-cho .work-card.own"); await idle();
  }
  assert.deepEqual(await lane("cho"), ["Kiểm kho"]);
  if (live) { // saved for everyone, not just this tab
    await p.reload(); await boot(); await p.waitForSelector("#lane-cho .work-card.own");
    assert.deepEqual([await lane("lam"), await lane("cho")], [["Gọi <b>J&T</b> hỏi lịch"], ["Kiểm kho"]]);
  }
  for (const id of ["lam", "cho"]) {
    await p.locator(`#lane-${id} [data-do=ownopen]`).click(); await p.click("#sheet [data-rm]");
    assert.equal(await p.locator(`#lane-${id} .work-card.own`).count(), 1); // the first press only asks
    await p.click("#sheet [data-rm]"); await p.waitForFunction(id => !document.querySelector(`#lane-${id} .work-card.own`), id); await idle();
  }
  if (live) { // the chat's "mở để duyệt" link: from the same order page, again from there, and from another page
    await p.evaluate(async () => { await API_BRIDGE.post("u-018-owner", "/demo/reset"); await LIVE.after(""); location.hash = "#/don/ORD-00047"; }); await p.click(".cb");
    await p.fill(".cp textarea", "Tạo việc đòi J&T trả tiền đơn này"); await p.click(".cp-go");
    await p.click(".cp-task [data-task]"); await p.waitForSelector(".cp-task [data-open]"); await idle();
    for (const from of ["#/don/ORD-00047", "", "#/viec"]) {
      if (from) await p.evaluate(h => { location.hash = h; }, from);
      if (await p.locator(".cp").isHidden()) await p.click(".cb");
      await p.evaluate(() => scrollTo(0, 0)); await p.click(".cp-task [data-open]"); await p.waitForSelector(".prop.focus");
      assert.ok(await p.locator(".cp").isHidden());
      if (process.env.SHOTS) await p.screenshot({path: `${process.env.SHOTS}/chatlink-${width}.png`});
      assert.ok(await p.evaluate(() => { const b = document.querySelector(".prop.focus button.btn.p"), r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }), "approve button is in view");
    }
  }
  assert.deepEqual(errors, []);
  await p.close();
  console.log(`Own tasks passed: ${live ? "server" : "static"} ${width}`);
}
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try {
    for (const url of [pathToFileURL(path.resolve(__dirname, "../ui/index.html")).href, `http://127.0.0.1:${port}/`])
      for (const width of [1366, 390]) await check(browser, url, width);
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
