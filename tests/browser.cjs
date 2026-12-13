// Run against a synthetic, self-contained report in a fresh browser context.
const {chromium} = require("playwright-core");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({channel: process.env.WSC_BROWSER || "msedge"});
  try {
    const page = await browser.newPage({offline:true});
    page.setDefaultTimeout(5000);
    const errors = [];
    const requests = [];
    page.on("request", req => {
      if (req.url() !== pathToFileURL(process.argv[2]).href) requests.push(req.resourceType());
    });
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(pathToFileURL(process.argv[2]).href);
    assert.deepEqual(errors, []);
    assert.match(await page.innerText("#planPanel"), /60 GiB/);
    await page.click("#language");
    assert.equal(await page.getAttribute("html","lang"),"en");
    assert.doesNotMatch((await page.innerText("body")).replace("简体中文",""),/[一-鿿]/);
    assert.match(await page.innerText("#planBody"),/56\.06 GiB/);
    await page.selectOption("#strategy","conservative");
    assert.doesNotMatch(await page.innerText("#planBody"),/Downloads/);
    await page.selectOption("#strategy","deep");
    assert.match(await page.innerText("#planBody"),/66\.06 GiB/);
    await page.click("#theme");
    const theme = await page.getAttribute("body","class");
    await page.fill("#query","no such app");
    assert(await page.isVisible("#empty"));
    await page.click("#reset");
    assert(!(await page.isVisible("#empty")));
    await page.selectOption("#riskFilter","high");
    await page.selectOption("#trendDisk","D:");
    await page.locator("#branches [data-node]").first().click();
    await page.click("#homeMap");
    for (const width of [390,1280]) {
      await page.setViewportSize({width,height:840});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    }
    assert.deepEqual(errors, []);
    await page.click("#language");
    assert.equal(await page.inputValue("#strategy"),"deep");
    assert.equal(await page.getAttribute("body","class"),theme);
    assert.match(await page.innerText("#planBody"),/预计/);
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, []);
    console.log("Offline browser interactions passed without external requests");
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
