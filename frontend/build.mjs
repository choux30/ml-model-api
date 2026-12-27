import { build } from "esbuild";
import fs from "node:fs";
fs.mkdirSync("dist", { recursive: true });
const code = (
  await build({
    entryPoints: ["src/main.tsx"],
    bundle: true,
    write: false,
    minify: true,
    define: { "process.env.NODE_ENV": '"production"' },
  })
).outputFiles[0].text;
const render = (snapshot) =>
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Caliber | Model operations</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>${fs.readFileSync("src/style.css")}</style></head><body><div id="root">Loading Caliber…</div><script>window.SNAPSHOT=${snapshot.replaceAll("<", "\\u003c")}</script><script>${code.replaceAll("</script", "<\\/script")}</script></body></html>`;
fs.writeFileSync("dist/index.html", render("null"));
if (fs.existsSync("../backend/var/console.json"))
  fs.writeFileSync(
    "dist/Caliber.html",
    render(fs.readFileSync("../backend/var/console.json", "utf8")),
  );
