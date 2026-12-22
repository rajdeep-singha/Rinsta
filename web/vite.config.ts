import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Settings come from web/.env (see .env.example). In development the browser
// talks to this server and /api is passed on to the backend.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react()],
    server: {
      port: Number(env.WEB_PORT) || 5173,
      proxy: {
        "/api": env.API_PROXY || "http://127.0.0.1:8000",
      },
    },
  };
});
