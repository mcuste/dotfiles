import platform
import re

import yaml
from jinja2 import StrictUndefined, TemplateError
from jinja2.sandbox import SandboxedEnvironment

# Evaluate only package lists, not playbooks or Ansible lookup plugins.
TEMPLATES = SandboxedEnvironment(undefined=StrictUndefined)
TEMPLATES.filters["bool"] = lambda value: (
    str(value).lower() in ("true", "1", "yes", "on")
)


def read_yaml(path):
    if path.is_symlink():
        raise ValueError("linked inventory")
    return yaml.safe_load(path.read_text()) or {}


def packages(value, variables):
    if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
        value = TEMPLATES.compile_expression(value[2:-2])(**variables)
    if not isinstance(value, list):
        raise TypeError("unresolved list")
    return value


def catalog(root, profile, category, interactive, host, groups):
    active = {profile, category, *groups}
    if interactive:
        active.add("interactive")
    overrides = {}
    inventory = root / "inventory"
    for folder, name in [
        ("group_vars", "all"),
        *(("group_vars", g) for g in sorted(active)),
        ("host_vars", host),
    ]:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name):
            raise ValueError("invalid override name")
        path = inventory / folder / f"{name}.yml"
        if path.is_file():
            overrides.update(read_yaml(path))
    overrides.update(dotfiles_profile=profile, group_names=sorted(active))
    declared = {}
    for play in read_yaml(root / "playbooks/configure.yml"):
        if "roles" not in play:
            continue
        if play["hosts"] == "desktop" and category != "desktop":
            continue
        if play["hosts"] == "desktop:&interactive" and not interactive:
            continue
        for entry in play["roles"]:
            role = entry["role"]
            if not re.fullmatch(r"\w+", role):
                raise ValueError("unsupported role")
            values = read_yaml(root / f"roles/{role}/defaults/main.yml") | overrides
            if values.get(f"{role}_state") == "absent":
                continue
            for suffix in ("packages", "formulae", "casks", "macos_casks"):
                kind = "cask" if suffix.endswith("casks") else "formula"
                for name in packages(values.get(f"{role}_{suffix}", []), values):
                    if not isinstance(name, str) or "{{" in name:
                        raise ValueError("unresolved package")
                    declared[kind, name] = role
            if role == "languages":
                for manager in ("go", "pnpm", "cargo", "uv"):
                    tools = packages(values[f"languages_{manager}_tools"], values)
                    if (
                        manager == "uv"
                        and profile == "personal"
                        and category == "desktop"
                    ):
                        tools = tools + packages(
                            values["languages_personal_uv_tools"], values
                        )
                    for tool in tools:
                        if isinstance(tool, dict):
                            tool = tool["package" if manager == "go" else "name"]
                        declared[manager, tool] = role
            # These roles install literal casks instead of using a package list.
            if (
                role == "hammerspoon"
                and int(platform.mac_ver()[0].split(".")[0] or 0) >= 13
            ):
                declared["cask", "hammerspoon"] = role
            if (
                role == "kanata"
                and platform.machine() == "arm64"
                and int(platform.mac_ver()[0].split(".")[0] or 0) >= 15
            ):
                declared["cask", "mcuste/tap/ikanata"] = role
    return declared


def annotate(rows, root, **selection):
    try:
        declared = catalog(root, **selection)
    except (OSError, yaml.YAMLError, TemplateError, KeyError, TypeError, ValueError):
        for row in rows:
            row["status"] = "unknown"
        return ["Could not resolve package declarations for this selection."]
    for row in rows:
        kind = row.get("kind", row["manager"])
        role = declared.get((kind, row.get("token"))) or declared.get(
            (kind, row["name"])
        )
        row["status"] = "managed" if role else "unmanaged"
        if role:
            row["role"] = role
    return []
