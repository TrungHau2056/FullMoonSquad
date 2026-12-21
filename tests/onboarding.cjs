// node tests/onboarding.cjs [http://127.0.0.1:8000/]
// Use a disposable local demo database for the API run, which includes demo reset.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

const url = new URL(process.argv[2] || pathToFileURL("ui/index.html"));
const live = url.protocol !== "file:";
if (live) assert(["localhost", "127.0.0.1"].includes(url.hostname));
const key = "fms.demoMerchantProfile.v1";

async function check(browser, width, role) {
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
  const email = "an@example.com";
  const account = role === "accountant" ? "acc" : "own";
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
  assert.equal(await page.locator('[name="role"]').count(), 2);
  assert.equal(await page.locator("input:checked").count(), 0);
  assert(await page.isDisabled("#submit"));
  await page.check("#consent");
  await page.click("#submit");
  assert(await page.isVisible("#profile-form"));
  await page.fill("#companyName", "   ");
  await page.fill("#fullName", name);
  await page.check(`input[value="${role}"]`);
  await page.fill("#email", "invalid-email");
  await page.click("#submit");
  assert(await page.isVisible("#profile-form"));
  assert(await page.locator("#email").evaluate(el => el.validity.typeMismatch));
  await page.fill("#email", email);
  await page.click("#submit");
  await page.waitForSelector("#error");
  assert.deepEqual(requests, []);
  await page.fill("#companyName", " " + company + " ");
  await page.click("#submit");
  await ready();
  assert.match(await page.textContent(".obh"), /2\/3/);
  await click("prev");
  assert.equal(await page.inputValue("#companyName"), company);
  assert.equal(await page.inputValue("#email"), email);
  assert(await page.isDisabled("#submit"));
  await page.check("#consent");
  await page.click("#submit");
  if (!live) await click("allon");
  await click("next");
  assert.match(await page.textContent(".obh"), /3\/3/);
  await click("first");
  if (!live) await click("finish");
  await page.waitForFunction(() => location.hash === "#/hom-nay");
  await page.waitForSelector('[data-set="role"]');
  assert.equal(await page.inputValue('[data-set="role"]'), account);
  assert.equal((await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)), key)).role, role);
  assert.equal((await page.evaluate(k => JSON.parse(sessionStorage.getItem(k)), key)).email, email);
  assert(!requests.some(([method, path]) => method === "POST" && path.endsWith("/consent")));
  assert(!JSON.stringify(requests).includes(name));
  assert(!JSON.stringify(requests).includes(company));
  assert(!JSON.stringify(requests).includes(email));
  await page.reload();
  await ready();
  assert.equal(await page.inputValue('[data-set="role"]'), account);
  await page.evaluate(k => {
    const profile = JSON.parse(sessionStorage.getItem(k));
    delete profile.email;
    sessionStorage.setItem(k, JSON.stringify(profile));
  }, key);
  await page.reload();
  await page.waitForSelector("#profile-form");
  assert(!await page.isVisible("#head .shop"));
  assert.equal(await page.inputValue("#companyName"), company);
  assert.equal(await page.inputValue("#fullName"), name);
  assert.equal(await page.inputValue("#email"), "");
  await page.fill("#email", email);
  await page.check(`input[value="${role}"]`);
  await page.check("#consent");
  await page.click("#submit");
  await ready();
  await click("reset");
  await page.waitForSelector("#profile-form");
  assert.equal(await page.inputValue("#companyName"), "");
  assert.equal(await page.evaluate(k => sessionStorage.getItem(k), key), null);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`OK ${width}px ${role}`);
}

(async () => {
  const browser = await chromium.launch({channel: "msedge", headless: true});
  try {
    await check(browser, 1366, "owner");
    await check(browser, 390, "accountant");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
