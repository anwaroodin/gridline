import type { Config } from "@react-router/dev/config";

// No server: every page is built to plain HTML at build time, from web/data/*.json. The
// project pages fetch web/public/data/*.json in the browser.
export default {
  ssr: false,
  prerender: ["/", "/projects", "/project", "/method"],
} satisfies Config;
