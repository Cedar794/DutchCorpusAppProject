// Keep hashed assets from previous builds for already-open tabs; switch HTML last.
import { cp, mkdir, rename } from "node:fs/promises";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../", import.meta.url));
await mkdir(root + "site/assets/app", { recursive: true });
await cp(root + "dist/assets", root + "site/assets", { recursive: true });
await cp(root + "dist/index.html", root + "site/index.html.next");
await rename(root + "site/index.html.next", root + "site/index.html");
console.log("Published production build to frontend/site");
