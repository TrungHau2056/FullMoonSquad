// node tests/onboarding.cjs [http://127.0.0.1:8000/]
// Use a disposable local demo database for the API run, which includes demo reset.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

const url = new URL(process.argv[2] || pathToFileURL("ui/index.html"));
const live = url.protocol !== "file:";
if (live) assert(["localhost", "127.0.0.1"].includes(url.hostname));
const key = "fms.demoMerchantProfile.v1";

async function check(browser, width, contact) {
  const page = await browser.newPage({viewport: {width, height: 800}});
  const errors = [], requests = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("dialog", dialog => dialog.accept());
  page.on("request", r => {
    if (r.url().includes("/api/")) requests.push([r.method(), new URL(r.url()).pathname, r.postData()]);
  });
  const click = action => page.click(`[data-do="${action}"]`);
  const company = "Tiệm <b>Hoa</b> & Lá";
  const name = "Trần Ngọc An";
  const saved = "0912345678";
  const ready = async () => {
    if (live) {
      await page.waitForFunction(() => window.SHOP);
      await page.evaluate(() => LIVE.ready);
    }
    await page.waitForSelector("#head .shop");
    assert.equal(await page.textContent("#head .shop b"), company);
    assert.equal(await page.textContent("#head summary b"), name);
    assert.equal(await page.inputValue('[data-set="shop"]'), "MCH-018");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  };

  await page.goto(url + "#/bat-dau");
  await page.waitForSelector("#profile-form");
  assert.equal(await page.locator('[name="role"]').count(), 0); // whoever registers is the owner
  assert.equal(await page.locator("input:checked").count(), 0);
  assert(await page.isDisabled("#submit"));
  assert(!await page.isVisible("#terms"));
  await page.click("#readTerms");
  assert.match(await page.innerText("#terms"), /chưa chia sẻ gì với VPBank[\s\S]*12 tháng/);
  assert(!await page.isChecked("#consent")); // reading the terms does not accept them
  await page.click("#readTerms");
  await page.click("#sample");
  assert.deepEqual(await page.locator(".input").evaluateAll(l => l.map(x => x.value)), ["Organic Góc Bếp", "Hoàng Nam", "0912 345 678"]);
  assert(!await page.isChecked("#consent")); // the sample never accepts the terms
  assert(await page.isDisabled("#submit"));
  await page.fill("#companyName", "");
  await page.check("#consent");
  await page.click("#submit");
  assert(await page.isVisible("#profile-form"));
  await page.fill("#companyName", "   ");
  await page.fill("#fullName", name);
  await page.fill("#phone", "an@example.com"); // a phone number is required, not an email
  await page.click("#submit");
  assert(await page.isVisible("#profile-form"));
  await page.fill("#phone", contact);
  await page.click("#submit");
  await page.waitForSelector("#error");
  assert.deepEqual(requests, []);
  await page.fill("#companyName", " " + company + " ");
  await page.click("#submit");
  await ready();
  assert.match(await page.textContent(".obh"), /2\/3/);
  await click("prev");
  assert.equal(await page.inputValue("#companyName"), company);
  assert.equal(await page.inputValue("#phone"), saved);
  assert(await page.isDisabled("#submit"));
  await page.check("#consent");
  await page.click("#submit");
  if (!live) await click("allon");
  await click("next");
  assert.match(await page.textContent(".obh"), /3\/3/);
  await click("first");
  if (!live && await page.locator('[data-do="finish"]').count()) await click("finish");
  await page.waitForFunction(() => location.hash === "#/hom-nay");
  await page.waitForSelector('[data-set="role"]');
  assert.equal(await page.inputValue('[data-set="role"]'), "own");
  const stored = await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)), key);
  assert.deepEqual([stored.role, stored.phone, stored.email], ["owner", saved, ""]);
  if (!live) assert.deepEqual(requests, []); // the server version loads the reconciliation; sharing with VPBank is a separate choice
  assert(!JSON.stringify(requests).includes(name));
  assert(!JSON.stringify(requests).includes(company));
  assert(!JSON.stringify(requests).includes(saved));
  await page.reload();
  await ready();
  assert.equal(await page.inputValue('[data-set="role"]'), "own");
  await page.evaluate(k => {
    const profile = JSON.parse(sessionStorage.getItem(k));
    delete profile.email; delete profile.phone;
    sessionStorage.setItem(k, JSON.stringify(profile));
  }, key);
  await page.reload();
  await page.waitForSelector("#profile-form");
  assert(!await page.isVisible("#head .shop"));
  assert.equal(await page.inputValue("#companyName"), company);
  assert.equal(await page.inputValue("#fullName"), name);
  assert.equal(await page.inputValue("#phone"), "");
  await page.fill("#phone", contact);
  await page.check("#consent");
  await page.click("#submit");
  await ready();
  assert.equal(await page.locator('[data-do="logout"]').count(), 0);
  // Setup has one upload button; the sources are listed only after pressing it.
  await page.evaluate(() => { S.step = 0; location.hash = "#/bat-dau"; render(); });
  await page.waitForSelector('#main [data-do="uplpick"]');
  assert.equal(await page.locator('#main [data-do="upl"], #main .line.src').count(), 0);
  if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/${process.argv[2] ? "srv" : "html"}-${width}-step2.png`, fullPage: true});
  await page.click('#main [data-do="uplpick"]');
  assert.equal(await page.locator("#sheet .line.src").count(), await page.evaluate(() => used().length));
  if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/${process.argv[2] ? "srv" : "html"}-${width}-pick.png`});
  await page.locator('#sheet [data-do="upl"]').first().click();
  await page.waitForSelector("#sheet input[type=file]");
  await page.click("#sheet [data-x]");
  // The confirmation shows on the last upload step only. Closing there imports nothing.
  await page.evaluate(() => location.hash = "#/ket-noi");
  await page.click('[data-do="uplwin"]');
  await page.selectOption("#sheet [data-src-pick], #sheet [data-pick]", "bank");
  const csv = await page.evaluate(() => TPL.bank.join(",") + "\n" + TPL.bank.map(c => /ngày/i.test(c) ? "02/12/2026" : /tiền ra/i.test(c) ? "" : /tiền/i.test(c) ? "1000" : "TEST1").join(",") + "\n");
  await page.setInputFiles("#sheet input[type=file]", {name: "test.csv", mimeType: "text/csv", buffer: Buffer.from(csv)});
  for (let i = 0; i < 3 && !await page.locator("#sheet .fileok").count(); i++) {
    const at = await page.innerText("#sheet .wz");
    await page.click("#sheet [data-nx]:enabled");
    await page.waitForFunction(at => document.querySelector("#sheet .wz").innerText !== at || document.querySelector("#sheet .err:not([hidden])"), at);
  }
  assert.match(await page.innerText("#sheet .wz"), /3\/3/);
  assert.match(await page.innerText("#sheet .fileok"), /xác nhận file này của shop/);
  assert.match(await page.innerText("#sheet [data-nx]:enabled"), /^Nhập [1-9]/);
  if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/${process.argv[2] ? "srv" : "html"}-${width}-upload.png`});
  await page.click("#sheet [data-x]");
  await click("reset");
  await page.waitForSelector("#profile-form");
  assert.equal(await page.inputValue("#companyName"), "");
  assert.equal(await page.evaluate(k => sessionStorage.getItem(k), key), null);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`OK ${width}px ${contact}`);
}

(async () => {
  const browser = await chromium.launch({channel: "msedge", headless: true});
  try {
    await check(browser, 1366, "+84 912 345 678");
    await check(browser, 390, "0912 345 678");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
