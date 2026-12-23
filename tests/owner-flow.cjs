/* UI smoke test. Use only a local demo with the official dataset and ONLINE_ONLY=0. */
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");
const port = Number(process.env.OWNER_PORT || 8000);

async function check(browser, width) {
  const p = await browser.newPage({viewport:{width,height:850}});
  const errors = [], grants = [];
  p.on("pageerror",e=>errors.push(e.message));
  p.on("request",r=>{if(r.method()==="POST" && r.url().endsWith("/consent")) grants.push(r.url());});
  await p.route("https://**",r=>r.abort());
  p.setDefaultTimeout(7000);
  const go = async path=>{
    await p.evaluate(path=>location.hash="#/"+path,path);
    await p.waitForFunction(path=>route()[0]===path.split("/")[0],path);
    await p.waitForTimeout(100);
  };
  const click = s=>p.locator(s).first().click();
  const fits = async ()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),p.url());
  const shop = async value=>{
    await p.selectOption("[data-set=shop]",value);
    await p.waitForFunction(value=>S.shop===value&&!LIVE.busy(),value);
  };
  await p.goto("http://127.0.0.1:"+port+"/#/bat-dau");
  await p.fill("#companyName", "Organic Góc Bếp");
  await p.fill("#fullName", "Chủ shop demo");
  await p.fill("#phone", "0912345678");
  await p.check("#consent");
  await p.click("#submit");
  await p.waitForFunction(()=>!!window.LIVE && !!window.SHOP && !!window.API_BRIDGE.ok);
  await click("[data-do=next]");
  assert.match(await p.innerText("#main"),/59 đơn/);
  await click("[data-do=skip]");
  await p.waitForSelector(".balance");
  assert.equal(grants.length,0);
  assert.equal(await p.inputValue("[data-set=role]"),"own");
  await fits();
  await click("#head .cb");
  await p.waitForSelector(".cp:not([hidden])");
  await click("[data-c=close]");
  await click(".money-tiles [data-tab=wait]");
  await p.waitForSelector("#list");
  await p.fill("[data-set=q]","SHP-000003");
  await click("#list [data-go='ORD-00047']:visible");
  await p.waitForSelector(".case");
  assert.match(await p.innerText(".case"),/418,460/);
  await click(".evidence > details > summary"); await click(".evidence .fsrc > summary");
  assert.match(await p.innerText(".evidence"),/SHP-000003/);
  await go("don/ORD-02186");
  assert.match(await p.innerText("#main"),/0 VND/);
  assert.equal(await p.locator("[data-act=yes]").count(),0);
  await go("hom-nay");
  await shop("MCH-011");
  assert.match(await p.innerText(".refund"),/1,854,000.*[\s\S]*1,720,047/);
  assert.match(await p.innerText(".prog"),/0\/\d+ việc đã xong/);
  assert.equal(await p.locator(".prog .pgs button").count(),4);
  await click(".prog .pgs [data-wt=cho]");
  await p.waitForFunction(()=>route()[0]==="viec");
  await p.waitForSelector("#lane-cho");
  assert.equal(await p.locator(".work-lane").count(),4);
  assert(await p.locator("#lane-cho").evaluate(el=>{
    const lane=el.getBoundingClientRect(), board=el.parentElement.getBoundingClientRect();
    return lane.left>=board.left-1 && lane.right<=board.right+1;
  }));
  await fits();
  await go("hom-nay");
  assert.equal(await p.locator(".prog .pgf .btn").count(),1);
  assert(await p.evaluate(()=>{ // partners add up to the missing money that should reach the bank
    const rows=[...document.querySelectorAll(".debt tbody tr")], owed=whole().filter(o=>missingMoney(o)&&!atCounter(o)).reduce((t,o)=>t+openAmt(o),0);
    return rows.reduce((t,r)=>t+int(r.cells[2].textContent),0)===owed;
  }));
  await click(".prog .pgs [data-wt=lam]");
  await p.waitForSelector(".work-board");
  await go("hom-nay");
  assert.equal(await p.locator(".aibar").count(),0);
  await fits();
  await click(".money-tiles [data-tab=short]");
  await p.waitForSelector("#list");
  assert.equal(await p.locator("#list [data-go]:visible").count(),3);
  await go("hom-nay");
  await click(".refund");
  await p.waitForSelector("#list");
  assert.equal(await p.locator("#list [data-go]:visible").count(),2);
  await fits();
  await click("#list [data-go='ORD-00373']:visible");
  await p.waitForSelector(".case");
  assert.match(await p.innerText(".case"),/931,000/);
  assert.equal(await p.locator("[data-act=yes]").count(),2); // by default the owner may approve first
  await go("viec");
  assert(await p.locator("#lane-duyet .work-card").count()>0);
  assert.equal(await p.locator(".work-card").count(),await p.locator(".work-card .pic").count());
  await click(".work-heading [data-tab=apv]");
  await p.waitForSelector("#list");
  assert.equal(await p.getAttribute("[role=tab][data-tab=apv]","aria-selected"),"true");
  assert.equal(await p.locator("#list [data-go='ORD-00373']:visible").count(),1);
  assert(await p.evaluate(()=>[...document.querySelectorAll(".ordt tr")].every(r=>r.cells.length===document.querySelector(".ordt thead tr").cells.length)));
  assert(await p.evaluate(()=>inShop().filter(asking).every(o=>rowsNow().includes(o)) && rowsNow().every(asking)));
  await fits();
  await go("kenh");
  assert(await p.evaluate(()=>{const n=[...document.querySelector(".vlg").querySelectorAll("b")].map(b=>int(b.textContent));return n.length===3&&n.every((x,i)=>!i||n[i-1]>=x);}));
  await click(".chl .chr");
  assert.match(await p.innerText(".chl .on"),/EcomPay/);
  await fits();
  assert.equal(await p.locator("#nav [data-k=dong-tien]").count(),0);
  await go("hom-nay");
  assert(await p.evaluate(()=>{ // the channel table adds up to the money tiles
    const tile=i=>int(document.querySelectorAll(".money-tiles .tile b")[i].textContent), rows=[...document.querySelectorAll("table.cht:not(.debt) tbody tr")];
    const sum=i=>rows.reduce((t,r)=>t+int(r.cells[i].textContent),0);
    return rows.length===3 && sum(1)===tile(0) && sum(2)===int(document.querySelector(".money-tiles [data-tab=wait] b").textContent) && sum(3)===int(document.querySelector(".money-tiles [data-tab=short] b").textContent);
  }));
  await fits();
  await go("hom-nay");
  await shop("MCH-015");
  assert.match(await p.innerText(".balance"),/61 đơn/);
  assert.match(await p.textContent("#head .who"),/Chủ shop demo/);
  await click(".review-links [data-tab=mapping]");
  await p.waitForSelector("#list");
  await click("#list [data-go='ORD-00219']:visible");
  await p.waitForSelector(".case");
  assert.match(await p.innerText(".case"),/ORD-00220/);
  assert.match(await p.innerText(".case"),/178,000/);
  await fits();
  await go("don-hang");
  await p.fill("[data-set=q]","ORD-00220");
  await click("#list [data-go='ORD-00220']:visible");
  await p.waitForSelector(".case");
  assert.match(await p.innerText("#main"),/ORD-00219/);
  await go("don/ORD-00297");
  assert.match(await p.innerText(".case"),/khớp quỹ/);
  await fits();
  assert.deepEqual(errors,[]);
  await p.close();
  console.log("Owner flow passed at width",width);
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||"msedge"});
  try {for(const width of [1366,390,360]) await check(browser,width);}
  finally {await browser.close();}
})();
