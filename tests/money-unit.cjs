/* Every amount on screen carries its unit: "VND" right after it, or in the label, table header or the "Đơn vị: VND" line above it.
   Checks the static page, then the server at OWNER_PORT (read-only there). */
const assert = require("node:assert/strict");
const path = require("node:path"), {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);
/* runs in the page: amounts without a unit, as "place: text" */
const bare = () => {
  const out = [], AMT = /(?<![\d,.\-])\d{1,3}(?:,\d{3})+(?![\d,]*\d)(?! ?VND)/, root = document.querySelector("#main");
  const noted = el => [...(el.closest("table")?.querySelectorAll("th") || [])].some(h => h.innerText.includes("VND"))
    || (el.closest("td, .row, .vlg, .vbs") && /Đơn vị: VND| · VND/.test(root.innerText));
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t; (t = walk.nextNode());) {
    const el = t.parentElement; if (!AMT.test(t.data) || el.closest("script, style, .cb, .cp")) continue;
    if (/^\s*VND/.test(el.innerText?.split(t.data.trim())[1] || "") || noted(el)) continue;
    out.push(`${location.hash} <${el.tagName.toLowerCase()} ${el.className}>: ${t.data.trim().slice(0, 120)}`);
  }
  for (const i of document.querySelectorAll("input.num, textarea")) if (AMT.test(i.value) && !/VND/.test(i.closest("label")?.innerText || "")) out.push(`${location.hash} input ${i.name}: ${i.value.slice(0, 160)}`);
  for (const e of document.querySelectorAll("[data-tip]")) { const d = document.createElement("div"); d.innerHTML = e.dataset.tip; if (AMT.test(d.textContent)) out.push(`${location.hash} tip: ${d.textContent.slice(0, 160)}`); }
  return out;
};
async function check(browser, url, width) {
  const live = url.startsWith("http"), p = await browser.newPage({viewport: {width, height: 850}}), errors = [], found = new Set();
  p.on("pageerror", e => errors.push(e.message)); p.setDefaultTimeout(8000);
  await p.goto(url + "#/bat-dau"); await p.waitForSelector("#profile-form"); await p.click("#sample"); await p.check("#consent"); await p.click("#submit");
  if (live) { await p.waitForFunction(() => window.LIVE && window.SHOP && API_BRIDGE.ok); await p.evaluate(() => LIVE.ready); }
  const scan = async hash => {
    await p.evaluate(h => { location.hash = h; }, hash); await p.waitForTimeout(live ? 60 : 30);
    await p.evaluate(() => document.querySelectorAll("#main details").forEach(d => { d.open = true; }));
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, `${hash} tràn ngang ở ${width}`);
    (await p.evaluate(bare)).forEach(x => found.add(x));
    if (process.env.SHOTS) await p.screenshot({path: `${process.env.SHOTS}/unit-${live ? "srv" : "html"}-${width}-${hash.replace(/\W+/g, "_")}.png`, fullPage: true});
  };
  for (const h of ["#/hom-nay", "#/kenh", "#/don-hang", "#/viec", "#/ket-noi", "#/he-thong"]) await scan(h);
  const tabs = await p.evaluate(() => { location.hash = "#/he-thong"; return [...document.querySelectorAll("[data-do=stab]")].map(b => [b.dataset.g, b.dataset.t]); });
  for (const [g, t] of tabs) { const b = p.locator(`[data-do=stab][data-g="${g}"][data-t="${t}"]`); if (await b.count()) { await b.click(); (await p.evaluate(bare)).forEach(x => found.add(x)); } }
  await scan("#/hom-nay"); // on the overview tiles the amount and its unit share one line
  assert.deepEqual(await p.evaluate(() => [...document.querySelectorAll(".money-tiles .tile b")].filter(b => b.offsetHeight > parseFloat(getComputedStyle(b).fontSize) * 2).map(b => b.innerText)), []);
  // one order for each kind of problem and state
  const orders = await p.evaluate(() => [...new Map(inShop().map(o => [o.state + (o.rc || ""), o.id])).values()]);
  assert.ok(orders.length >= 2); for (const id of orders) await scan("#/don/" + id);
  assert.deepEqual([...found], []); assert.deepEqual(errors, []);
  console.log(`money unit ${live ? "server" : "static"} ${width}: PASS (${orders.length} orders)`); await p.close();
}
(async () => {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "msedge"});
  try { for (const url of [pathToFileURL(path.join(__dirname, "../ui/index.html")).href, `http://127.0.0.1:${port}/`].filter(u => !process.env.ONLY || u.startsWith(process.env.ONLY))) for (const w of [1366, 390]) await check(browser, url, w); }
  finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
