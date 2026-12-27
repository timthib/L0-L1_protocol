import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// A static site. The raw-results file, if published, is public/data/results.json (gitignored until
// the study's lead decides to publish it); nothing else reaches the build from outside src/.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
  },
});
