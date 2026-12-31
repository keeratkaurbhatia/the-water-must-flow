import { readdir, readFile } from "node:fs/promises";
import { join, resolve } from "node:path";

const root = resolve(process.argv[2] ?? "web/dist");
const allowedHost = /https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?(?:[/?#"'\s]|$)/i;
const externalUrl = /https?:\/\/[^\s"'<>`)}\]]+/gi;
const binaryExtensions = new Set([".woff", ".woff2", ".ttf", ".otf", ".png", ".jpg", ".jpeg", ".webp", ".ico"]);
const runtimeExtensions = new Set([".html", ".js", ".css", ".json", ".svg", ".webmanifest"]);
// These are static namespace, diagnostic, and documentation strings bundled by React, MapLibre, and deck.gl.
const nonRequestReferences = [
  /^http:\/\/www\.w3\.org\/(?:1998\/Math\/MathML|XML\/1998\/namespace|1999\/xhtml|1999\/xlink|2000\/svg)$/i,
  /^https:\/\/reactjs\.org\/docs\/error-decoder\.html\?invariant=$/i,
  /^https:\/\/github\.com\/maplibre\/maplibre-gl-js\/blob\/v\d+\.\d+\.\d+\/LICENSE\.txt$/i,
  /^https:\/\/maplibre\.invalid\/$/i,
  /^https:\/\/wiki\.openstreetmap\.org\/wiki\/This_map_requires_WebGL$/i,
  /^https:\/\/maplibre\.org\/$/i,
  /^https:\/\/unpkg\.com\/@loaders\.gl(?:\/.*)?$/i,
  /^https:\/\/deck\.gl\/docs\/api-reference\/mapbox\/overview#compatibility$/i,
  /^https:\/\/en\.wikipedia\.org\/wiki\/.+$/i,
  /^https:\/\/www\.magnific\.com\/?$/i, // photo attribution link required by licence; clickable, never fetched
  /^https:\/\/www\.magnific\.com\/free-photo\/beautiful-sand-dunes-sahara-desert_27263837\.htm$/i,
  /^https:\/\/developers\.google\.com\/earth-engine\/datasets\/catalog\/(?:ECMWF_ERA5_LAND_DAILY_AGGR|WorldPop_GP_100m_pop)$/i,
  /^https:\/\/www\.openstreetmap\.org\/copyright$/i,
  /^https:\/\/censusindia\.gov\.in\/?$/i,
  /^https:\/\/surveyofindia\.gov\.in\/pages\/village-boundary-data-base-of-entire-india$/i,
];

async function* filesUnder(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) yield* filesUnder(path);
    else if (entry.isFile()) yield path;
  }
}

const violations = [];
for await (const path of filesUnder(root)) {
  const extension = path.slice(path.lastIndexOf(".")).toLowerCase();
  if (binaryExtensions.has(extension) || !runtimeExtensions.has(extension)) continue;
  const content = await readFile(path, "utf8");
  for (const match of content.matchAll(externalUrl)) {
    if (!allowedHost.test(match[0]) && !nonRequestReferences.some((pattern) => pattern.test(match[0]))) {
      violations.push(`${path}: ${match[0]}`);
    }
  }
}

if (violations.length) {
  console.error(`External URLs found in ${root}:\n${violations.join("\n")}`);
  process.exitCode = 1;
} else {
  console.log(`No unapproved external URL strings found in runtime assets under ${root}`);
}
