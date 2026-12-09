import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
const s=fs.readFileSync("site/tv.js","utf8");
test("no artificial Telemadrid pin or third party widget",()=>{assert.ok(!s.includes("all.unshift(pinned)"));assert.ok(!s.includes("globenow.tv/embed/"));assert.ok(!s.includes("function telemadridPriority("));});
