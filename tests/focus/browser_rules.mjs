import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

// data URL сохраняет ES module независимо от отсутствия package.json в Python-проекте.
const source = await readFile(new URL("../../app/focus/browser/extension/rules.js", import.meta.url), "utf8");
const {buildRules, validatePolicy} = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const message = {type: "policy", revision: "a".repeat(32), mode: "white", sites: ["example.com"], expires: 108};
const rules = buildRules(validatePolicy(message, 100000));
assert.equal(rules[0].action.type, "block");
assert.ok(rules[0].condition.resourceTypes.includes("main_frame"));
assert.equal(rules[1].action.type, "allow");
assert.ok(rules[1].priority > rules[0].priority);
assert.deepEqual(rules[1].condition.requestDomains, ["example.com"]);
assert.deepEqual(buildRules(validatePolicy({type: "policy", revision: "", mode: "off"})), []);
const black = buildRules(validatePolicy({...message, mode: "black", sites: ["example.net", "example.net"]}, 100000));
assert.equal(black.length, 1, "black list does not block all domains or create an allow rule");
assert.equal(black[0].action.type, "block");
assert.deepEqual(black[0].condition.requestDomains, ["example.net"]);
assert.ok(black[0].condition.resourceTypes.includes("main_frame"));
for (const patch of [{sites: []}, {sites: ["example.com/x"]}, {expires: 99}, {expires: 200}, {mode: "unknown"}]) {
  assert.throws(() => validatePolicy({...message, ...patch}, 100000));
}
console.log("Browser rule generation and policy validation passed");
