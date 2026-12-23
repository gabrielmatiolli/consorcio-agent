using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Unicode;
using ConsorcioMcp;
using ModelContextProtocol;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(sp =>
    new ProposalStore(sp.GetRequiredService<IConfiguration>()["ProposalsDb"] ?? "proposals.db",
        sp.GetRequiredService<TimeProvider>()));
builder.Services.AddHttpClient<RulesClient>((sp, http) =>
{
    http.BaseAddress = new Uri(sp.GetRequiredService<IConfiguration>()["RagUrl"] ?? "http://localhost:8000");
    // The first search loads the embedding and reranking models.
    http.Timeout = TimeSpan.FromSeconds(120);
});

// Accents go out as written: "\u00E3" costs the model more tokens and is harder to read.
var json = new JsonSerializerOptions(McpJsonUtilities.DefaultOptions) { Encoder = JavaScriptEncoder.Create(UnicodeRanges.All) };
builder.Services.AddMcpServer().WithHttpTransport().WithTools<ConsorcioTools>(json);

var app = builder.Build();

app.MapGet("/health", () => new { status = "ok" });
app.MapMcp("/mcp");
app.Run();

public partial class Program;
