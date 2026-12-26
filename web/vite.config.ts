import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const SITE = "https://edycutjong.github.io/landfall/";

/** Hosted demo only: the boot preloads point at the saved answers, and link previews get an image. */
const staticPage = (base: string): Plugin => ({
  name: "landfall-static-page",
  transformIndexHtml: {
    order: "post",
    handler: (html) =>
      html
        .replace(/href="[^"]*?\/api\/([a-z/]+)"/g, (_, name: string) => `href="${base}api/${name}.json"`)
        .replace("</head>", `  <meta property="og:url" content="${SITE}" />\n    <meta property="og:image" content="${SITE}og-image.png" />\n    <meta name="twitter:card" content="summary_large_image" />\n  </head>`),
  },
});

// No dev server: the UI is built to web/dist and served by the FastAPI process on PORT (3107) with the API.
// `vite build --mode static` builds the hosted demo instead (invented data, no server) into ../site: see `make site`.
export default defineConfig(({ mode }) => {
  const hosted = mode === "static";
  const base = hosted ? "/landfall/" : "/";
  return {
    plugins: [react(), ...(hosted ? [staticPage(base)] : [])],
    base,
    build: { outDir: hosted ? "../site" : "dist", emptyOutDir: true, sourcemap: false },
  };
});
