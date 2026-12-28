// The four screenshots of the store listing, for a Playwright page (the "run
// code" tool of its MCP, or `await shots(page)` in a script).
// Change LANG and OUT. See README.md.
async (page) => {
  const LANG = "es";                       // the same as ui_lang in settings.json
  const OUT = "docs/store/";
  const URL = "http://127.0.0.1:8990/watch/81234567?port=8978&clean=1";
  const app = () => page.frames().find((f) => f.url().includes(":8978"));
  const shot = (n) => page.screenshot({ path: `${OUT}screenshot-${n}-${LANG}.png` });
  const open = async () => {               // paused at «Vols venir a la platja amb nosaltres?»
    await page.goto(URL);
    await page.evaluate(() => { const v = document.getElementById("v"); v.muted = true; return v.play(); });
    await page.waitForTimeout(7000);       // how long asbplayer takes to send the lines
    await page.evaluate(() => { const v = document.getElementById("v"); v.pause(); v.currentTime = 7.6; });
    await page.waitForTimeout(1500);
  };
  await page.setViewportSize({ width: 1280, height: 800 });

  await open();                            // 1: the line and a word popup
  const [x, y] = await app().evaluate(() => {
    const r = [...document.querySelectorAll("#overlay-ca .t")]
      .find((e) => e.textContent === "platja").getBoundingClientRect();
    return [r.x + r.width / 2, r.y + r.height / 2];
  });
  await page.mouse.move(x, y, { steps: 5 });
  await page.mouse.click(x, y);
  await page.waitForTimeout(9500);         // the first translation loads the model
  await shot(1);

  await page.keyboard.press("Shift+Q");    // 2: the editor, with the notice already gone
  await page.waitForTimeout(9000);
  await shot(2);

  await open();                            // 3: the comprehension bar
  await page.mouse.move(640, 300);
  await page.mouse.move(640, 8, { steps: 8 });
  await page.waitForTimeout(1200);
  await shot(3);

  await open();                            // 4: the sentence list
  await page.mouse.move(500, 250);
  await page.keyboard.press("g");
  await page.waitForTimeout(1500);
  await shot(4);
}
