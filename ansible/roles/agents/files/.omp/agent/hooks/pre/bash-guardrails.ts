import { realpathSync } from "node:fs";
import { createRequire } from "node:module";
import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";

export default function bashGuardrails(pi: HookAPI): void {
  if (process.env.OMP_DISABLE_GUARDRAILS === "1") return;

  pi.on("tool_call", async (event, ctx) => {
    if (event.toolName !== "bash") return;

    const command = String(event.input.command ?? "");
    let reasons: string[];
    try {
      const require = createRequire(realpathSync(import.meta.filename));
      const { reasonsForApproval } = require("../../../../guardrails/policy.mjs");
      reasons = reasonsForApproval(command, { nativeRm: ctx.hasUI });
    } catch {
      reasons = ["could not evaluate shell policy"];
    }
    if (!reasons.length) return;

    const reason = reasons.join(", ");
    if (!ctx.hasUI) return { block: true, reason: `Blocked without an interactive approval UI: ${reason}` };
    if (!await ctx.ui.confirm(`Approve ${reason}`, command)) {
      return { block: true, reason: "User denied the guarded shell command" };
    }
  });
}
