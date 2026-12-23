/* Creating a task and writing its message are two steps; a sample is there at once and AI is called only from "Nhờ AI viết lại". Use a disposable local demo with the official dataset. */
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try {
    const p = await browser.newPage({viewport: {width: 390, height: 850}}), errors = [], ai = [];
    p.on("pageerror", e => errors.push(e.message)); p.setDefaultTimeout(8000);
    p.on("request", r => { if (r.method() !== "POST") return; const b = r.postData() || "";
      if ((/\/message$/.test(r.url()) && !/"text"/.test(b)) || (/\/draft$/.test(r.url()) && !/"rule_text"/.test(b)) || /\/ai\/.*run$/.test(r.url())) ai.push(r.url()); });
    await p.route("https://**", r => r.abort());
    const shot = async n => { if (process.env.SHOTS) await (await p.$(".prop")).screenshot({path: `${process.env.SHOTS}/${n}.png`}); };
    const idle = () => p.waitForFunction(() => !LIVE.busy());
    const start = async () => { await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok, null, {timeout: 40000}); await p.evaluate(() => LIVE.ready); };
    const open = async o => { await p.evaluate(o => { location.hash = "#/don/" + o; }, o); await p.waitForSelector(".prop"); };
    const key = (oid, kind) => p.evaluate(([oid, kind]) => { const a = Object.values(S.acts).find(a => a.oid === oid && a.kind === kind); return a.oid + a.id; }, [oid, kind]);
    const make = async k => { await p.click(`[data-act=yes][data-k="${k}"]`); await p.click("#sheet form button.btn.p"); await idle(); assert.equal(await p.evaluate(k => S.acts[k].st, k), "ok"); };
    const box = k => p.locator(`textarea[data-msg="${k}"]`);
    await p.goto(`http://127.0.0.1:${port}/#/bat-dau`);
    await p.fill("#companyName", "Shop thử"); await p.fill("#fullName", "Chủ shop demo"); await p.fill("#phone", "0912345678");
    await p.check("#consent"); await p.click("#submit"); await start();
    // other tests share this server: start both shops from clean data
    await p.evaluate(async () => { for (const s of ["MCH-018", "MCH-011"]) await LIVE.api(API_BRIDGE.post(LIVE.uid("acc", s), "/demo/reset")); });
    await p.reload(); await start();

    // a claim: no message while creating, AI only on request
    await p.evaluate(() => setShop("MCH-018")); await open("ORD-00047");
    let k = await key("ORD-00047", "claim");
    assert.equal(await p.locator("[data-msg], [data-act=draft], [data-chan]").count(), 0); await shot("msg-1-create");
    await make(k); assert.deepEqual(ai, []); assert.match(await box(k).inputValue(), /^Kính gửi J&T,[\s\S]*418,460 VND/); await shot("msg-2-sample");
    assert.equal(await p.evaluate(async k => { const a = S.acts[k]; return (await API_BRIDGE.post(LIVE.uid("acc", "MCH-018"), `/actions/${a.aid}/message`, {text: sample(a, byId(a.oid))})).ok; }, k), true); // the server accepts the sample as it is
    await p.click(`[data-act=draft][data-k="${k}"]`); assert.equal(await p.evaluate(() => LIVE.busy()), false); await p.waitForFunction(k => S.acts[k].ai && !LIVE.drafting.has(k), k);
    assert.equal(ai.length, 1); assert.match(await box(k).inputValue(), /^Kính gửi /); await shot("msg-3-written");
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await box(k).fill("Nhờ J&T kiểm tra đơn ORD-00047."); await p.click(`[data-act=did][data-k="${k}"]`);
    await p.fill("#sheet [name=r]", "JT-1"); assert(await p.isDisabled("#sheet form button.btn.p")); // the receiver must be confirmed first
    await p.check("#sheet [name=c]"); await p.click("#sheet form button.btn.p"); await p.waitForFunction(k => S.acts[k].st === "track", k); await idle();
    await p.reload(); await start(); await p.waitForSelector(".prop");
    await p.click(".ptask>summary"); await p.click(".pmore>summary"); assert.match(await p.innerText(".prop"), /Nhờ J&T kiểm tra đơn ORD-00047\./); // the text that was sent is kept
    assert.equal(ai.length, 1);

    // a refund: the customer message is a fixed sample, no AI
    await p.evaluate(() => setShop("MCH-011")); await idle(); await open("ORD-00373"); k = await key("ORD-00373", "refund");
    await make(k); assert.equal(await p.locator("[data-act=draft]").count(), 0); assert.match(await box(k).inputValue(), /đã hoàn 931,000 VND/);
    assert.equal(ai.length, 1); assert.deepEqual(errors, []);
    console.log("Message step passed");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
