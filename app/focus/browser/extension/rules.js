export const RULE_IDS = [1, 2];
const RESOURCE_TYPES = [
  "main_frame", "sub_frame", "stylesheet", "script", "image", "font", "object",
  "xmlhttprequest", "ping", "csp_report", "media", "websocket", "other",
];

export function validatePolicy(message, now = Date.now()) {
  if (!message || message.type !== "policy" || typeof message.revision !== "string") {
    throw new Error("Некорректное сообщение TimeTracker");
  }
  if (message.mode === "off") return {mode: "off", revision: message.revision, expires: 0, sites: []};
  if (!["white", "black"].includes(message.mode) || !/^[a-f0-9]{32}$/.test(message.revision)
      || !Number.isFinite(message.expires) || message.expires * 1000 <= now
      || message.expires * 1000 > now + 9000
      || !Array.isArray(message.sites) || message.sites.length < 1 || message.sites.length > 1000
      || !message.sites.every(site => typeof site === "string" && site.length <= 253
        && /^[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(site))) {
    throw new Error("Некорректные или просроченные правила TimeTracker");
  }
  return message;
}

export function buildRules(policy) {
  if (policy.mode === "off") return [];
  if (policy.mode === "black") return [
    {id: 1, priority: 1, action: {type: "block"},
      condition: {regexFilter: "^(https?|wss?)://",
        requestDomains: [...new Set(policy.sites)], resourceTypes: RESOURCE_TYPES}},
  ];
  return [
    {id: 1, priority: 1, action: {type: "block"},
      condition: {regexFilter: "^(https?|wss?)://", resourceTypes: RESOURCE_TYPES}},
    {id: 2, priority: 2, action: {type: "allow"},
      condition: {requestDomains: [...new Set(policy.sites)], resourceTypes: RESOURCE_TYPES}},
  ];
}
