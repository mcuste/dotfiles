import { vcsReason } from "./vcs.mjs";

const privileged = new Set(["sudo", "doas", "pkexec", "chroot", "su", "runuser"]);
const partitioners = new Set(["cfdisk", "fdisk", "parted", "sfdisk", "sgdisk"]);
const destructive = new Set(["blkdiscard", "shred", "wipefs", "truncate"]);
const iacWrites = new Set(["apply", "destroy", "force-unlock", "import", "taint", "untaint", "up"]);

function writesInfrastructure(name, args) {
  const has = (...actions) => actions.some((action) => args.includes(action));
  const after = (group) => args[args.indexOf(group) + 1];
  switch (name) {
    case "terraform":
    case "tofu":
    case "terragrunt":
      if (args.some((arg) => iacWrites.has(arg))) return true;
      if (has("state")) return !["list", "pull", "show"].includes(after("state"));
      if (has("workspace")) return !["list", "show"].includes(after("workspace"));
      return has(null) && !has("plan", "show", "output", "validate");
    case "pulumi":
      return args.some((arg) => iacWrites.has(arg)) || has("refresh", "cancel", null) ||
        (has("config") && has("rm", "remove", "set", "set-all")) ||
        (has("stack") && has("init", "rm", "remove", "select"));
    case "cdk": return has("deploy", "destroy", null);
    case "ansible-playbook": return true;
    case "helm": return has("install", "rollback", "uninstall", "upgrade", null);
    case "aws": return has("cloudformation") && has("create-stack", "delete-stack", "deploy", "update-stack");
    case "gcloud":
      return has("deployments") && ((has("infra-manager") && has("apply", "delete")) ||
        (has("deployment-manager") && has("create", "delete", "update")));
    default: return false;
  }
}

function containerReason(args) {
  const start = args.findIndex((arg) => arg === "run" || arg === "create");
  if (start < 0) return;
  for (let i = start + 1; i < args.length; i++) {
    const arg = args[i];
    if (arg === "--") break;
    if (arg === null) return "dynamic container arguments";
    const flag = arg.split("=", 1)[0];
    const value = (flag === arg ? args[i + 1] : arg.slice(flag.length + 1))?.toLowerCase();
    if (flag === "--privileged" && !/^(?:false|0)$/i.test(arg.slice(flag.length + 1))) return "privileged container";
    if (flag === "--device") return "container host device";
    if (flag === "--cap-add" && value === "all") return "container capabilities";
    if (["--ipc", "--net", "--network", "--pid", "--userns", "--uts"].includes(flag) && value === "host") {
      return "container host namespace";
    }
    if (flag === "--mount" && /(?:^|,)(?:source|src)=\/(?:,|$)/.test(value)) return "container host-root mount";
    if (/^-v\/:/.test(arg) || (["-v", "--volume"].includes(flag) && value?.startsWith("/:"))) {
      return "container host-root mount";
    }
  }
}

export function commandReason(name, args) {
  if (["git", "wt", "gh", "gt"].includes(name)) return vcsReason(name, args);
  if (privileged.has(name)) return "privileged command execution";
  if (["eval", "source", "."].includes(name)) return "dynamic shell evaluation";
  if (partitioners.has(name)) return "disk partitioning";
  if (destructive.has(name)) return "destructive disk or file operation";
  if (name === "dd" && args.some((arg) => arg === null || arg.startsWith("of="))) return "disk write operation";
  if (name === "mkfs" || name.startsWith("mkfs.")) return "filesystem format";
  if (name === "diskutil" && /^(erase|partition|zero|secureErase)/i.test(args[0])) return "disk write operation";
  if (name === "docker" || name === "podman") return containerReason(args);
  if (name === "find" && args.includes("-delete")) return "file deletion";
  if (name === "tee" && args.some((arg) => arg === null || (!arg.startsWith("-") && arg !== "/dev/null"))) return "file write";
  if (writesInfrastructure(name, args)) return "IaC write operation";

  if (!["rm", "chmod", "chgrp", "chown"].includes(name)) return;
  const end = args.indexOf("--");
  const options = end === -1 ? args : args.slice(0, end);
  const flag = (long, short) => options.some((arg) => arg === long || short.test(arg));
  if (!flag("--recursive", /^-[^-]*[rR]/)) {
    if (options[0] === null) return "dynamic filesystem arguments";
    return;
  }
  if (name === "rm") {
    if (flag("--force", /^-[^-]*f/) || options.includes(null)) return "recursive force delete";
  } else if (name === "chmod") {
    if (args.some((arg) => arg === null || /^0?[0-7]*[2367]$|(?:^|,)(?:[ugo]*o[ugo]*|a)?[+=][^,]*w/.test(arg))) {
      return "recursive world-writable permissions";
    }
  } else return "recursive ownership change";
}
