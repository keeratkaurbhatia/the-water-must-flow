// Local-only visual underlay from the manifest-verified Survey of India archive.
// The source licence is not cleared for redistribution; keep the PNG out of git.
import { createHash } from "node:crypto";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { deflateSync } from "node:zlib";
import { resolve } from "node:path";

const source = process.argv[2];
if (!source) throw new Error("Usage: node tools/build_rajasthan_underlay.mjs PATH_TO_RAJASTHAN.zip");
const archive = readFileSync(source);
const manifest = JSON.parse(readFileSync("data/MANIFEST.json", "utf8"));
const entry = manifest.entries.find((row) => row.path === "data/raw/RAJASTHAN.zip");
if (!entry || createHash("sha256").update(archive).digest("hex") !== entry.sha256) {
  throw new Error("Rajasthan archive does not match data/MANIFEST.json");
}
const extracted = spawnSync("tar", ["-xOf", resolve(source), "RAJASTHAN.shp"], {
  maxBuffer: 400 * 1024 * 1024,
});
if (extracted.status !== 0) throw new Error(`Archive extraction failed: ${extracted.stderr}`);
const shp = extracted.stdout;
if (shp.readInt32LE(32) !== 15) throw new Error("Expected PolygonZ village boundaries");

// LCC_WGS84 parameters are read from RAJASTHAN.prj in the verified archive.
const rad = Math.PI / 180;
const a = 6378137;
const e = Math.sqrt(1 - (1 - 1 / 298.257223563) ** 2);
const lon0 = 80 * rad, lat0 = 24 * rad, lat1 = 12.472944 * rad, lat2 = 35.172806 * rad;
const m = (p) => Math.cos(p) / Math.sqrt(1 - e * e * Math.sin(p) ** 2);
const t = (p) => Math.tan(Math.PI / 4 - p / 2) / ((1 - e * Math.sin(p)) / (1 + e * Math.sin(p))) ** (e / 2);
const n = Math.log(m(lat1) / m(lat2)) / Math.log(t(lat1) / t(lat2));
const f = m(lat1) / (n * t(lat1) ** n);
const rho0 = a * f * t(lat0) ** n;
function inverse(x, y) {
  const dx = x - 4000000, dy = rho0 - (y - 4000000);
  const tt = (Math.hypot(dx, dy) / (a * f)) ** (1 / n);
  let lat = Math.PI / 2 - 2 * Math.atan(tt);
  for (let k = 0; k < 4; k++) {
    lat = Math.PI / 2 - 2 * Math.atan(tt * ((1 - e * Math.sin(lat)) / (1 + e * Math.sin(lat))) ** (e / 2));
  }
  return [((lon0 + Math.atan2(dx, dy) / n) / rad), lat / rad];
}

const west = 68, east = 79, south = 23, north = 31;
const width = 1100, height = 800;
const mask = new Uint8Array(width * height);
function paint(rings) {
  let lowest = height, highest = 0;
  for (const ring of rings) for (const point of ring) {
    lowest = Math.min(lowest, point[1]); highest = Math.max(highest, point[1]);
  }
  const minY = Math.max(0, Math.floor(lowest));
  const maxY = Math.min(height - 1, Math.ceil(highest));
  for (let y = minY; y <= maxY; y++) {
    const cuts = [];
    const line = y + 0.5;
    for (const ring of rings) {
      for (let i = 0; i < ring.length; i++) {
        const p = ring[i], q = ring[(i + 1) % ring.length];
        if ((p[1] <= line && q[1] > line) || (q[1] <= line && p[1] > line)) {
          cuts.push(p[0] + (line - p[1]) * (q[0] - p[0]) / (q[1] - p[1]));
        }
      }
    }
    cuts.sort((x, y) => x - y);
    for (let i = 0; i + 1 < cuts.length; i += 2) {
      const left = Math.max(0, Math.ceil(cuts[i]));
      const right = Math.min(width - 1, Math.floor(cuts[i + 1]));
      if (right >= left) mask.fill(1, y * width + left, y * width + right + 1);
    }
  }
}
let records = 0;
for (let offset = 100; offset + 8 < shp.length;) {
  const size = shp.readInt32BE(offset + 4) * 2;
  const start = offset + 8;
  offset = start + size;
  if (size < 44 || shp.readInt32LE(start) !== 15) continue;
  const count = shp.readInt32LE(start + 36), points = shp.readInt32LE(start + 40);
  const pointStart = start + 44 + count * 4;
  if (count < 1 || points < 3 || pointStart + points * 16 > offset) continue;
  const rings = [];
  for (let part = 0; part < count; part++) {
    const first = shp.readInt32LE(start + 44 + part * 4);
    const last = part + 1 < count ? shp.readInt32LE(start + 44 + (part + 1) * 4) : points;
    const ring = [];
    for (let i = first; i < last; i++) {
      const at = pointStart + i * 16;
      const [lon, lat] = inverse(shp.readDoubleLE(at), shp.readDoubleLE(at + 8));
      ring.push([(lon - west) / (east - west) * width, (north - lat) / (north - south) * height]);
    }
    if (ring.length >= 3) rings.push(ring);
  }
  if (rings.length) paint(rings);
  records++;
}

const pixels = Buffer.alloc((width * 4 + 1) * height);
const tokens = readFileSync("web/src/styles/tokens.css", "utf8");
const color = (name) => {
  const hex = tokens.match(new RegExp(`--${name}:\\s*#([0-9a-f]{6})`, "i"))?.[1];
  if (!hex) throw new Error(`Missing colour token ${name}`);
  return [0, 2, 4].map((at) => parseInt(hex.slice(at, at + 2), 16));
};
const land = color("map-land"), border = color("map-edge");
for (let y = 0; y < height; y++) {
  const row = y * (width * 4 + 1);
  for (let x = 0; x < width; x++) {
    if (!mask[y * width + x]) continue;
    const edge = x === 0 || y === 0 || x === width - 1 || y === height - 1 ||
      !mask[y * width + x - 1] || !mask[y * width + x + 1] ||
      !mask[(y - 1) * width + x] || !mask[(y + 1) * width + x];
    const at = row + 1 + x * 4;
    const shade = edge ? border : land;
    pixels[at] = shade[0];
    pixels[at + 1] = shade[1];
    pixels[at + 2] = shade[2];
    pixels[at + 3] = 255;
  }
}
let crcTable = Array.from({ length: 256 }, (_, index) => {
  let value = index;
  for (let bit = 0; bit < 8; bit++) value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1;
  return value >>> 0;
});
function chunk(name, data) {
  const kind = Buffer.from(name);
  let crc = 0xffffffff;
  for (const byte of Buffer.concat([kind, data])) crc = crcTable[(crc ^ byte) & 255] ^ (crc >>> 8);
  const length = Buffer.alloc(4), checksum = Buffer.alloc(4);
  length.writeUInt32BE(data.length); checksum.writeUInt32BE((crc ^ 0xffffffff) >>> 0);
  return Buffer.concat([length, kind, data, checksum]);
}
const header = Buffer.alloc(13);
header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 6;
const png = Buffer.concat([Buffer.from("89504e470d0a1a0a", "hex"),
  chunk("IHDR", header), chunk("IDAT", deflateSync(pixels, { level: 9 })), chunk("IEND", Buffer.alloc(0))]);
mkdirSync("web/public/images", { recursive: true });
writeFileSync("web/public/images/rajasthan-underlay.png", png);
console.log(`Verified archive; rasterized ${records} boundary records; wrote ${png.length} bytes.`);
