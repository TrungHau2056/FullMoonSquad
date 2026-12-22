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
  const register = async who => {
    await page.fill('#register [name="phone"]', who);
    await page.fill('#register [name="password"]', "matkhau123");
    await page.click("#register .continue");
  };
  await page.waitForSelector("#register");
  assert(!await page.isVisible("#profile-form"));
  await register("an@example.com"); // a phone number is required, not an email
  assert.match(await page.innerText("#register .error"), /10 số/);
  await page.fill('#register [name="phone"]', contact);
  await page.fill('#register [name="password"]', "ngan1");
  await page.click("#register .continue");
  assert.match(await page.innerText("#register .error"), /8 ký tự/);
  await page.click("#register .eye");
  assert.equal(await page.getAttribute('#register [name="password"]', "type"), "text");
  await register(contact);
  await page.waitForSelector("#profile-form");
  assert.equal(await page.locator('[name="role"]').count(), 0); // whoever registers is the owner
  assert.equal(await page.locator("input:checked").count(), 0);
  assert(await page.isDisabled("#submit"));
  await page.click("#sample");
  assert.equal(await page.inputValue("#companyName"), "Organic Góc Bếp");
  assert.equal(await page.inputValue("#fullName"), "Hoàng Nam");
  assert(!await page.isChecked("#consent")); // the sample never accepts the terms
  assert(await page.isDisabled("#submit"));
  await page.fill("#companyName", "");
  await page.check("#consent");
  await page.click("#submit");
  assert(await page.isVisible("#profile-form"));
  await page.fill("#companyName", "   ");
  await page.fill("#fullName", name);
  await page.click("#submit");
  await page.waitForSelector("#error");
  assert.deepEqual(requests, []);
  await page.fill("#companyName", " " + company + " ");
  await page.click("#submit");
  await ready();
  assert.match(await page.textContent(".obh"), /2\/3/);
  await click("prev");
  assert.equal(await page.inputValue("#companyName"), company);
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
  if (!live) assert.deepEqual(requests, []); // the server version records the consent given at registration
  assert(!JSON.stringify(requests).includes(name));
  assert(!JSON.stringify(requests).includes(company));
  assert(!JSON.stringify(requests).includes(saved));
  assert(!await page.evaluate(() => JSON.stringify(sessionStorage)).then(s => s.includes("matkhau123"))); // the password is never kept
  await page.reload();
  await ready();
  assert.equal(await page.inputValue('[data-set="role"]'), "own");
  await page.evaluate(k => {
    const profile = JSON.parse(sessionStorage.getItem(k));
    delete profile.email; delete profile.phone;
    sessionStorage.setItem(k, JSON.stringify(profile));
  }, key);
  await page.reload();
  await page.waitForSelector("#register");
  await page.evaluate(k => sessionStorage.removeItem(k), "fms.demoAccounts.v1");
  await page.reload();
  await register(contact);
  await page.waitForSelector("#profile-form");
  assert(!await page.isVisible("#head .shop"));
  assert.equal(await page.inputValue("#companyName"), company);
  assert.equal(await page.inputValue("#fullName"), name);
  await page.check("#consent");
  await page.click("#submit");
  await ready();
  // Sign out and in again without registering; an invited accountant signs in with the role the owner chose.
  const signIn = async who => {
    await page.evaluate(() => CMD.logout());
    await page.waitForSelector("#login");
    await page.fill('#login [name="contact"]', who);
    await page.fill('#login [name="password"]', "matkhau123");
    await page.click("#login .continue");
  };
  await signIn("0999999999");
  assert.match(await page.innerText("#login .error"), /Chưa có tài khoản/);
  await page.fill('#login [name="contact"]', contact);
  await page.click("#login .continue");
  await page.waitForFunction(() => route()[0] !== "dang-nhap");
  await page.waitForSelector("#head .shop"); // the address changes before the page is drawn
  await ready();
  await page.evaluate(() => inviteLogin("Lê Thu Kế", "+84 987 654 321", "acc"));
  await signIn("0987654321");
  await page.waitForFunction(() => route()[0] !== "dang-nhap");
  await page.waitForSelector("#head .shop"); // the address changes before the page is drawn
  assert.equal(await page.inputValue('[data-set="role"]'), "acc");
  assert.equal(await page.textContent("#head summary b"), "Lê Thu Kế");
  await page.evaluate(() => CMD.logout());
  await page.reload(); // still signed out
  await page.waitForSelector("#login");
  await page.click("#login [data-to]");
  await register(contact);
  assert.match(await page.innerText("#register .error"), /đã có tài khoản/);
  await page.click("#register [data-to]");
  await page.fill('#login [name="contact"]', contact);
  await page.fill('#login [name="password"]', "matkhau123");
  await page.click("#login .continue");
  await ready();
  await click("reset");
  await page.waitForSelector("#register");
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
