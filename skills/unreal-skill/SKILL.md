---
name: unreal-skill
description: "Use this skill when creating, editing, or reviewing an Unreal Engine Agent Skill: instructions the in-editor agent loads through the unreal-mcp server (not Claude Code's own skills under `.claude/skills/`). Trigger when the user wants to add or change a skill the editor agent will use. Concrete triggers: 'create an Agent Skill', 'add a skill for X workflow', 'edit/review this skill', 'make a Python skill class', 'create a skill UAsset', 'register a skill so the editor agent picks it up', 'write a project skill that overrides an engine skill'; writing a `SKILL.md` under a project's or UE plugin's `Skills/` folder or a Python skill under `Python/skills/`; debugging why `GetSkills` returns stale text; calling `CreateSkill` or `UpdateSkill`; designing a skill's name, description, or instructions. SKIP for: authoring a toolset (use create-toolset), using an existing skill at runtime (use unreal-mcp), Claude Code harness skills, or other uses of the word 'skill'."
metadata:
  author: Thomas Mansencal (Epic Games)
  tags: [unreal-engine, agent-skills, mcp, authoring]
---

# Unreal Skill

## Purpose

You are authoring an Unreal Engine Agent Skill: a named, reusable bundle of instructions that packages essential knowledge the agent either doesn't know or needs to pay close attention to. A skill can provide general best practices in a domain, guidance on a specific workflow, or a mix of both.

## Principles

A good skill is:

**Novel**: The content should be things the agent doesn't already know or can't learn by using tools. If the agent could figure it out by calling a tool, don't put it in a skill.

**Collegial**: Write like you're briefing a knowledgeable colleague, not authoring documentation. Assume the reader understands Unreal. Give them what they need to act, not a full explanation of how everything works.

**Flexible**: Skills can include conceptual explanations, step-by-step instructions, or a mix. Use whichever form makes the guidance clearest for the task.

**Durable**: Don't embed property names, tool names, or other details that change over time. Skills that reference specific API names break silently when those names change.

**Agnostic**: Don't reference orchestration systems, role names, model names, or anything about how the agent is wired up. Skills should work regardless of the surrounding infrastructure.

**Parsimonious**: Every token costs context. Put them where they matter most and cut anything that isn't essential or evergreen. If a sentence wouldn't be missed, remove it.

## Prerequisites

A UE 5.9 editor reachable through the `unreal-mcp` server, to list existing skills and create or update UAsset skills. Python skills also need the plugin's Python package, and reloading needs Python Remote Execution enabled. Markdown skills need only the files.

## Usage

### Before You Write

Work through these questions before writing anything.

**1. Does the skill already exist?** Call `ToolsetRegistry.AgentSkillToolset.ListSkills` via MCP (through `call_tool`, as the `unreal-mcp` skill describes) to see every registered skill (the engine ships dozens), then `ToolsetRegistry.AgentSkillToolset.GetSkills(skillPaths)` on anything relevant. If the capability is already covered, point the user to the existing skill rather than creating a new one. The engine's own skill-authoring skill (`UnrealSkillBestPracticesSkill` in the list) is worth loading alongside this one.

**2. Choose the implementation path.** Three paths exist and the choice depends on where the skill lives:

- **Python class**: The right choice when the skill is part of a code plugin. It lives alongside the plugin's Python toolsets, is version-controlled with the plugin, and is registered automatically when the plugin loads.
- **UAsset**: The right choice when the skill is project-specific and doesn't belong in a plugin. Create it directly in the Content Browser using `CreateSkill` via MCP. No code required.
- **Markdown `SKILL.md`**: The right choice for a workflow skill kept as a plain file in the project or a plugin, with scripts beside it. See **Markdown Skills** below.

### Structure

Every Unreal skill has two fields.

**Description**: Loaded at discovery time, before the skill's full instructions are read. One or two sentences that clearly describe what the skill covers and when it applies.

**Instructions**: The skill's payload. The actual guidance the agent follows when the skill is active. Apply the principles above: focus on what tools can't teach and cut anything not essential.

The agent discovers and dispatches tools at runtime through the unreal-mcp meta-tools (`list_toolsets`, `describe_toolsets`, `describe_tools`, `call_tool`), so write instructions that assume the agent will find the tools it needs rather than naming a fixed toolset list.

## Python Skills

A Python skill is a `UAgentSkill` subclass defined in a Python file inside a plugin. Use this path when the skill belongs to a code plugin and should be version-controlled with the plugin.

### Authoring

Decorate the class with `@agent_skill` and inherit from `unreal.AgentSkill`. The two fields from the Structure section map to class attributes:

- The class docstring becomes the `Description`. Keep it to one or two sentences.
- `instructions` is a class attribute string containing the guidance loaded when the skill activates.

```python
import unreal

from toolset_registry.agent_skill import agent_skill

_INSTRUCTIONS = (
    'Do X before Y, because Z.\n'
    'Always verify the result after performing the operation.\n'
)

@agent_skill
class MySkill(unreal.AgentSkill):
    """Provides guidance on doing X in Unreal Engine.
    Apply this skill whenever the user wants to accomplish X."""

    instructions = _INSTRUCTIONS
```

### Registration

Skills register themselves on import. Unless directed otherwise, place skill files in a `skills/` subfolder within the plugin's Python package, import each one explicitly in that subfolder's `__init__.py`, and ensure `init_unreal.py` imports the `skills` package.

### Reloading

After editing a Python skill, reload the plugin's package before verifying. The editor won't pick up changes otherwise. Enable Remote Execution in **Edit → Project Settings → Plugins → Python → Enable Remote Execution**, then run:

```bash
python Engine/Plugins/Experimental/ToolsetRegistry/Content/Python/toolset_registry/tests/reload_remote.py your_plugin
```

## Markdown Skills

A Markdown skill is a folder holding a `SKILL.md`: YAML front matter with `name` and `description`, then the instructions. Scripts that only this skill uses go in `scripts/` beside it. Use this path for workflow skills that don't need a UAsset or plugin code, and that should also be readable by agents outside the editor.

```
<Project>/Skills/my-workflow/SKILL.md
<Project>/Skills/my-workflow/scripts/check.py
```

```markdown
---
name: my-workflow
description: Does X in this project. Use when the user asks for X or Y.
---

# My workflow

Do X before Y, because Z.
```

The editor finds them on every `ListSkills` call, with no registration or reload:

| Folder | Skill path |
|---|---|
| `<Project>/Skills/` | `/Skills/Project/<name>` |
| `<Plugin>/Skills/` of an enabled plugin | `/Skills/<Plugin>/<name>` |
| `Engine/Extras/AgentTools/Skills/` | `/Skills/Engine/<name>` |

`GetSkills` returns the body with relative links rewritten to absolute paths, so link scripts and pages relatively. Put a skill about one plugin's features in that plugin's `Skills/` folder; don't create a plugin only to carry a skill.

The engine marks Markdown skill loading as specific to Unreal Engine 5.9. Prefer a UAsset or Python skill when the skill must survive later engine upgrades.

## UAsset Skills

A UAsset skill is a `UAgentSkill` instance saved as a Content Browser asset. Use this path for project-specific skills that don't belong in a plugin and require no code.

### Authoring

Use `ToolsetRegistry.AgentSkillToolset` via MCP. Start by calling `ListSkills` to see what exists, then either create or update:

Both tools change project content. Call them only after the user asks for or approves the skill.

**Creating**: Call `ToolsetRegistry.AgentSkillToolset.CreateSkill(folderPath, assetName, description, details)`:
- `folderPath`: Content Browser folder, e.g. `/Game/Skills/`
- `assetName`: PascalCase name, e.g. `MyWorkflowSkill`
- `description`: one or two sentences (see Structure above)
- `details`: an object with `instructions`

**Updating**: Call `ToolsetRegistry.AgentSkillToolset.UpdateSkill(skillPath, description, details)`:
- `skillPath`: full path to the skill, e.g. `/Game/Skills/MyWorkflowSkill.MyWorkflowSkill_C`
- `description`: revised description
- `details`: revised object with `instructions`

## Troubleshooting

| Error | Cause | Solution |
|---|---|---|
| `GetSkills` returns old text for a Markdown skill | Another `SKILL.md` resolves to the same key, or you edited a copy outside the scanned roots | Markdown skills are re-read on every call; check the key from `ListSkills` and the file path in the returned instructions. |
| A Python skill doesn't appear or keeps old text | The package wasn't reloaded, or the module isn't imported from `skills/__init__.py` | Run `reload_remote.py`, then check the import chain from `init_unreal.py`. |
| `CreateSkill` or `UpdateSkill` rejects arguments | PascalCase or missing fields | Use `folderPath`, `assetName`, `skillPath`, `description` and `details.instructions`, as `describe_tools` shows. |
| A skill is missing from `ListSkills` and `GetSkills` | Its path matches `AgentSkillBlockedNames`, or `AgentSkillAllowedNames` is set and doesn't match it (Editor Preferences > Plugins > Toolset Registry) | Adjust the pattern lists. Block wins over allow. |
| The editor agent ignores the skill | The description doesn't say when it applies | Rewrite the description as a trigger: what the user asks for, then when not to use it. |

## Limitations

- Markdown skill loading is specific to Unreal Engine 5.9; UAsset and Python skills carry across versions.
- `CreateSkill` and `UpdateSkill` change project content, so call them only after the user approves.
- A skill can't grant tools: it only guides the agent toward tools the editor already exposes.

## Reviewing Your Work

Before handing off, verify the skill looks right by calling `GetSkills` on its path. Then read the description and instructions together as the agent will see them:

- **Description**: Does it clearly say when this skill applies? Would an agent reading only the description know whether to activate it for a given task?
- **Instructions**: Do they teach something the agent couldn't learn from the tools? Are they brief enough to be worth the context cost?
