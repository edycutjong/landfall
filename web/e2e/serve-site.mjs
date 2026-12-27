// Serves ../site under /landfall/ the way GitHub Pages does (a missing file is a 404, never the index page), and the
// author's results site (make real-site, kept outside the repo) under /real/ when it exists.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";
import { REAL_SITE } from "./real-site.mjs";

const roots = { landfall: resolve(import.meta.dirname, "../../site"), real: REAL_SITE };
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2" };

createServer(async (req, res) => {
  const path = decodeURIComponent(new URL(req.url, "http://localhost").pathname);
  const [, site, rest] = /^\/(landfall|real)(\/.*)$/.exec(path) ?? [];
  const root = roots[site];
  const file = root && resolve(root, `.${rest.replace(/\/$/, "/index.html")}`);
  try {
    if (!file?.startsWith(root + sep)) throw new Error("outside the site");
    const body = await readFile(file);
    res.writeHead(200, { "content-type": types[extname(file)] ?? "application/octet-stream" }).end(body);
  } catch {
    res.writeHead(404, { "content-type": "text/html" }).end("<h1>404</h1>");
  }
}).listen(4173, "127.0.0.1", () => console.log("site ready on http://127.0.0.1:4173/landfall/"));
