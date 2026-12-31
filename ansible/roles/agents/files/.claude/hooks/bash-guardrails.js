#!/usr/bin/env node
if (process.env.CLAUDE_DISABLE_GUARDRAILS === "1") process.exit(0);

const { readFileSync, realpathSync } = require("node:fs");
const { createRequire } = require("node:module");

let reasons;
try {
  const { reasonsForApproval } = createRequire(realpathSync(__filename))("../../guardrails/policy.mjs");
  const input = JSON.parse(readFileSync(0, "utf8"));
  reasons = reasonsForApproval(input.tool_input?.command);
} catch {
  reasons = ["could not evaluate shell policy"];
}

if (reasons.length) {
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: `Guarded: ${reasons.join(", ")}`,
    },
  }));
}
