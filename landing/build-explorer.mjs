// Package the shared Explorer with a static provider. Never copy the local API client.
import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";
const assets = new URL(
  "../changelogmanager/workspace_assets/",
  import.meta.url,
);
const output = new URL("./public/explorer/", import.meta.url);
await mkdir(output, { recursive: true });
for (const name of ["app.css", "app.js"]) {
  await copyFile(new URL(name, assets), new URL(name, output));
}
await copyFile(
  new URL("./explorer-demo.mjs", import.meta.url),
  new URL("provider.js", output),
);
const template = await readFile(new URL("index.html", assets), "utf8");
const policy = `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; connect-src 'none'; form-action 'none'; base-uri 'none'; object-src 'none'">`;
await writeFile(
  new URL("index.html", output),
  template.replace("<head>", "<head>\n    " + policy),
  "utf8",
);
