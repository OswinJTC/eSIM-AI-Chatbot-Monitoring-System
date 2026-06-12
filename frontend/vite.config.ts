import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/auth": "http://api-gateway:8000",
      "/chat": "http://api-gateway:8000",
      "/user": "http://api-gateway:8000",
      "/esim": "http://api-gateway:8000",
      "/orders": "http://api-gateway:8000",
      "/marketplace": "http://api-gateway:8000",
      "/support": "http://api-gateway:8000",
      "/conversations": "http://api-gateway:8000",
      "/admin": "http://api-gateway:8000",
      "/kairo": "http://api-gateway:8000",
    },
  },
});
