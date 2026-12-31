import { test, expect } from "bun:test";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import register from "../ansible/roles/agents/files/.omp/agent/hooks/pre/bash-guardrails.ts";

const claude = fileURLToPath(new URL("../ansible/roles/agents/files/.claude/hooks/bash-guardrails.js", import.meta.url));
function claudeDecision(command) {
  const result = spawnSync("node", [claude], {
    input: JSON.stringify({ tool_input: { command } }), encoding: "utf8",
  });
  expect(result.status).toBe(0);
  expect(result.stderr).toBe("");
  return result.stdout && JSON.parse(result.stdout).hookSpecificOutput;
}

let onCall;
register({ on(event, handler) { if (event === "tool_call") onCall = handler; } });
const bash = (command) => ({ toolName: "bash", input: { command } });

test("both hooks defer inspection and local creation to normal tool permissions", async () => {
  for (const command of ["git worktree list", "git branch topic", "git worktree add ../topic topic",
    "wt switch --create --no-cd --base=main --format=json topic", "python3 - <<'PY'\nprint(12)\nPY"]) {
    expect(claudeDecision(command)).toBe("");
    expect(await onCall(bash(command), { hasUI: false })).toBeUndefined();
  }
  expect(await onCall({ toolName: "read", input: { path: "git push" } }, { hasUI: false })).toBeUndefined();
});

test("Claude asks and headless OMP blocks if approval is required", async () => {
  for (const command of ["git worktree remove dir", "gt modify --commit", "wt merge", "wt remove topic",
    "git commit -m x", "gt submit", "bash -lc 'sudo id'",
    "python3 - <<'PY'\nopen('x', 'w').write('data')\nPY", "git status && (", "rm -rf build"]) {
    const result = claudeDecision(command);
    expect(result.hookEventName).toBe("PreToolUse");
    expect(result.permissionDecision).toBe("ask");
    const decision = await onCall(bash(command), { hasUI: false });
    expect(decision.block).toBe(true);
    expect(decision.reason).toContain(result.permissionDecisionReason.replace(/^Guarded: /, ""));
  }
});

test("interactive OMP asks once for the complete command and respects the answer", async () => {
  const command = "git status && git push && sudo id";
  for (const answer of [true, false]) {
    const prompts = [];
    const ctx = { hasUI: true, ui: { confirm: async (_, text) => { prompts.push(text); return answer; } } };
    const decision = await onCall(bash(command), ctx);
    expect(prompts).toEqual([command]);
    if (answer) expect(decision).toBeUndefined();
    else expect(decision.block).toBe(true);
    expect(await onCall(bash("rm -rf build"), ctx)).toBeUndefined();
    expect(prompts).toEqual([command]);
  }
});
