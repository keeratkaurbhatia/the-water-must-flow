import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  optimizeDeps: {
    exclude: ["maplibre-gl"],
  },
  server: {
    proxy: {
      "/meta": "http://127.0.0.1:8000",
      "/forecast": "http://127.0.0.1:8000",
      "/risk-grid": "http://127.0.0.1:8000",
      "/villages": "http://127.0.0.1:8000",
      "/route": "http://127.0.0.1:8000",
      "/dispatch": "http://127.0.0.1:8000",
      "/placement": "http://127.0.0.1:8000",
      "/backtest": "http://127.0.0.1:8000",
      "/integrity": "http://127.0.0.1:8000",
      "/mentat": "http://127.0.0.1:8000",
    },
  },
  test: { environment: "jsdom" },
});
