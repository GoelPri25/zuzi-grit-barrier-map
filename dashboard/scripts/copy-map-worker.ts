/**
 * MapLibre 6 runs map work in a web worker loaded from a separate file.
 * Next renames bundled chunks, so MapLibre cannot find it on its own.
 * This copies the worker into public/ (served at /maplibre/...) before
 * dev and build. FacilityMap points MapLibre at it with setWorkerUrl().
 */
import { copyFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const src = join("node_modules", "maplibre-gl", "dist", "maplibre-gl-worker.mjs");
const outDir = join("public", "maplibre");
mkdirSync(outDir, { recursive: true });
copyFileSync(src, join(outDir, "maplibre-gl-worker.mjs"));
