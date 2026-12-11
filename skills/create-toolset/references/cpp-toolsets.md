# C++ Toolsets

Read this before writing a C++ toolset. It covers structure, exposing an existing function library, async tools, registration, JSON converters, error handling and tests.

### Structure

- Derive from `UToolsetDefinition` (from `ToolsetRegistry/ToolsetDefinition.h`). To expose an existing `UBlueprintFunctionLibrary` or subsystem instead, add `IToolsetProvider` (from `ToolsetCore/ToolsetProvider.h`) to its base list; see **Exposing an existing function library** below.
- One toolset class per `.h` / `.cpp` file.
- All AI-callable tools are **static methods** marked with `UFUNCTION(meta = (AICallable, AIAccessMode = "Read"))` (or `"Write"`, `"Execute"`). The function's doc comment becomes the AI-visible tool description. Write it clearly.
- Private helpers are static methods without `UFUNCTION(meta = (AICallable))`. Simply omit the macro and they won't be exposed. Mark a `UFUNCTION` with `meta = (AIIgnore)` to exclude it and silence validation.
- Use `AIRuntimeCallable` instead of `AICallable` for a tool that must also work in cooked builds; it implies `AICallable`, and only these tools reach the runtime manifest.
- Adding or renaming a `UFUNCTION` needs a full editor restart; Live Coding only picks up changes to existing function bodies. Ask the user before restarting the editor.
```cpp
/**
 * Snapshot of a MyThing's current state, returned by GetThingInfo.
 */
USTRUCT(BlueprintType)
struct FMyThingInfo
{
    GENERATED_BODY()

    /** How thing-like this thing is. */
    UPROPERTY(meta=(ClampMin="0.0", ClampMax="1.0")) float Thinginess;

    /** Things that belong to this thing. */
    UPROPERTY() TArray<UMyThing*> SubThings;
};

/**
 * Manages MyThings in the current level. Covers the full lifecycle of these objects:
 * querying by name, reading their state, and performing operations on them.
 */
UCLASS(BlueprintType, MinimalAPI)
class UMyToolset : public UToolsetDefinition
{
    GENERATED_BODY()

public:
    /**
     * Returns all things whose name matches the given pattern.
     * @param NamePattern Substring to match against thing names.
     * @return Matching things, or an empty array if none are found.
     */
    UFUNCTION(meta = (AICallable, AIAccessMode = "Read"), Category = "MyToolset")
    static TArray<UMyThing*> FindThings(const FString& NamePattern);

    /**
     * Returns detailed info about the given thing.
     * @param Thing The thing to read state from.
     * @return The thing's current state.
     */
    UFUNCTION(meta = (AICallable, AIAccessMode = "Read"), Category = "MyToolset")
    static FMyThingInfo GetThingInfo(UMyThing* Thing);

    /**
     * Performs the primary operation on the given thing.
     * @param Thing The thing to perform the operation on.
     */
    UFUNCTION(meta = (AICallable, AIAccessMode = "Write"), Category = "MyToolset")
    static void DoTheThing(UMyThing* Thing);
};
```

## Exposing an existing function library

A `UBlueprintFunctionLibrary` or an editor subsystem can become a toolset without a new class. Add `IToolsetProvider` to its bases, mark the functions to expose with `AICallable` and `AIAccessMode`, and register the class as in **Registration** below. Functions without `AICallable` stay hidden. This is how engine scripting libraries such as Sequencer scripting and source control appear as toolsets.

```cpp
UCLASS()
class UMyThingLibrary : public UBlueprintFunctionLibrary, public IToolsetProvider
{
    GENERATED_BODY()

public:
    /** Returns the things in the current level. */
    UFUNCTION(BlueprintCallable, meta = (AICallable, AIAccessMode = "Read"))
    static TArray<UMyThing*> GetAllThings();
};
```

The toolset's name is `<Module>.<Class>` without the `U` prefix, for example `MyModule.MyThingLibrary`. `IToolsetProvider` can also hide tools or the whole toolset per permission provider (`GetToolsToHide`, `IsToolsetHidden`), and can dispatch tools to a live object instead of the class default (`UsesInstanceDispatch`, `ResolveToolDispatchTarget`), which suits a subsystem. Read its header before using those.

Exposing an existing class doesn't relax the rest of this skill. Each tool still validates its inputs and the state it depends on (no PIE session, missing subsystem) and raises its own clear error, and each of those errors gets a test. Don't rely on the registry's generic dispatch failure as the tool's error message.

## Async Tool Calls

Most tools are synchronous: they run on the game thread and return a value directly. Use async for long-running operations such as capturing a screenshot or waiting for an editor state change.

Async tools return a subclass of `UAsyncFunctionResult` (AsyncFunctionResult module) instead of the value directly. Many result types already exist (`UAsyncFunctionResultString`, `UAsyncFunctionResultJson`, `UToolCallAsyncResultImage`, ...), and new ones can be created by subclassing `UAsyncFunctionResult` for any value type. Check the existing types before creating a new one.

The declaration looks like any other tool, just with an async result return type:

```cpp
/**
 * Renders an image of the given thing.
 * @param Thing The thing to capture.
 * @return An image of the thing.
 */
UFUNCTION(meta = (AICallable, AIAccessMode = "Read"), Category = "MyToolset")
static UToolCallAsyncResultImage* CaptureThingImage(UMyThing* Thing);
```

Unlike synchronous tools, success and failure are both communicated through the result object. Call `SetValue()` on success and `SetError()` on failure.

```cpp
UToolCallAsyncResultImage* UMyToolset::CaptureThingImage(UMyThing* Thing)
{
    UToolCallAsyncResultImage* Result = NewObject<UToolCallAsyncResultImage>();

    if (!IsRenderingEnabled())
    {
        Result->SetError(TEXT("Rendering is not enabled."));
        return Result;
    }

    // Initiate the capture; call Result->SetValue(image) on completion.
    return Result;
}
```

The right implementation approach depends on the system being exercised. Look at existing toolsets for real examples before writing any code.

## Registration

Toolsets can be registered and unregistered dynamically at any time. A common pattern is to do it in module startup and shutdown:

```cpp
class FMyToolsetModule : public IModuleInterface
{
    void StartupModule()
    {
        UToolsetRegistry::RegisterToolsetClass(UMyToolset::StaticClass());
    }

    void ShutdownModule()
    {
        UToolsetRegistry::UnregisterToolsetClass(UMyToolset::StaticClass());
    }
};
```

Check nearby toolsets in the same plugin to see what pattern is used there.

## Custom Type-to-JSON Converters

The ToolsetRegistry automatically converts all Unreal types to and from JSON. You rarely need to think about serialization. JSON converters let you take extra control over how a specific type is represented, typically to produce a cleaner or more AI-friendly schema than the default.

This is an advanced feature and should only be used reactively, when there is a clear need for it, not just because it might be helpful.

Several types already have built-in custom converters. For example:

- **`FToolsetColorConverter`**: unifies `FColor` and `FLinearColor` into a single color representation so the AI doesn't need to know about the byte vs. float distinction.
- **`FToolsetReferenceConverter`**: converts all UObject\* and UClass\* properties to typed soft path objects rather than the raw strings you'd otherwise get.
- **`FToolsetTransformConverter`**: exposes `FTransform` location, rotation, and scale as optional fields, which is much more ergonomic than requiring all three components every time.

When you need custom serialization for a type not already covered, subclass `FToolsetJsonConverter` (from `ToolsetRegistry/ToolsetJsonConverter.h`) and register it alongside your toolset. Read one of the existing converters in the ToolsetRegistry plugin source before writing your own. The interface has several moving parts and the existing implementations are the best guide.

## Error Handling

When a tool cannot complete its work (invalid input, missing asset, precondition not met), raise a script error and return immediately with a null or default value:

```cpp
TArray<UMyThing*> UMyToolset::FindThings(const FString& NamePattern)
{
    if (NamePattern.IsEmpty())
    {
        UKismetSystemLibrary::RaiseScriptError(TEXT("NamePattern must not be empty."));
        return {};
    }
}
```

## Tests

Before running tests, compile your changes with `LiveCodingToolset.LiveCodingToolset.CompileLiveCoding`. It blocks until done and surfaces MSVC diagnostics. Fix any compile errors before proceeding.

Every tool needs test coverage for both the success path and every error path. Write at least one test that confirms the tool does what it says, and a separate test for each condition that raises. Use the `BEGIN_DEFINE_SPEC` / `END_DEFINE_SPEC` pattern.

`RaiseScriptError` only reports when a script stack frame exists. The registry sets one up when it dispatches a tool, but a test that calls the C++ function directly has none, so the error is silently dropped and `AddExpectedError` never sees it. Call the tool inside `UE::ToolsetRegistry::FToolCallExceptionHandler::CaptureErrorsIn` (`ToolsetRegistry/ToolCallExceptionHandler.h`) and check `GetException()`, as the engine's toolset tests do. Read existing tests in `Plugins/Experimental/Toolsets` for reference. Place tests near the toolset and follow the convention in the same plugin:

```cpp
BEGIN_DEFINE_SPEC(
    FMyToolsetSpec,
    "AIAssistant.Toolsets.MyToolset",
    EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
END_DEFINE_SPEC(FMyToolsetSpec)

void FMyToolsetSpec::Define()
{
    Describe("FindThings", [this]()
    {
        It("returns matching things", [this]()
        {
            TArray<UMyThing*> Results = UMyToolset::FindThings(TEXT("expected_name"));
            TestFalse(TEXT("Result is not empty"), Results.IsEmpty());
        });

        It("returns an empty array when no things match", [this]()
        {
            TArray<UMyThing*> Results = UMyToolset::FindThings(TEXT("nonexistent"));
            TestTrue(TEXT("Result is empty"), Results.IsEmpty());
        });

        It("raises when the name pattern is empty", [this]()
        {
            UE::ToolsetRegistry::FToolCallExceptionHandler Handler;
            Handler.CaptureErrorsIn([]() { UMyToolset::FindThings(TEXT("")); });
            TestTrue(TEXT("raised"), Handler.GetException().Contains(TEXT("NamePattern must not be empty")));
        });
    });
}
```

