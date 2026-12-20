// Las cuatro capturas de la ficha, para una página de Playwright (la
// herramienta «run code» de su MCP, o `await shots(page)` en un script).
// Cambia LANG y OUT. Ver README.md.
async (page) => {
  const LANG = "es";                       // el mismo que ui_lang en settings.json
  const OUT = "docs/store/";
  const URL = "http://127.0.0.1:8990/watch/81234567?port=8978&clean=1";
  const app = () => page.frames().find((f) => f.url().includes(":8978"));
  const shot = (n) => page.screenshot({ path: `${OUT}screenshot-${n}-${LANG}.png` });
  const open = async () => {               // en pausa en «Vols venir a la platja amb nosaltres?»
    await page.goto(URL);
    await page.evaluate(() => { const v = document.getElementById("v"); v.muted = true; return v.play(); });
    await page.waitForTimeout(7000);       // lo que tarda asbplayer en mandar las líneas
    await page.evaluate(() => { const v = document.getElementById("v"); v.pause(); v.currentTime = 7.6; });
    await page.waitForTimeout(1500);
  };
  await page.setViewportSize({ width: 1280, height: 800 });

  await open();                            // 1: la línea y la ventana de una palabra
  const [x, y] = await app().evaluate(() => {
    const r = [...document.querySelectorAll("#overlay-ca .t")]
      .find((e) => e.textContent === "platja").getBoundingClientRect();
    return [r.x + r.width / 2, r.y + r.height / 2];
  });
  await page.mouse.move(x, y, { steps: 5 });
  await page.mouse.click(x, y);
  await page.waitForTimeout(9500);         // la primera traducción carga el modelo
  await shot(1);

  await page.keyboard.press("Shift+Q");    // 2: el editor, con el aviso ya ido
  await page.waitForTimeout(9000);
  await shot(2);

  await open();                            // 3: la barra de comprensión
  await page.mouse.move(640, 300);
  await page.mouse.move(640, 8, { steps: 8 });
  await page.waitForTimeout(1200);
  await shot(3);

  await open();                            // 4: la lista de frases
  await page.mouse.move(500, 250);
  await page.keyboard.press("g");
  await page.waitForTimeout(1500);
  await shot(4);
}
