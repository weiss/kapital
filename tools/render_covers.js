// Render the cover PNGs of an edition from tools/cover.html and
// <edition>/covers.json, one per variant in the colours of the jackets
// (<edition>/jackets.json), e.g. cover1.png and cover1-modern.png.
// Usage: node tools/render_covers.js editions/erstausgaben
const fs = require('fs');
const path = require('path');
const {chromium} = require('playwright');

const edition = path.resolve(process.argv[2] || 'editions/erstausgaben');
const fonts = path.join(
  path.dirname(require.resolve('@fontsource/crimson-pro/package.json')),
  'files');
const template = fs.readFileSync(path.join(__dirname, 'cover.html'), 'utf8');
const read = (f) => JSON.parse(fs.readFileSync(path.join(edition, f), 'utf8'));
const covers = read('covers.json');
const jackets = read('jackets.json');
const pick = (x, variant) => (typeof x === 'object' ? x[variant] : x);

(async () => {
  const browser = await chromium.launch();
  for (const [variant, colors] of Object.entries(jackets.colors)) {
    for (const [name, c] of Object.entries(covers.volumes)) {
      const ed = c.editor
        ? `<div class="ed"><i>Herausgegeben von</i> ${c.editor}</div>`
        : '';
      const html = template
        .replaceAll('{{FONTS}}', 'file://' + fonts)
        .replaceAll('{{BG}}', colors.bg)
        .replaceAll('{{FG}}', colors.fg)
        .replaceAll('{{ACCENT}}', colors.accent)
        .replace('{{SUB}}', pick(jackets.subtitle, variant))
        .replace('{{VOL}}', c.vol)
        .replace('{{BOOK}}', pick(c.book, variant))
        .replace('{{YEAR}}', c.year)
        .replace('{{SRC}}', pick(covers.src, variant))
        .replace('{{ED}}', ed);
      const file = variant ? name.replace('.png', `-${variant}.png`) : name;
      const tmp = path.join(edition, 'covers', '.cover.html');
      fs.writeFileSync(tmp, html);
      const page = await browser.newPage({viewport: {width: 1264, height: 1680}});
      await page.goto('file://' + tmp);
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({path: path.join(edition, 'covers', file)});
      await page.close();
      fs.unlinkSync(tmp);
      console.log(file);
    }
  }
  await browser.close();
})();
