/* Tuổi nợ, gợi ý đơn trùng số tiền, khóa kỳ đối soát. Chạy trên server thật (AI giả lập, không dùng database chung):
   OWNER_PORT=8051 node tests/period-credits.cjs */
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");
const base = `http://127.0.0.1:${process.env.OWNER_PORT || 8018}/`, OUT = process.env.OUT;
(async () => {
  const b = await chromium.launch({channel: process.env.BROWSER_CHANNEL || "chrome"});
  try {
    const p = await b.newPage({viewport: {width: 1366, height: 900}}), errors = [];
    p.setDefaultTimeout(8000); p.on("pageerror", e => errors.push(e.message));
    const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(250); };
    const text = s => p.locator(s).first().innerText();
    const shot = async n => { if (OUT) await p.screenshot({path: `${OUT}/k_${n}.png`}); };
    const fits = async n => assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `tràn ngang: ${n}`);
    const idle = () => p.waitForFunction(() => !document.querySelector("#sheet").open && !LIVE.busy(), null, {timeout: 15000});
    await p.goto(base + "#/bat-dau");
    await p.click("#sample"); await p.check("#consent"); await p.click("#submit");
    await p.waitForFunction(() => window.LIVE && window.API_BRIDGE?.ok && !API_BRIDGE.hold);
    await p.waitForTimeout(400);

    // tuổi nợ: các cột cộng lại bằng số chưa nhận, tổng bằng ô Chưa nhận ở Tổng quan
    await go("#/hom-nay");
    const sums = await p.evaluate(() => [...document.querySelectorAll(".debt tbody tr, .debt tfoot tr")].map(r => [...r.cells].slice(2).map(c => int(c.textContent))));
    assert(sums.length > 2 && sums.every(([all, ...parts]) => all === parts.reduce((x, y) => x + y, 0)));
    assert.equal(sums.at(-1)[0], sums.slice(0, -1).reduce((t, r) => t + r[0], 0));
    await p.locator(".debt").scrollIntoViewIfNeeded(); await shot("age"); await fits("tuổi nợ");

    // nhập sao kê có một khoản không ghi mã đơn
    await go("#/don-hang");
    assert.equal(await p.locator("#credits").count(), 0);
    await go("#/ket-noi");
    await p.click('[data-do="uplwin"]');
    await p.selectOption("#sheet [data-pick]", "bank");
    const csv = await p.evaluate(() => TPL.bank.join(",") + "\n01/12/2026,743.510,,GHN CHUYEN TIEN COD,FT-A1\n01/12/2026,99.123,,NGUYEN VAN B CK,FT-A2\n");
    await p.setInputFiles("#sheet input[type=file]", {name: "sk.csv", mimeType: "text/csv", buffer: Buffer.from(csv)});
    await p.click("#sheet [data-nx]:enabled");
    await p.waitForSelector("#sheet .fileok");
    await p.click("#sheet [data-nx]:enabled");
    await idle();
    await go("#/don-hang"); await p.waitForSelector("#credits");
    assert.match(await text("#credits"), /2 khoản[\s\S]*GHN CHUYEN TIEN COD[\s\S]*743,510[\s\S]*ORD-00710[\s\S]*Không có đơn nào thiếu đúng số tiền này/);
    await shot("credits"); await fits("gợi ý");
    await p.setViewportSize({width: 390, height: 844}); await p.waitForTimeout(150); await fits("gợi ý, điện thoại"); await shot("credits_m");
    await go("#/hom-nay"); await fits("tuổi nợ, điện thoại"); await p.locator(".debt").scrollIntoViewIfNeeded(); await shot("age_m");
    await p.setViewportSize({width: 1366, height: 900});

    // gắn từ trang đơn, đơn đủ tiền; rồi gỡ và gắn lại
    await go("#/don/ORD-00710");
    assert.match(await text(".g2"), /Tiền về trùng số tiền/); await shot("order");
    const link = async () => { await p.click('[data-do="crlink"][data-k="ORD-00710"]'); await p.waitForSelector("#sheet form"); await shot("link"); await p.click("#sheet form button.p"); await p.waitForFunction(() => byId("ORD-00710").state === "ok"); await idle(); };
    await link();
    await go("#/don-hang");
    await p.locator("#credits summary").click();
    await p.click('[data-do="crunlink"]'); await p.waitForFunction(() => openAmt(byId("ORD-00710")) === 743510); await idle();
    await link();

    // khóa kỳ
    await go("#/he-thong"); await p.click('[data-t="lock"]');
    assert.match(await text(".main"), /Chưa khóa kỳ nào/);
    await p.click('[data-do="lock"]'); await p.waitForSelector("#lprev dl"); await shot("lockform");
    await p.fill('#sheet [name="d"]', "2026-09-30"); await p.waitForTimeout(900);
    await p.click("#sheet form button.p"); await p.waitForSelector('[data-do="unlock"]'); await idle();
    assert.match(await text(".main"), /30\/09\/2026/); await shot("locked"); await fits("khóa kỳ");
    await p.setViewportSize({width: 390, height: 844}); await p.waitForTimeout(150); await fits("khóa kỳ, điện thoại"); await shot("locked_m");
    await p.setViewportSize({width: 1366, height: 900});
    await go("#/hom-nay"); assert.match(await text(".main"), /Đã khóa kỳ đến 30\/09\/2026/);
    await go("#/don/ORD-00047"); assert.match(await text("h1"), /Kỳ đã khóa/);
    await go("#/ket-noi"); await p.click('[data-do="run"]');
    assert.equal(await p.locator('#sheet input[type="date"]').first().getAttribute("min"), "2026-10-01");
    await p.keyboard.press("Escape");
    // kế toán không mở khóa được, chủ shop mở phải ghi lý do
    await p.selectOption('[data-set="role"]', "acc"); await p.waitForTimeout(300);
    await go("#/he-thong"); await p.click('[data-t="lock"]');
    assert.equal(await p.locator('[data-do="unlock"]').count(), 0);
    await p.selectOption('[data-set="role"]', "own"); await p.waitForTimeout(300);
    await go("#/he-thong"); await p.click('[data-t="lock"]');
    await p.click('[data-do="unlock"]'); await p.fill('#sheet [name="r"]', "Bổ sung sao kê tháng 9");
    await p.click("#sheet form button.p"); await p.waitForSelector('[data-do="unlock"]', {state: "detached"}); await idle();
    assert.match(await text(".main"), /Chưa khóa kỳ nào/);
    await p.click('[data-t="log"]'); await p.waitForTimeout(200);
    const log = await text(".main"); await shot("log");
    for (const w of ["Gắn tiền vào đơn", "Gỡ tiền khỏi đơn", "Khóa kỳ đối soát", "Mở khóa kỳ đối soát", "Bổ sung sao kê tháng 9"]) assert(log.includes(w), w);
    assert.deepEqual(errors, []);
    console.log("OK tuổi nợ, gợi ý đơn trùng số tiền, khóa kỳ");
  } finally { await b.close(); }
})().catch(e => { console.error(String(e.stack || e).slice(0, 900)); process.exitCode = 1; });
