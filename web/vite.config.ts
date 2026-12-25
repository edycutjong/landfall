import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// No dev server: the UI is built to web/dist and served by the FastAPI process on PORT (3107) with the API.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },

});
