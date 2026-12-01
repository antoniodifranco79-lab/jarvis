// Run with: node --test tests/web/aurora-demo.test.mjs
// Static checks on the demo edition (web/aurora-demo.html), built from web/aurora-claude.html by scripts/build_demo.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const personal = read("web/aurora-claude.html");
const demo = read("web/aurora-demo.html");

test("the owner's page stays the personal edition", () => {
  assert.match(personal, /const EDITION = "personal";/);
});

test("the demo edition is switched on and named", () => {
  assert.match(demo, /const EDITION = "demo";/);
  assert.match(demo, /<title>Aurora · Orale di maturità<\/title>/);
});

test("the demo edition carries no owner data", () => {
  for (const s of ["env_01", "QTrMVBR9QqX5zX5qXpumFW", "leonardo", "Antonio"]) assert.ok(!demo.includes(s), `found ${s}`);
});

test("the demo edition has the 18+ gate and the oral-exam tools", () => {
  for (const s of ['id="ageGate"', 'id="ageOk"', 'class="btn ageInd"', '"grade_answer"', '"oral_status"', '"oral_readiness"', '"add_study_reminder"', "RRULE:FREQ=DAILY"]) assert.ok(demo.includes(s), `missing ${s}`);
});

test("the demo edition removes the risky tools", () => {
  const off = demo.match(/const off = new Set\(\[([^\]]*)\]\)/);
  assert.ok(off, "removal list not found");
  for (const n of ["camera", "run_code", "improve_aurora", "schedule_reminder", "notify_me_now", "set_telegram"]) assert.ok(off[1].includes(`"${n}"`), `${n} not removed`);
  assert.match(demo, /TRADE_NAMES\.has\(tools\[i\]\.name\)/);
});

test("apart from the build replacements, the two editions are the same page", () => {
  const strip = (s) => s
    .replace(/const EDITION = "(personal|demo)";/, "")
    .replace(/<title>[^<]*<\/title>/, "")
    .replace(/ENV_ID = "[^"]*"/, "")
    .replace(/AURORA_URL = "[^"]*"/, "")
    .replace(/\(app\.isOwner \? "leonardo_di_franco" : ""\)|(telegram \|\| )""/, "$1")
    .replace(/placeholder="per esempio [^"]*"/, "");
  assert.equal(strip(demo), strip(personal), "web/aurora-demo.html is out of date: run python scripts/build_demo.py");
});
