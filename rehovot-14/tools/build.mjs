/* Packs src/ into one file, index.html, that works from any web server or straight from disk. */
import { readFileSync, writeFileSync } from "node:fs";

const root = new URL("../", import.meta.url);
const read = (name, as = "utf8") => readFileSync(new URL(name, root), as);

const fonts = [["latin", "U+0000-058F, U+0600-FFFF"], ["hebrew", "U+0590-05FF, U+200F, U+20AA, U+FB1D-FB4F"]].map(([script, range]) =>
  `@font-face{font-family:Rubik;font-weight:300 900;font-display:swap;unicode-range:${range};src:url(data:font/woff2;base64,${read(`src/fonts/rubik-${script}-wght-normal.woff2`, "base64")}) format("woff2")}`);

/* Inside a script element, "</" would end it early. */
const json = (name) => JSON.stringify(JSON.parse(read(name))).replaceAll("</", "<\\/");

const parts = {
  "/*{{style}}*/": fonts.join("\n") + "\n" + read("src/style.css"),
  "{{route}}": json("src/data/route.json"),
  "{{pace}}": json("src/data/pace.json"),
  "{{streets}}": json("src/data/streets.json"),
  "/*{{script}}*/": ["engine", "feed", "dial", "map", "app"].map((name) => read(`src/${name}.js`)).join("\n"),
};

let page = read("src/page.html");
for (const [slot, content] of Object.entries(parts)) {
  if (page.split(slot).length !== 2) throw new Error(`page.html should contain ${slot} exactly once`);
  page = page.replace(slot, () => content);
}
writeFileSync(new URL("index.html", root), page);
console.log(`index.html, ${Math.round(Buffer.byteLength(page) / 1024)} KB`);
