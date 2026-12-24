import fs from "node:fs";
import path from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const DATA_FILES = ["live.json", "results.json", "search.json"] as const;
const EMPTY_SAMPLE = "\0empty-sample-fixture";

function monitorData(): Plugin {
  const dataDir = path.resolve(__dirname, "data");
  return {
    name: "monitor-data-files",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = req.url?.split("?")[0] ?? "";
        const name = DATA_FILES.find((entry) => url === `/data/${entry}`);
        if (!name) {
          next();
          return;
        }
        const file = path.join(dataDir, name);
        if (!fs.existsSync(file)) {
          res.statusCode = 404;
          res.end("not published");
          return;
        }
        res.setHeader("Content-Type", "application/json; charset=utf-8");
        fs.createReadStream(file).pipe(res);
      });
    },
    generateBundle() {
      for (const name of DATA_FILES) {
        const file = path.join(dataDir, name);
        if (!fs.existsSync(file)) {
          continue;
        }
        this.emitFile({
          type: "asset",
          fileName: `data/${name}`,
          source: fs.readFileSync(file),
        });
      }
    },
  };
}

/** The sample fixture is a dev aid. A production build never receives its bytes. */
function stripSampleFixture(build: boolean): Plugin {
  return {
    name: "strip-sample-fixture",
    enforce: "pre",
    resolveId(source) {
      if (!build) {
        return null;
      }
      if (source.includes("results.sample.json")) {
        return EMPTY_SAMPLE;
      }
      return null;
    },
    load(id) {
      if (id === EMPTY_SAMPLE) {
        return "export default null";
      }
      return null;
    },
  };
}

export default defineConfig(({ command }) => ({
  plugins: [stripSampleFixture(command === "build"), react(), monitorData()],
  server: {
    host: "127.0.0.1",
    port: 5173,
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
  },
}));
