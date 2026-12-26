// Serves ../site under /landfall/ the way GitHub Pages does (a missing file is a 404, never the index page).
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";

const root = resolve(import.meta.dirname, "../../site");
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2" };

createServer(async (req, res) => {
  const path = decodeURIComponent(new URL(req.url, "http://localhost").pathname);
  const file = resolve(root, `.${path.replace(/^\/landfall/, "").replace(/\/$/, "/index.html")}`);
  try {
    if (!path.startsWith("/landfall/") || !file.startsWith(root + sep)) throw new Error("outside the site");
    const body = await readFile(file);
    res.writeHead(200, { "content-type": types[extname(file)] ?? "application/octet-stream" }).end(body);
  } catch {
    res.writeHead(404, { "content-type": "text/html" }).end("<h1>404</h1>");
  }
}).listen(4173, "127.0.0.1", () => console.log("site ready on http://127.0.0.1:4173/landfall/"));
