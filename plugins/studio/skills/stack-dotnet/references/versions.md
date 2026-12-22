# .NET version baseline, current vs old patterns, build proof
Read when: writing or reviewing .NET code from memory, a solution targets a TFM or package line new
to you, or an API "should exist" but fails. Naming the version does not stop old APIs; the pairs
below and the installed docs do. Feature lists per version: SKILL.md Version baseline.

## Version record (CCGS style)
| Field | Value |
|---|---|
| Pack baseline (pinned) | `net10.0` (.NET 10 LTS, C# 14, ASP.NET Core 10, EF Core 10); `net11.0` only for a needed feature |
| Latest seen | .NET 11.0.1 STS and 10.0.16 LTS (both 2026-12-08); C# 15 (.NET 11); EF Core 11.0 (Nov 2026) |
| Installed | NOT DETERMINED per machine/repo: `dotnet --list-sdks`, `global.json` `sdk.version`, `<TargetFramework>` |
| Last docs verified | 2026-12-16 (support policy, EF Core releases, LangVersion table, OpenAPI overview) |
| LLM knowledge cutoff | NOT DETERMINED for the running model: read it from your system prompt; every release after it is a gap |
| Support | .NET 10 and 11 to 2028-11-14; EF Core 10 to 2028-11-10, EF Core 11 to 2028-11-14; .NET 8/9 and EF Core 8/9 ended 2026-11-10 |
NOT DETERMINED means the gap is unknown, not absent: verify before relying on memory.
Default C# = the TFM's (net10.0 → 14, net11.0 → 15); never `<LangVersion>latest</LangVersion>` (machine-dependent).

## Current pattern vs old pattern (where models most often emit stale code)
| Area | Old (do not write in new code) | Current | Since |
|---|---|---|---|
| Hosting | `Startup.cs`, `WebHost.CreateDefaultBuilder`, `ConfigureServices/Configure` | `WebApplication.CreateBuilder(args)` + top-level `Program.cs` | 6 |
| OpenAPI | Swashbuckle `AddSwaggerGen`/`UseSwagger`; `.WithOpenApi(op => ...)` | `AddOpenApi()` + `MapOpenApi()` (Microsoft.AspNetCore.OpenApi), OpenAPI 3.1; per-endpoint `AddOpenApiOperationTransformer` | 9; `WithOpenApi` = ASPDEPR002 in 10 |
| Endpoints | new controllers returning `IActionResult` by habit | minimal APIs: `MapGroup`, `TypedResults` + `Results<...>`, `AddValidation()` (follow the project if it is controller-based) | 7; validation 10 |
| HTTP resilience | `Microsoft.Extensions.Http.Polly` `AddPolicyHandler`, hand-rolled retry loops | `AddStandardResilienceHandler()` + `Retry.DisableForUnsafeHttpMethods()` (aspnetcore-apis) | 8 |
| Time | `DateTime.UtcNow` in logic, `ISystemClock` | inject `TimeProvider` (tests: `FakeTimeProvider`) | 8 |
| IDs | `Guid.NewGuid()` for indexed keys | `Guid.CreateVersion7()` | 9 |
| Caching | hand-rolled `IMemoryCache` + `IDistributedCache` get-or-set | `HybridCache` (`AddHybridCache`, stampede protection) | 9 |
| EF Core queries | `FromSqlRaw($"...{x}")`; load-modify-save for bulk; `GroupJoin`+`DefaultIfEmpty` | `FromSql($"...")` (parameterized); `ExecuteUpdateAsync`/`ExecuteDeleteAsync`; `LeftJoin` | 7; `LeftJoin` 10 |
| Serialization | Newtonsoft.Json on the server; `BinaryFormatter` | `System.Text.Json` (source-gen for AOT/trim); `BinaryFormatter` removed | 9 |
| Tests | xUnit v2 + VSTest | xUnit v3 on Microsoft.Testing.Platform (runner in `global.json`; testing-dotnet) | 10 SDK |
| C# | field + ctor boilerplate; `new List<T> { }`; backing fields for simple validation | primary constructors, collection expressions `[..]`, `field` keyword, `extension(T x) { }` blocks | 12; 14 |
A row applies only from its version on: a `netstandard2.1` library shared with Unity stays on C# 9 rules (unity-interop).

## Verify on the target version (before claiming "works")
1. SDK and TFM: `dotnet --info` (or `--list-sdks`), `global.json`, `<TargetFramework>` in the csproj or
   `Directory.Build.props`; package versions in `Directory.Packages.props`.
2. API facts from the installed version, not memory: learn.microsoft.com with `?view=net-10.0` /
   `?view=aspnetcore-10.0` (the TFM's line), or the package XML docs under
   `~/.nuget/packages/<id>/<version>/lib/<tfm>/`.
3. Build: `dotnet build -c Release` → 0 errors; no new obsolete/deprecation warnings in touched files
   (grep `CS0618`, `SYSLIB`, `ASPDEPR`).
4. Tests: touched tests with `dotnet test --filter`, full suite once at V2+ (team-protocol §Checks); Testcontainers for data behaviour.
5. Packages: `dotnet list package --vulnerable`, then `--outdated` (separate runs) after adding or
   upgrading; TFM or OpenAPI-affecting change → diff the regenerated OpenAPI document.

## Sources
- .NET support policy (versions, patches, end dates; checked 2026-12-16) https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core
- EF Core releases and planning https://learn.microsoft.com/en-us/ef/core/what-is-new/
- Configure C# language version (default per TFM, avoid `latest`) https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/configure-language-version
- ASP.NET Core OpenAPI overview (`AddOpenApi`/`MapOpenApi`) https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/overview
- Breaking change: `WithOpenApi` deprecated (ASPDEPR002) https://learn.microsoft.com/en-us/dotnet/core/compatibility/aspnet-core/10/withopenapi-deprecated
- CCGS VERSION.md (record format) https://github.com/Donchitos/Claude-Code-Game-Studios/blob/main/docs/engine-reference/unity/VERSION.md
