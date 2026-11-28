import type { Config } from "@react-router/dev/config";

// No server: every page is built to plain HTML at build time, from web/data/*.json
export default {
  ssr: false,
  prerender: ["/", "/method"],
} satisfies Config;
