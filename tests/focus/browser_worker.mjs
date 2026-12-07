import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const root = new URL("../../app/focus/browser/extension/", import.meta.url);
const ruleSource = await readFile(new URL("rules.js", root), "utf8");
const rulesUrl = `data:text/javascript;base64,${Buffer.from(ruleSource).toString("base64")}`;
let source = await readFile(new URL("background.js", root), "utf8");
source = source.replace('"./rules.js"', JSON.stringify(rulesUrl));
const event = () => ({listeners: [], addListener(fn) {this.listeners.push(fn);}});
const connection = {onMessage: event(), onDisconnect: event(), messages: [], postMessage(m) {this.messages.push(m);}};
let rules = [];
let reject = false;
globalThis.chrome = {
  runtime: {connectNative: () => connection, lastError: null},
  alarms: {onAlarm: event(), create: () => {}},
  declarativeNetRequest: {async updateSessionRules(value) {
    if (reject && value.addRules?.length) throw new Error("test browser failure");
    rules = value.addRules || [];
  }},
};
const flush = () => new Promise(resolve => setImmediate(resolve));
await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
await flush();
assert.deepEqual(rules, []);
const message = {type: "policy", revision: "a".repeat(32), mode: "white", sites: ["example.com"], expires: Date.now() / 1000 + 1};
connection.onMessage.listeners[0](message);
await flush();
assert.equal(rules.length, 2);
assert.equal(connection.messages.at(-1).mode, "white");
await new Promise(resolve => setTimeout(resolve, 1100));
assert.deepEqual(rules, [], "expired lease removes rules");
reject = true;
connection.onMessage.listeners[0]({...message, expires: Date.now() / 1000 + 1});
await flush();
assert.deepEqual(rules, []);
assert.match(connection.messages.at(-1).error, /test browser failure/);
reject = false;
connection.onMessage.listeners[0]({...message, expires: Date.now() / 1000 + 1});
await flush();
assert.equal(rules.length, 2);
connection.onMessage.listeners[0]({type: "policy", mode: "off", revision: "b".repeat(32)});
await flush();
assert.deepEqual(rules, []);
connection.onMessage.listeners[0]({...message, expires: Date.now() / 1000 + 1});
await flush();
assert.equal(rules.length, 2);
const blackMessage = {...message, mode: "black", revision: "c".repeat(32), expires: Date.now() / 1000 + 1};
connection.onMessage.listeners[0](blackMessage);
await flush();
assert.equal(rules.length, 1);
assert.deepEqual(rules[0].condition.requestDomains, ["example.com"]);
assert.equal(connection.messages.at(-1).mode, "black");
await new Promise(resolve => setTimeout(resolve, 1100));
assert.deepEqual(rules, [], "black rules also expire");
connection.onMessage.listeners[0]({...message, expires: Date.now() / 1000 + 1});
await flush();
assert.equal(rules.length, 2, "white policy replaces black policy");
connection.onDisconnect.listeners[0]();
await flush();
assert.deepEqual(rules, [], "native disconnect removes rules");
console.log("Browser worker: apply, acknowledgment, expiry, failure and clear passed");
