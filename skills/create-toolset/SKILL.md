---
name: create-toolset
description: "Use this skill when authoring or extending an Unreal Engine toolset: AI-callable functions registered with `ToolsetRegistry` and exposed through the unreal-mcp server. Trigger when the user wants to add, expose, or register a tool, create a new toolset (C++ or Python), extend an existing one such as `EditorToolset.StaticMeshToolset` or `BlueprintToolsets.BlueprintToolset`, or make a function library or subsystem AI-callable. Concrete triggers: 'add a tool to X', 'expose this via MCP', 'make this AI-callable', 'register this so the agent can call it', 'create a toolset for Y', 'add AIAccessMode to these functions'; editing `*Toolset.cpp/.h`, `*Tools.py` or files under a `Toolsets/` folder; designing tool parameters, return types or structs; writing or fixing a toolset's automation tests. SKIP for: calling existing tools at runtime (use unreal-mcp), authoring an Agent Skill (use unreal-skill), refactors that don't add or redesign a tool, or unrelated uses of 'toolset'."
metadata:
  author: Thomas Mansencal (Epic Games)
  tags: [unreal-engine, mcp, toolsets, authoring]
---

# Create Toolset

## Purpose

You are authoring or extending an Unreal Engine toolset: a collection of static, AI-callable functions registered with the `ToolsetRegistry` and exposed through the MCP server. The goal is to expand the surface of things Claude can do inside the editor.

## Principles

A good toolset is:

**Clean**: Design the simplest API that can do useful work in the domain. Don't mirror Unreal's existing APIs directly; they're often unnecessarily complex. A good heuristic: would a technical artist understand this without reading the implementation?

**Complete**: Support CRUD symmetry. If you can set a thing, you should be able to get it. If there's a create, there should be a delete. Getters without setters are fine when mutation isn't possible or useful.

**Composable**: Use consistent types for the same kinds of operation across the toolset. If `get_graph()` returns a `Graph`, then `get_graph_nodes()` should accept a `Graph`. Functions should combine naturally to produce more complex results.

**DRY**: No duplication within a toolset, and no duplication across toolsets. `EditorToolset.ObjectToolset` already provides generic UObject property get/set. Don't reimplement it. If functionality lives elsewhere, call it or point to it.

## Prerequisites

An Unreal Engine 5.9 source or launcher build with the `ToolsetRegistry` plugin. A running editor reachable through `unreal-mcp` lets you check existing tools, compile with Live Coding and run tests; without one, read the engine's `Toolsets` folders and run tests from the command line.

## Usage

### Before You Write

Work through these questions in order before touching any code.

**1. Does the functionality already exist?** If the editor is running, call `list_toolsets` via MCP, then `describe_toolsets` on anything relevant (`describe_tools` for a tool's full schema). Toolset tools are not top-level MCP tools: reach them through `call_tool` with `toolset_name` and `tool_name`, as the `unreal-mcp` skill describes. If MCP isn't available, search the codebase for folders named `Toolsets` and read the C++ headers or Python toolset files there. If the capability is already exposed, there's nothing to do. Tell the user and point them to the right tool.

**2. Is the request more general than it sounds?** Users often ask for something domain-specific that is actually an instance of a broader pattern. Before looking for a domain toolset, ask whether the capability truly belongs to that domain or whether it applies more widely. For example, a request for "read blueprint asset metadata" sounds like it belongs in `BlueprintToolsets.BlueprintToolset`, but metadata applies to all assets, so the right place is `EditorToolset.AssetToolset`. Solving it generically is almost always better than solving it narrowly.

**3. Does a toolset for this domain already exist?** If the functionality is missing but a toolset already covers the same domain (e.g. you're adding a mesh query to `EditorToolset.StaticMeshToolset`), add to that toolset rather than creating a new one.

**4. Does a new toolset need its own plugin?** If you're creating a new toolset and it's closely related to an existing plugin, add it there. If it's a distinct enough domain, it may warrant its own plugin. Ask the user if it isn't obvious.

**5. Choose the implementation language.** This is the user's call, but help them make an informed one. Python is generally preferred: it's faster to iterate and easier to change. Assess both options:

- **Python**: Check what's available in the Python stubs (`<project_root>/Intermediate/PythonStub/unreal.py`; search it, don't read it wholesale). With the editor running, `editor_toolset.toolsets.python_scripting.PythonScriptingTools.search_symbols` and `editor_toolset.toolsets.python_scripting.PythonScriptingTools.get_symbol` search the live `unreal` module instead. If the file doesn't exist, the user needs to enable **Developer Mode** in **Edit → Project Settings → Plugins → Python** and restart the editor. This is worth doing for any toolset work, so recommend it proactively. If the necessary APIs are all there, Python is the right choice. If most of the functionality is available but something small is missing, flag the gap to the user; a minor engine tweak may still make Python the better option overall.
- **C++**: The right choice when Python coverage is thin or non-existent. Most of what you need simply isn't in the stubs.

Summarize what's available in each and let the user decide before writing any code. If the APIs needed aren't available in either language, don't work around it. Stop and tell the user so they can extend the engine. Workarounds create fragile tools that break silently.

## Shared Conventions

These apply in both C++ and Python:

- **Don't duplicate existing tools.** For example, `EditorToolset.ObjectToolset` already handles generic UObject property get/set.
- **Declare the access mode.** Every tool states whether it only reads (`Read`), changes state within clear limits (`Write`), or could do anything (`Execute`). Agents use it to decide what to run freely and what to confirm. Undeclared tools default to `Execute`, so declare it.
- **Documentation is required.** Every toolset and every tool call must be documented. See the Documentation section below.
- **Use real types.** Parameters and return values should be the actual type (`int32`, `FVector`, `TArray<FString>`, a struct, etc.). The ToolsetRegistry handles serialization automatically. Converting to or from a JSON-formatted string inside a tool call is a code smell. A string type should mean it's genuinely a string, not structured data in disguise.
- **Return values carry data, not status.** Returning normally means success; raising means failure. Never return a boolean, error string, or result wrapper to communicate an error. Raise instead.
- **Tool methods are static by default.** No instance state. The exception is a provider that dispatches to a live object (see **Exposing an existing function library** in `references/cpp-toolsets.md`); the rest of these rules still apply to it.
- **Tests are mandatory.** Every tool must have test coverage. See **Testing Your Work** below and the test pattern in the language reference.

## Documentation

Good documentation is required at every level. It's not optional polish. Don't go into too much detail; a short, precise description is better than a long one. If a sentence doesn't add meaning beyond what the code already says, cut it.

**Toolset class**: Write 1-3 sentences describing what the toolset does and the domain it covers. An LLM will often see only the toolset name and this description without ever loading its tools, so it needs to stand on its own. Describe the domain and the kinds of operations the toolset supports. Don't enumerate tool names; the tools speak for themselves.

**Each tool**: Write a clear description of what the tool does, document every parameter, and document the return value. Focus on meaning and units.

The test for every line: **could a competent reader infer this from the signature, names, and types alone? If yes, cut it.** LLMs over-document by default; resist it. A doc line earns its place only by stating what the code cannot. So cut signature restatement (types, defaults, optionality), usage and chaining narration (how tools combine is visible in the signatures), worked examples of the obvious, and speculation about what a field might contain instead of what it is.

**Document what the code does, not why you wrote it that way.** "Iterates the subclasses directly because the asset registry misses unloaded types" is implementation rationale, not contract. Say what the tool does; cut the reasoning.

Keep what can't be inferred: units, ranges, non-obvious encodings (e.g. "a single space-separated string"), what an empty or null result means, and domain meaning the name doesn't carry.

```cpp
// Over-documented: every line restates the signature or narrates usage.
/**
 * Runs a cheat. @param CheatName The cheat name (case-insensitive), pass it to run the cheat.
 * @param Args Optional arguments; fill in the slots from the Args hint (e.g. "<float F>" -> "2.0",
 *             "<float A> <float B>" -> "1 2"). Empty string for no arguments.
 */
// Trimmed: only the non-inferable facts remain.
/**
 * Runs a cheat on the local player, as if typed into the console.
 * @param CheatName The cheat command name.
 * @param Args Arguments as a single space-separated string. Empty for none.
 */
```

**Structs**: Document the struct itself (what it represents and when it's used) and every field (meaning and units where applicable). UPROPERTY metadata such as `ClampMin` and `ClampMax` is extracted automatically and included in the schema. Use it rather than restating constraints in the doc comment.

## Language Specifics

Once the language is chosen, read the matching reference before writing code. Each one has the class layout, registration, error handling and test pattern for UE 5.9, and the details matter (for example, how an error raised in a direct C++ call is captured in a test):

- `references/cpp-toolsets.md`: C++ toolsets, including exposing an existing function library or subsystem.
- `references/python-toolsets.md`: Python toolsets, including async tools.

## Testing Your Work

Tests are how you verify the toolset actually works and catch regressions when things change. Work in a tight loop: write code, compile if needed, run the tests, read the failures, fix them, and repeat until everything passes.

### Live Editor (preferred)

Running tests against a live editor instance using `unreal-mcp` is the fastest way to iterate. Changes to existing code compile with Live Coding or hot-reload without restarting, and results come back immediately; a new C++ `UFUNCTION` still needs an editor restart. This flow works for both C++ and Python tests.

Run tests via MCP:

1. Call `AutomationTestToolset.AutomationTestToolset.DiscoverTests`. This is required before any other test tool; skipping it causes empty results.
2. Call `ListTests` filtered to your toolset name to confirm the tests are discovered.
3. Call `RunTests` with the full test paths.
4. Poll `GetTestStatus`, then call `GetTestResults` for detailed per-test errors and warnings.

When iterating on Python tests, call `AutomationTestToolset.AutomationTestToolset.DiscoverTests(bForceRediscover)` with `bForceRediscover` set to true after reloading so the automation system picks up any added or removed tests.

### Command Line (no running editor)

When no editor is running, the command line launches a headless editor instance, runs the specified tests, and exits. It's slower due to startup time (~30 seconds) but requires no running editor and is useful in CI or when the editor isn't available.

Use `UnrealEditor-Cmd` with `-ExecCmds` to invoke the automation test system directly:

``` bash
UnrealEditor-Cmd.exe <Project>.uproject -ExecCmds="Automation RunTests AIAssistant.Toolsets.MyToolset;quit" -Unattended -NullRHI
```

Replace `AIAssistant.Toolsets.MyToolset` with the test filter matching your toolset's spec name. Check how existing tests in the same plugin are run to confirm the right flags and filter prefix for the project.

## Troubleshooting

| Error | Cause | Solution |
|---|---|---|
| A tool is missing from `describe_toolsets` | Class not registered, or the function lacks `AICallable` | Register the class and mark the function; run `ModelContextProtocol.RefreshTools`. |
| A new C++ tool is missing after a Live Coding compile | Live Coding doesn't register new `UFUNCTION`s | Restart the editor (ask first). |
| A test expects an error that never arrives | The tool was called directly, outside a script frame | Wrap the call in `FToolCallExceptionHandler::CaptureErrorsIn`; see `references/cpp-toolsets.md`. |
| A tool shows as `execute` when it only reads | No access mode declared | Add `AIAccessMode` in C++ or `mode=` in Python. |
| A Python edit doesn't take effect | Package not reloaded | Run `reload_remote.py` for the plugin, then rediscover tests. |

## Limitations

- If an API you need isn't exposed to C++ or Python, stop and tell the user; workarounds make fragile tools.
- Instance dispatch (`UsesInstanceDispatch`) fits subsystems but makes the tool depend on live state; prefer static tools.
- Compiling and running tests need a working build of the project; this skill can't verify code it can't compile.

## Reviewing Your Work

Once the code is written and tests pass, step back and read what you've built as a whole before declaring it done. First-pass code often has issues that aren't visible tool-by-tool:

- **Duplicated boilerplate.** Similar patterns repeated across tools that could share a helper.
- **Incomplete test coverage.** A raise path that was added late and never got a test. A success case that only checks one scenario.
- **Duplicate functionality.** A tool that does something another tool in this toolset or another toolset entirely already does.
- **API inconsistency.** Parameter names or types that don't match the conventions used elsewhere in the toolset.
- **Documentation gaps.** A parameter whose description was left vague, or a class docstring that doesn't say enough to be useful on its own.
- **Documentation that restates the code.** The more common failure: a line repeating the type, default, or call sequence; a worked example of something obvious; rationale about why the code is shaped the way it is. Re-read each comment and cut any line a reader could infer from the signature.

Fix anything you find before handing off. A clean second pass is faster than a bug report later.
