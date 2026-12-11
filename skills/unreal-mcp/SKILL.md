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

Pass skill paths exactly as `ListSkills` returns them; they also take forms like `/Script/PCGToolset.PCGSkill` and `/PCGToolset/Skills/Skill_PCGGraphGeneration.Skill_PCGGraphGeneration_C`. For PCG graph work, load `Skill_PCGGraphGeneration` first if `ListSkills` shows it. PCG tools return full results, so work on one graph at a time and ask for specific attributes and point ranges. Turning on data inspection for a node takes effect only after the graph runs again.

### Then discover tools, and dispatch them through `call_tool`

Tool search is on by default, so `tools/list` holds only four meta-tools: `list_toolsets`, `describe_toolsets`, `describe_tools`, and `call_tool`. Toolset tools are **not in `tools/list`**; they are dispatched server-side through `call_tool`. This keeps your context small and the prompt cache warm.

1. `list_toolsets` returns every toolset with its description. Toolset names are `Module.Class` (`EditorToolset.ActorToolset`, `BlueprintToolsets.BlueprintToolset`) or a dotted Python path (`editor_toolset.toolsets.python_scripting.PythonScriptingTools`).
2. `describe_toolsets` takes a list of toolset names and returns each one's tool names and descriptions. Ask for several at once. Pass `include_schemas` only when you need every schema.
3. `describe_tools` takes a list of full tool names (`EditorToolset.ActorToolset.<Tool>`) and returns their input and output schemas. Read the schema before the first call to a tool.
4. Call `call_tool` with `toolset_name` set to the full toolset name, `tool_name` set to the bare tool name, and an `arguments` object that matches the schema. Parameter names are case-sensitive and usually camelCase (`assetPath`, `bForceRediscover`). The result comes back on the same turn.

Always pass `toolset_name`, spelled in full. A dotted `tool_name` with no `toolset_name` (`EditorToolset.EditorAppToolset.StartPIE`) and a short toolset name (`PythonScriptingTools`) both fail with `not found`. Omitting `toolset_name` is only for tools registered directly on the server, and is rejected for `call_tool` itself.

Send every parameter the schema lists under `required`, even ones whose description says they are optional. A missing one fails with `is required by the function input schema` or `needs a default value`. For an object reference you don't mean to set, pass `null`, not `{"refPath": ""}` (which fails with `None is not valid value`); for example `"world": null` resolves to the best play world. For an unused string, pass `""`. If the tool still rejects `null`, it needs a real value.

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
- **Keep calls short.** The client gives up on a call after about two minutes (`The operation timed out`), while the editor may still be working. Split long work: run automation tests a few at a time, and scan or edit assets in batches. If a quick read such as `IsPIERunning` times out, the editor is blocked (a modal dialog, a load, a compile); wait instead of retrying. After any timeout, check the editor's state before retrying, because the call may have finished.

### Verify what you changed

- `EditorToolset.UndoHistoryToolset.GetRecentTransactions` lists your recent edits and the objects and properties each one touched.
- `Engine.LogSubsystem.GetLogEntries(logCategory, pattern)` reads the Output Log for errors after a change.
- `EditorToolset.AssetToolset.ValidateAssets(assetPaths)` runs data validation on changed assets.
- `EditorToolset.EditorAppToolset.CaptureEditorImage` captures the viewport when the result is visual. The scene capture toolset covers views, buffers, and recordings.

### Python in the editor

`editor_toolset.toolsets.python_scripting.PythonScriptingTools.execute_python` runs unsandboxed Python on the game thread with the `unreal` module loaded. Prefer a registered tool when one exists. Use Python to chain dependent tool calls in one round trip, to shrink a large result before it returns, or to reach an `unreal` API no tool exposes.

- Call `editor_toolset.toolsets.python_scripting.PythonScriptingTools.read_me` once per conversation before the first script.
- `script` is a code block object, not a string: `"arguments": {"script": {"content": "import unreal\n..."}}`. A bare string fails with `Unable to import JSON string into CodeBlock property script`.
- Put every import at the top level of the script. Imports inside a function or block, and `from x import *`, are rejected before the script runs.
- Look up APIs before using them: `search_symbols` takes a regex `pattern` (not `query`), and `get_symbol` returns one symbol's signature. Guessed member names are the most common script failure. For example, `unreal.Quat` has `vector_forward()` and `inversed()`, not `get_forward_vector()` or `inverse()`. When unsure, return `dir(obj)` first.
- Inside a script, `await call_tool('Toolset.Tool', **arguments)` calls any registered tool by its full name. The keyword arguments are the tool's own parameters, not `toolset_name` or `arguments`.
- The script's last expression is the result. `print` goes to the Output Log under `LogPython`, not the result.
- Batch many dependent edits into one script rather than many tool calls, but keep each call short (see **Keep calls short**).

### Blueprint graphs

For Blueprints, prefer the Graph DSL (`BlueprintToolsets.BlueprintDslToolset`) to adding nodes and pins one call at a time. Read its `Docs` once, `Read` the scope to get a revision, then `Edit` or `Write`. Each write is one transaction, and a failure leaves the asset unchanged. It also covers widget and level-script Blueprints; a level script's path is `<MapPath>.<MapName>:PersistentLevel.<MapName>`. Animation Blueprints (AnimGraphs, state machines, transition rules) use `AnimBlueprintToolset.AnimBlueprintDslToolset`.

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

A Blueprint's component defaults live on templates, and the path depends on where the component comes from:

- C++ components (inherited, from `CreateDefaultSubobject`): `<Package>.Default__<BP>_C:<SubobjectName>`. The subobject name often differs from the property name (`CharacterMovement` is `CharMoveComp`, `CapsuleComponent` is `CollisionCylinder`), so get the exact path by reading the property on the CDO: `GetProperties` on `<Package>.Default__<BP>_C` with `["CharacterMovement"]` returns its `refPath`.
- Components added in the Blueprint: `<Package>.<BP>_C:<VariableName>_GEN_VARIABLE`, for example `/Game/Items/BP_Pickup.BP_Pickup_C:Mesh_GEN_VARIABLE`. The CDO path fails for these.

## Troubleshooting

| Error | Cause | Solution |
|---|---|---|
| `Unknown tool: describe_toolset` | Tool name from Unreal Engine 5.8 | Use `describe_toolsets` or `describe_tools`. |
| `Toolset '...' not found` | Short toolset name such as `AgentSkillToolset` | Use the full `Module.Class` name from `list_toolsets`. |
| `Tool '...' not found` | Dotted `tool_name` sent without `toolset_name` | Split it: full `toolset_name`, bare `tool_name`. |
| `Invalid arguments` / `unrecognized parameter(s)` | Parameter name guessed or wrong case | Read the schema with `describe_tools` and match it exactly. The error lists the valid names. |
| `is required by the function input schema` / `needs a default value` | A listed parameter was left out | Send it; use `null` for object references and `""` for strings you don't need. |
| `is not a valid 8-4-4-4-12 hyphenated GUID` for a parameter you left out | The optional struct's advertised default is invalid (seen on `LevelToolset.GetActorsInFolder`'s `levelInstance`) | Pass that parameter as `null`. |
| `Unable to import JSON string into CodeBlock property script` | `execute_python` got a string | Send `{"script": {"content": "..."}}`. |
| `imports must be at the top level of the script` | Import inside a function or block | Move it to the top of the script. |
| `AttributeError` in a script | Guessed `unreal` API member | Check it with `get_symbol` or `dir()`, then retry. |
| `The operation timed out` | Long work (test batch, Live Coding compile) ran past the client's ~2-minute limit, or the editor is blocked | Check what finished. Split long work; for a blocked editor, wait. |
| `is not valid Object for property 'Instance'` on a Blueprint component | Wrong template path: property name used instead of subobject name, or CDO path used for a Blueprint-added component | Read the component property on the CDO for its `refPath`, or use `<BP>_C:<Var>_GEN_VARIABLE`. See **Examples**. |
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
