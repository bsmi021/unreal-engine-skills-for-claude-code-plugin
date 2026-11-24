---
name: unreal-mcp
description: "Use this skill whenever the user wants something done to their actual Unreal Engine project, such as editing, creating, inspecting, running, testing, profiling, rendering or recompiling through the live editor's MCP connection. If a request names a project asset (BP_, WBP_, M_, MI_, NS_, MS_, SM_, SK_, ABP_, CR_, ST_, L_), a level, an actor, a PlayerStart, a .uproject or a UE C++ class, assume it lives in the user's editor. Use this skill to make the change there instead of describing steps or writing code for the user to apply. This covers every editor area: actors and levels, Blueprints, UMG widgets and their MVVM/ViewModel bindings, materials, Niagara, MetaSound, PCG, Sequencer, StateTree, Control Rig, GAS, meshes, automation tests, CSV profiling, Movie Render Queue, Live Coding and undo history. Do not use it for general UE knowledge, release news or concept explanations, for scripts or snippets the user will paste in themselves, or for Unity, Godot, web widgets or non-game blueprints."
metadata:
  author: Thomas Mansencal (Epic Games)
  tags: [unreal-engine, mcp, editor-automation, gamedev]
---

# Unreal MCP

## Purpose

You are wired into a live Unreal Editor through the `unreal-mcp` MCP server. The server exposes every tool registered with the editor's `ToolsetRegistry`: actors, assets, Blueprints, materials, Niagara, MetaSound, PCG, Sequencer, Control Rig, StateTree, UMG, GAS, automation tests, Live Coding, profiling, source control, Python, and more. How many depends on the plugins the project enables. Use it to inspect and mutate live editor state instead of telling the user to do it manually.

This skill targets Unreal Engine 5.9. For 5.8 and older, see **Older engines** at the end.

The connection can appear as `unreal-mcp-proxy` when an MCP proxy is installed. Use that connection for Unreal tools. See `references/setup.md` for installation.

## Prerequisites

Unreal Engine 5.9 with the editor running, the `ModelContextProtocol` and `AllToolsets` plugins enabled, the MCP server started, and a client entry for `unreal-mcp` (or `unreal-mcp-proxy`). `references/setup.md` covers each step. If no Unreal tools are reachable, set that up before anything else instead of describing manual steps.

## Usage

### First step every time: load the matching Agent Skill

The engine and project ship **Agent Skills**: instructions for a domain or workflow that the tools can't teach (PCG, Niagara, MetaSound, Sequencer, UMG/MVVM, Blueprints, Materials, source control, diffing, builds, logs, headless runs, and whatever the project adds). A relevant skill's instructions take precedence over your generic defaults.

1. Call `ToolsetRegistry.AgentSkillToolset.ListSkills` through `call_tool` (no arguments). Each entry maps a skill path to a one-line description.
2. If one fits the task, call `ToolsetRegistry.AgentSkillToolset.GetSkills(skillPaths)` with its path and follow it. Paths starting with `/Skills/` are Markdown skills; their instructions give absolute paths to the scripts and pages beside them.
3. Do this whenever you start unfamiliar work in a project, not just once.

### Then discover tools, and dispatch them through `call_tool`

Tool search is on by default, so `tools/list` holds only four meta-tools: `list_toolsets`, `describe_toolsets`, `describe_tools`, and `call_tool`. Toolset tools are **not in `tools/list`**; they are dispatched server-side through `call_tool`. This keeps your context small and the prompt cache warm.

1. `list_toolsets` returns every toolset with its description. Toolset names are `Module.Class` (`EditorToolset.ActorToolset`, `BlueprintToolsets.BlueprintToolset`) or a dotted Python path (`editor_toolset.toolsets.python_scripting.PythonScriptingTools`).
2. `describe_toolsets` takes a list of toolset names and returns each one's tool names and descriptions. Ask for several at once. Pass `include_schemas` only when you need every schema.
3. `describe_tools` takes a list of full tool names (`EditorToolset.ActorToolset.<Tool>`) and returns their input and output schemas. Read the schema before the first call to a tool.
4. Call `call_tool` with `toolset_name` set to the toolset, `tool_name` set to the bare tool name, and an `arguments` object that matches the schema. Parameter names are case-sensitive and usually camelCase (`assetPath`, `bForceRediscover`). The result comes back on the same turn.

Omitting `toolset_name` is only for tools registered directly on the server, and is rejected for `call_tool` itself.

Missing tools do not prove that the editor is stopped. Check the configured `unreal-mcp` or `unreal-mcp-proxy` connection and follow `references/operations.md`. For first-time configuration, follow `references/setup.md`.

## Safety rules

Every tool's descriptor carries `annotations.accessMode`: `read`, `write`, or `execute`. Use it to decide how carefully to call the tool.

- **Read** tools are safe to call freely, and in parallel when the calls don't depend on each other.
- **Write** tools mutate editor or asset state. Serialize them when they touch the same asset or level, and check each result before the next.
- **Execute** tools run arbitrary work (console commands, Python, test runs, graph execution). Read what they will do before calling them.
- **Always confirm with the user first**, whatever the tag says: submitting, reverting, deleting, branching or merging in source control; deleting assets, files or folders; downloading files; exiting the editor; and any `execute_python` script that mutates many assets. These are hard to undo.

Also:

- **Save first, then save again.** Have the user save (or call `EditorToolset.AssetToolset.SaveAsset(assetPath)`) before any bulk change, and again after. MCP edits are not always undoable, especially across compilation boundaries.
- **Wait for compilation.** If C++ or shader compilation is in flight, tool calls hang or fail in confusing ways. To rebuild C++ from the running editor, call `LiveCodingToolset.LiveCodingToolset.CompileLiveCoding` and wait on its result instead of asking the user to switch to the IDE. It blocks until the compile finishes and returns MSVC diagnostics. Check `LiveCodingToolset.LiveCodingToolset.IsLiveCodingReady` first if the session just started.
- **Control concurrent calls.** MCP accepts concurrent requests and synchronizes dispatch, but request order does not guarantee completion order. Serialize dependent calls. Several agents can share one editor; their conflicting changes can collide.
- **Always check the result.** Many tools return a status that flips between success and failure with no error on the wire. Treat anything that isn't an explicit success as a stop.
- **Mind PIE.** Editor-only tools behave differently while Play-in-Editor runs. Check `EditorToolset.EditorAppToolset.IsPIERunning` when a result looks wrong.

### Verify what you changed

- `EditorToolset.UndoHistoryToolset.GetRecentTransactions` lists your recent edits and the objects and properties each one touched.
- `ConsoleToolset.LogsToolset.GetLogEntries(logCategory, pattern)` reads the Output Log for errors after a change.
- `EditorToolset.AssetToolset.ValidateAssets(assetPaths)` runs data validation on changed assets.
- `EditorToolset.EditorAppToolset.CaptureEditorImage` captures the viewport when the result is visual. The scene capture toolset covers views, buffers, and recordings.

### Python in the editor

`editor_toolset.toolsets.python_scripting.PythonScriptingTools.execute_python` runs unsandboxed Python on the game thread with the `unreal` module loaded. Prefer a registered tool when one exists. Use Python to chain dependent tool calls in one round trip, to shrink a large result before it returns, or to reach an `unreal` API no tool exposes.

- Call `editor_toolset.toolsets.python_scripting.PythonScriptingTools.read_me` once per conversation before the first script.
- Look up APIs and tools with `editor_toolset.toolsets.python_scripting.PythonScriptingTools.search_symbols` and `editor_toolset.toolsets.python_scripting.PythonScriptingTools.get_symbol` instead of writing calls from memory.
- Inside a script, `await call_tool(name, **arguments)` calls any registered tool by its full name.
- The script's last expression is the result. `print` goes to the Output Log under `LogPython`.

### Blueprint graphs

For plain Blueprints, prefer the Graph DSL (`BlueprintToolsets.BlueprintDslToolset`) to adding nodes and pins one call at a time. Read its `Docs` once, `Read` the scope to get a revision, then `Edit` or `Write`. Each write is one transaction, and a failure leaves the asset unchanged. Widget, Editor Utility Widget, Anim, and level-script Blueprints use `editor_toolset.toolsets.blueprint.BlueprintDslTools` instead.

## Examples

Set a property on one actor. Find the actor with `EditorToolset.LevelToolset.FindActors(filter)` first; then send this `call_tool` request. `values` is a JSON string, and the parameter names come from `describe_tools`:

```json
{
  "toolset_name": "EditorToolset.ObjectToolset",
  "tool_name": "SetProperties",
  "arguments": {
    "instance": { "refPath": "/Game/Maps/L_Playtest.L_Playtest:PersistentLevel.BP_DoorActor_C_1" },
    "values": "{\"bIsLocked\": true}"
  }
}
```

That is `EditorToolset.ObjectToolset.SetProperties(instance, values)`, a write tool: serialize it per asset and save afterwards.

## Troubleshooting

| Error | Cause | Solution |
|---|---|---|
| `Unknown tool: describe_toolset` | Tool name from Unreal Engine 5.8 | Use `describe_toolsets` or `describe_tools`. |
| `Toolset '...' not found` | Short toolset name such as `AgentSkillToolset` | Use the full `Module.Class` name from `list_toolsets`. |
| `Invalid arguments` / unexpected property | Parameter name guessed or wrong case | Read the schema with `describe_tools` and match it exactly. |
| `Not run: the Unreal Editor is running a slow task` | Editor busy compiling, loading, or showing a dialog | Wait for it to finish, then retry once. |
| No Unreal tools, or calls time out | Server stopped, wrong port, or stale proxy catalog | Follow `references/operations.md`. |

## Limitations

- Tools act on the live editor only; nothing runs while it is closed.
- The available toolsets depend on the plugins the project enables, so check the catalog rather than assuming a tool exists.
- Edits are not always undoable, especially across compiles, and `execute_python` is unsandboxed.
- The access-mode tag is a guide, not a guarantee: some inspection tools are tagged `execute`.

## Reference files

- `references/setup.md`: first-time MCP server setup, client configuration, server instructions, and optional proxy installation.
- `references/operations.md`: console commands, settings, proxy recovery, and troubleshooting for missing tools or failed calls.

## Companion skills

- **`create-toolset`**: use when authoring a new toolset or adding tools to an existing one. Covers design principles, C++ and Python conventions, registration, error handling, and testing.
- **`unreal-skill`**: use when creating, updating, or reviewing an Agent Skill.

## Older engines

On Unreal Engine 5.8 and older the meta-tools are `list_toolsets`, `describe_toolset` (one toolset, schemas included), and `call_tool`; there is no `describe_tools`, no `execute_python`, and no Markdown skills. The settings section is `[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]`. Use plugin version 3.x for those engines. <!-- older engines -->
