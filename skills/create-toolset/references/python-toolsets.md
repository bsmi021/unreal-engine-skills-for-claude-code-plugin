# Python Toolsets

Read this before writing a Python toolset. It covers structure, registration, error handling and tests, including async tools.

### Structure

- Decorate the class with `@unreal.uclass()` and inherit from `unreal.ToolsetDefinition`.
- One toolset class per `.py` file.
- All AI-callable tools use `@toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)` (or `WRITE`, `EXECUTE`; a bare `@toolset_registry.tool_call` means `EXECUTE`) followed by `@staticmethod`. The docstring becomes the AI-visible tool description.
- Long-running tools can be `async def`; the decorator exposes them as async tools.
- Private helpers are `@staticmethod` with a `_`-prefixed name, placed at the end of the class.
- **Type annotations are mandatory on every parameter and return value.** Schema generation depends on them entirely.
- **Use standard Python type annotations** (`list[str]`, `dict[str, str]`, etc.) rather than Unreal equivalents like `unreal.Array[str]`. The `@toolset_registry.tool_call` decorator handles the conversion automatically.
```python
@unreal.uclass()
class MyToolset(unreal.ToolsetDefinition):
    """Manages MyThings in the current level. Covers the full lifecycle of these objects:
    querying by name, reading their state, and performing operations on them."""

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
    @staticmethod
    def find_things(name_pattern: str) -> list[MyThing]:
        """Returns all things whose name matches the given pattern.

        Args:
            name_pattern: Substring to match against thing names.

        Returns:
            Matching things, or an empty list if none are found.
        """
        ...

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
    @staticmethod
    def get_thing_info(thing: MyThing) -> MyThingInfo:
        """Returns detailed info about the given thing.

        Args:
            thing: The thing to read state from.

        Returns:
            The thing's current state.
        """
        ...

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.WRITE)
    @staticmethod
    def do_the_thing(thing: MyThing) -> None:
        """Performs the primary operation on the given thing.

        Args:
            thing: The thing to perform the operation on.
        """
        ...
```

## Registration

Registration is never automatic. Add the toolset class to the plugin's registration list and call `unreal.ToolsetRegistry.register_toolset_class` during initialization, typically in an `__init__.py` or `init_unreal.py` alongside other toolsets in the same plugin:

```python
def register_toolsets():
    unreal.ToolsetRegistry.register_toolset_class(MyToolset)

def unregister_toolsets():
    unreal.ToolsetRegistry.unregister_toolset_class(MyToolset)
```

Find the equivalent functions in the plugin you're working in and add your toolset there. Many engine plugins wrap this in `toolset_registry.registration.Registration([...])`; if yours does, call its `unregister()` on shutdown as well as `register()` on startup, so reloading the plugin doesn't leave stale toolsets behind.

## Error Handling

When a tool cannot complete its work, raise an exception directly:

```python
@toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
@staticmethod
def find_things(name_pattern: str) -> list[MyThing]:
    """Returns things whose name matches the given pattern."""
    if not name_pattern:
        raise ValueError("name_pattern must not be empty.")
```

## Tests

Every tool needs test coverage for both the success path and every error path. Write at least one test that confirms the tool does what it says, and a separate test for each condition that raises. Read existing tests in `Plugins/Experimental/Toolsets` for reference. Extend `ToolCallTestCase` and use `assertToolRaisesRuntimeError` to test error paths:

```python
class MyToolsetTestCase(ToolCallTestCase):
    """Test MyToolset toolset."""

    def test_find_things_returns_matches(self):
        """Returns matching things when they exist."""
        results = MyToolset.find_things("expected_name")
        self.assertGreater(len(results), 0)

    def test_find_things_returns_empty_for_no_match(self):
        """Returns an empty list when no things match the pattern."""
        results = MyToolset.find_things("nonexistent")
        self.assertEqual(results, [])

    def test_find_things_raises_on_empty_pattern(self):
        """Raises when name_pattern is empty."""
        with self.assertToolRaisesRuntimeError():
            MyToolset.find_things("")
```

Async tools are tested through the registry: make the test case also derive from `unittest.IsolatedAsyncioTestCase`, `await toolset_registry.execute_tool(toolset_name, tool_name, arguments)`, and expect `toolset_registry.ToolsetToolInvocationError` for error paths. An async tool can call another registered tool the same way, which is how to build on an existing tool instead of duplicating it.

Before re-running tests after editing, reload the plugin's package. The editor won't pick up changes otherwise. Enable Remote Execution in **Edit → Project Settings → Plugins → Python → Enable Remote Execution**, then run:

```bash
python Engine/Plugins/Experimental/ToolsetRegistry/Content/Python/toolset_registry/tests/reload_remote.py your_plugin
```

After adding or renaming a tool, also run `ModelContextProtocol.RefreshTools` (through `ConsoleToolset.ConsoleToolset.RunConsoleCommand`) so the MCP catalog picks it up; the client may need to reconnect.

