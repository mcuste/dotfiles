import assert from "node:assert/strict";
import { test } from "node:test";
import { reasonsForApproval } from "../ansible/roles/agents/files/guardrails/policy.mjs";

function check(commands, ask) {
  for (const command of commands) {
    const reasons = reasonsForApproval(command);
    assert.equal(reasons.length > 0, ask, `${command}: ${reasons.join(", ") || "no prompt"}`);
  }
}

test("read commands, quoted examples and comments are not operations", () => {
  check([
    "git branch --show-current && git worktree list | head -5",
    "git symbolic-ref --short HEAD 2>/dev/null; jj bookmark list 2>&1",
    "env -u FOO git -C repo remote -v", "command -v sudo", "echo $(git status)",
    "sh -lc 'git log -1' 'git push'", "printf '%s' 'sudo rm -rf /' # git push",
    "cat <<'TEXT'\n$(sudo id)\ngit reset --hard\nTEXT", "cat <(git status)",
    "gh pr create --dry-run --title 'git commit'", "jj git push --dry-run",
    "git log -1 &>/dev/null", "cat a | tee /dev/null", "rm -- -rf",
  ], false);
});

test("every command position is checked, not just the first word or first match", () => {
  check([
    "echo ok; git commit -m x", "git status | (git push)", "git status && jj describe -m x",
    "if true; then git branch -D old; fi", "for x in a b; do sudo echo $x; done",
    "echo $(echo $(git reset --hard))", "var=$(jj new)", "cat <(git add .)",
    "printf ok > >(sudo tee result)", "cat <<EOF\n$(git push)\nEOF", "echo `sudo id`",
    "bash -lc 'sh -c \"git push\"'", "bash -s <<'SH'\njj commit -m x\nSH",
    "env -u FOO -- /usr/bin/git add .", "command -- nohup git push", "timeout 10 git push",
    "rtk proxy git reset --hard", "printf names | xargs -n1 git add", "find . -exec git add {} \\;",
    "g'it' c\\ommit", "g\\it push", "eval 'git push'", "$command status", "git $action",
    "git status >log", "jj log >>log", "echo x | tee output", "git status >\"$out\"",
    "git status && (", "echo 'unterminated", "sh -c \"$program\"", "cat file | sh",
  ], true);
  const mixed = reasonsForApproval("git push && sudo id && sudo id");
  assert.deepEqual(new Set(mixed), new Set([...reasonsForApproval("git push"), ...reasonsForApproval("sudo id")]));
  assert.equal(mixed.length, 2);
});

test("inline and stdin reads defer to the tool's normal permissions", () => {
  check([
    "python3 -c 'print(1+2)'", "python3.13 -Ic'print(4)'", "uv run python -c 'print(42)'",
    "python -c 'print(open(\"data.txt\").read().strip())'",
    "cat data.json | python3 -c 'import json,sys; print(json.load(sys.stdin))'",
    "python3 - <<'PY'\nimport json\nprint(json.loads(\"[1,2]\"))\nPY",
    "python3 <<-PY\n\tprint(1)\n\tPY", "python3 - <<< 'print(1)'",
    "python3 -c 'print(\"git push; sudo id\")'", "node -p '2 * (3+4)'", "node -e 'console.log(42)'",
    "python3 -m pytest -q", "node --version", "bash script.sh", "python3 script.py -c foo",
  ], false);
});

test("interpreter writes, subprocesses and opaque bodies need approval", () => {
  check([
    "python -c 'open(\"f\", \"w\").write(\"x\")'", "python3 -c 'print(1)' >file",
    "python3 - <<'PY'\nfrom pathlib import Path\nPath('a').write_text('x')\nPY",
    "python3 <<PY\nimport os\nos.remove('a')\nPY", "python3 - <<< 'exec(input())'",
    "python3 -c 'import subprocess; subprocess.run([\"id\"])'", "python -c 'import socket'",
    "python3 -c \"$code\"", "python3 <<PY\nprint($expr)\nPY", "cat script | python3 -",
    "python3 -c 'print(1)' && git push", "python3 -c 'unknown()'", "python3 -c 'print('",
    "uv run --python 3.13 python -c 'exec(input())'", "python3 < script.py",
    "node -e 'require(\"fs\").unlinkSync(\"a\")'", "node --eval='fetch(url)'", "node -p 'process.env'",
    "bun -e 'await Bun.write(\"a\", \"b\")'", "deno eval 'Deno.removeSync(\"a\")'",
    "perl -i -pe 's/x/y/' file", "ruby -e 'system(\"id\")'", "php -r 'unlink(\"a\");'",
  ], true);
});

test("destructive, privileged, container and IaC checks survive wrappers and pipes", () => {
  check([
    "sudo id", "doas id", "chroot . id", "pkexec id", "rm -fr build", "rm -R --force a",
    "dd if=src of=dst", "mkfs.ext4 disk", "shred file", "parted disk", "chmod -R 777 dir",
    "chmod -R o+w dir", "chown -R root dir", "chgrp --recursive group dir", "find . -delete",
    "docker run --privileged image", "podman create --net=host image", "docker run --cap-add ALL image",
    "docker run -v /:/host image", "docker run --mount type=bind,src=/,target=/host image",
    "docker run --device=/dev/disk image", "helm --namespace ns upgrade chart", "ansible-playbook apply.yml",
    "terraform -chdir=dir apply", "tofu state rm x", "terragrunt run-all destroy", "pulumi config set x y",
    "pulumi stack select prod", "cdk deploy", "aws --profile ci cloudformation update-stack",
    "gcloud infra-manager deployments apply", "gcloud deployment-manager deployments delete",
  ], true);
  check([
    "chmod -R 755 dir", "chown user file", "rm -f tmp", "docker run --privileged=false image",
    "terraform plan", "tofu state list", "terragrunt workspace show", "pulumi stack ls", "helm list",
  ], false);
});

test("only a direct rm already confirmed by OMP skips the extra prompt", () => {
  assert.deepEqual(reasonsForApproval("rm -rf build", { nativeRm: true }), []);
  for (const command of ["rm -rf build && git push", "sh -c 'rm -rf build'", "echo $(rm -rf build)"]) {
    assert.ok(reasonsForApproval(command, { nativeRm: true }).length, command);
  }
});
