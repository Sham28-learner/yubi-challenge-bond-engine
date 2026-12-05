import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": "http://127.0.0.1:8000",
      "/version": "http://127.0.0.1:8000",
      "/schedule": "http://127.0.0.1:8000",
      "/price": "http://127.0.0.1:8000",
      "/yield": "http://127.0.0.1:8000",
      "/risk": "http://127.0.0.1:8000",
      "/curve": "http://127.0.0.1:8000",
      "/marketdata": "http://127.0.0.1:8000",
      "/elasticity": "http://127.0.0.1:8000",
      "/batch": "http://127.0.0.1:8000"
    }
  }
});
