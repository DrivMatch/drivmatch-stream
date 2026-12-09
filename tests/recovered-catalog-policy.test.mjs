import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {mergedCatalog,searchCatalog} from "../cloudflare/catalog-merge.mjs";
const src=fs.readFileSync(new URL("../cloudflare/stream-proxy.mjs",import.meta.url),"utf8");
test("recovered signals not suppressed by pre-recovery audit",()=>{assert.match(src,/id==="lista-15"&&health&&Date\.parse\(health\.finished_utc\)<Date\.parse\("2026-12-09T00:00:00Z"\)\)return raw/);});
test("no synthetic Telemadrid YouTube pin",()=>{const ui=fs.readFileSync(new URL("../site/tv.js",import.meta.url),"utf8");assert.ok(!ui.includes("all.unshift(pinned)"));assert.match(ui,/function telemadridWidget\(c\)\{\s*return false;/);});
