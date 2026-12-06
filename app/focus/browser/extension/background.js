import {RULE_IDS, validatePolicy, buildRules} from "./rules.js";

const HOST = "com.timetracker.focus";
let port = null;
let expiry = 0;
let activeRevision = "";
let activeMode = "off";
let timer = null;
let queue = Promise.resolve();

function enqueue(action) {
  const task = queue.then(action);
  queue = task.catch(error => console.error("TimeTracker Focus:", error.message));
  return task;
}

async function clearRules() {
  await chrome.declarativeNetRequest.updateSessionRules({removeRuleIds: RULE_IDS});
  activeRevision = "";
  activeMode = "off";
  expiry = 0;
  clearTimeout(timer);
}

function acknowledge(connection, revision, mode, error = "") {
  try { connection.postMessage({type: "ack", revision, mode, error}); }
  catch { /* Порт уже закрыт; disconnect также снимает правила. */ }
}

async function receive(connection, message) {
  if (connection !== port) return;
  let policy;
  try {
    policy = validatePolicy(message);
    if (policy.revision !== activeRevision || policy.mode !== activeMode) {
      await chrome.declarativeNetRequest.updateSessionRules({
        removeRuleIds: RULE_IDS, addRules: buildRules(policy),
      });
      activeRevision = policy.revision;
      activeMode = policy.mode;
    }
    expiry = policy.expires * 1000;
    clearTimeout(timer);
    if (policy.mode === "white") {
      timer = setTimeout(() => enqueue(checkExpiry), Math.max(0, expiry - Date.now()));
    }
    acknowledge(connection, policy.revision, policy.mode);
  } catch (error) {
    await clearRules();
    acknowledge(connection, message?.revision || "", "off", error.message);
  }
}

async function checkExpiry() {
  if (activeMode === "white" && Date.now() >= expiry) await clearRules();
}

function connect() {
  if (port) return;
  const connection = chrome.runtime.connectNative(HOST);
  port = connection;
  connection.onMessage.addListener(message => enqueue(() => receive(connection, message)));
  connection.onDisconnect.addListener(() => {
    const error = chrome.runtime.lastError;
    if (error) console.info("TimeTracker Focus:", error.message);
    if (port === connection) {
      port = null;
      enqueue(clearRules).finally(() => setTimeout(connect, 2000));
    }
  });
}

chrome.alarms.onAlarm.addListener(() => {
  enqueue(checkExpiry).finally(connect);
});
// Восстанавливаем расписание при каждом запуске worker, не полагаясь на сохранение alarm.
chrome.alarms.create("focus-watchdog", {periodInMinutes: 0.5});
// Session rules не переживают перезапуск браузера. После перезапуска worker сначала
// удалить возможные прежние правила и только затем принимать актуальное состояние.
enqueue(clearRules).then(connect);
