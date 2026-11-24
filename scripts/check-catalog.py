#!/usr/bin/env python3
"""Check the plugin's docs against a live Unreal Editor MCP server.

Every backticked name in the skills, README and hook that looks like a meta-tool,
toolset, tool, tool call with parameters, or settings section must exist on the
editor the URL points at. Exits 1 and lists each stale name otherwise.

    python scripts/check-catalog.py http://127.0.0.1:8000/mcp

Recognised forms inside backticks:
    list_toolsets                      meta-tool (also any snake_case word in META_CANDIDATES)
    Module.Class                       toolset
    Module.Class.Tool                  tool
    Module.Class.Tool(argA, argB)      tool and its input parameter names
    [/Script/Module.Class]             settings section (checked against engine source)
Lines containing <!-- older engines --> are skipped.
Standard library only.
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = ["README.md", "hooks/unreal-context.sh"]
META_CANDIDATES = {"list_toolsets", "describe_toolset", "describe_toolsets",
                   "describe_tools", "call_tool", "load_toolset"}
LEGACY_MARK = "<!-- older engines -->"  # lines with this marker describe pre-5.9 names on purpose
SKIP_SUFFIXES = (".md", ".py", ".h", ".cpp", ".json", ".ini", ".sh", ".uproject",
                 ".uplugin", ".exe", ".toml", ".cs")


class Client:
    def __init__(self, url):
        self.url, self.sid, self.n = url, None, 0

    def rpc(self, method, params=None, notify=False):
        self.n += 1
        body = {"jsonrpc": "2.0", "method": method}
        if not notify:
            body["id"] = self.n
        if params is not None:
            body["params"] = params
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        req = urllib.request.Request(self.url, json.dumps(body).encode(), headers, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
            text = r.read().decode("utf-8", "replace")
        if notify or not text.strip():
            return None
        if "data:" in text and not text.lstrip().startswith("{"):
            text = "\n".join(l[5:] for l in text.splitlines() if l.startswith("data:"))
        reply = json.loads(text)
        if "error" in reply:
            raise RuntimeError(f"{method}: {reply['error']}")
        return reply["result"]

    def tool(self, name, args):
        res = self.rpc("tools/call", {"name": name, "arguments": args})
        if "structuredContent" in res:
            return res["structuredContent"]
        for block in res.get("content", []):
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except ValueError:
                    return block["text"]
        return res


def doc_files():
    files = [os.path.join(ROOT, d) for d in DOCS]
    for base, dirs, names in os.walk(os.path.join(ROOT, "skills")):
        dirs[:] = [d for d in dirs if not d.endswith("-workspace")]  # skill-creator eval output
        files += [os.path.join(base, n) for n in names if n.endswith(".md")]
    return files


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    client = Client(sys.argv[1])
    init = client.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "check-catalog", "version": "1"}})
    client.rpc("notifications/initialized", notify=True)
    instance = init.get("_meta", {}).get("com.epicgames.unrealengine/instance", {})
    print(f"Server {init['serverInfo'].get('version')} project {instance.get('projectName')}")

    meta = {t["name"] for t in client.rpc("tools/list", {})["tools"]}
    listing = client.tool("list_toolsets", {})
    if not isinstance(listing, str):
        listing = json.dumps(listing)
    listed = re.findall(r"^- ([^\s:]+):", listing, re.M)
    if not listed:
        sys.exit(f"Editor could not answer, nothing checked: {listing[:300]}")
    described = client.tool("describe_toolsets", {"toolset_names": listed})
    if not isinstance(described, dict):  # e.g. "Not run: the Unreal Editor is running a slow task"
        sys.exit(f"Editor could not answer, nothing checked: {described}")
    described = described["toolsets"]
    toolsets = set(described)
    tools = {t["name"] for ts in described.values() for t in ts["tools"]}
    # First segment of a full name, plus each class name: catches short forms
    # such as `AgentSkillToolset.ListSkills`.
    heads = {t.split(".")[0] for t in toolsets} | {t.split(".")[-1] for t in toolsets}
    print(f"{len(meta)} meta-tools, {len(toolsets)} toolsets, {len(tools)} tools")

    engine_dir = instance.get("engineDirectory", "")
    errors, checked = [], 0
    for path in doc_files():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        for lineno, line in enumerate(open(path, encoding="utf-8"), 1):
            if LEGACY_MARK in line:
                continue
            tokens = re.findall(r"`([^`\n]+)`", line)
            if re.match(r"\s*\[/Script/", line):  # ini section inside a code block
                tokens.append(line.strip())
            for token in tokens:
                token = token.strip()
                problem = None
                section = re.fullmatch(r"\[/Script/(\w+)\.(\w+)\]", token)
                call = re.fullmatch(r"([\w.]+)\(([\w, ]*)\)", token)
                if section:
                    checked += 1
                    problem = check_section(engine_dir, *section.groups())
                elif token in META_CANDIDATES:
                    checked += 1
                    if token not in meta:
                        problem = "not a meta-tool on this server"
                elif call and call.group(1).split(".")[0] in heads:
                    checked += 1
                    problem = check_call(client, tools, call.group(1), call.group(2))
                elif (re.fullmatch(r"[A-Za-z_]\w*(\.\w+)+", token)
                      and token.split(".")[0] in heads
                      and not token.endswith(SKIP_SUFFIXES)):
                    checked += 1
                    if token not in tools and token not in toolsets:
                        problem = "not a toolset or tool name"
                if problem:
                    errors.append(f"{rel}:{lineno}: `{token}` {problem}")
    print(f"{checked} names checked")
    for e in errors:
        print("STALE", e)
    sys.exit(1 if errors else 0)


def check_call(client, tools, name, args):
    if name not in tools:
        return "not a tool name"
    wanted = [a.strip() for a in args.split(",") if a.strip()]
    if not wanted:
        return None
    reply = client.tool("describe_tools", {"tool_names": [name]})
    props = reply["tools"][name].get("inputSchema", {}).get("properties", {})
    missing = [a for a in wanted if a not in props]
    if missing:
        return f"has no parameter {', '.join(missing)} (has {', '.join(props) or 'none'})"
    return None


_MODULES = {}
_PRUNE = {"Intermediate", "Binaries", "Content", "ThirdParty", "Resources", "Config", "Private", "Public", "Shaders"}


def _module_dirs(root, module):
    for dirpath, dirs, _ in os.walk(root):
        if os.path.basename(dirpath) == module and os.path.basename(os.path.dirname(dirpath)) == "Source":
            yield dirpath
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in _PRUNE]


def check_section(engine_dir, module, cls):
    if not engine_dir or not os.path.isdir(engine_dir):
        return None  # engine not on this machine; cannot check
    key = (engine_dir, module)
    if key not in _MODULES:
        _MODULES[key] = [d for base in ("Source", "Plugins")
                         for d in _module_dirs(os.path.join(engine_dir, base), module)]
    pattern = re.compile(rf"class\s+(\w+_API\s+)?U{cls}\b")
    for dirpath in _MODULES[key]:
        for sub, _, names in os.walk(dirpath):
            for n in names:
                if n.endswith(".h"):
                    with open(os.path.join(sub, n), encoding="utf-8", errors="ignore") as f:
                        if pattern.search(f.read()):
                            return None
    return f"no U{cls} in an engine module named {module}"


if __name__ == "__main__":
    main()
