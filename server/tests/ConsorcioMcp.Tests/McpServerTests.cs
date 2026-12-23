using System.Net;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using ModelContextProtocol.Client;
using ModelContextProtocol.Protocol;

namespace ConsorcioMcp.Tests;

/// <summary>Calls the tools through a real MCP client over HTTP, with the rules API faked.</summary>
public sealed class McpServerTests : IAsyncLifetime
{
    private readonly string _db = Path.Combine(Path.GetTempPath(), $"proposals-{Guid.NewGuid():N}.db");
    private readonly FakeRules _rules = new();
    private WebApplicationFactory<Program> _app = null!;
    private McpClient _client = null!;

    public async Task InitializeAsync()
    {
        _app = new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
        {
            b.UseSetting("ProposalsDb", _db);
            b.ConfigureServices(s => s.AddHttpClient<RulesClient>().ConfigurePrimaryHttpMessageHandler(() => _rules));
        });
        var transport = new HttpClientTransport(
            new HttpClientTransportOptions { Endpoint = new Uri("http://localhost/mcp") }, _app.CreateClient());
        _client = await McpClient.CreateAsync(transport);
    }

    public async Task DisposeAsync()
    {
        await _client.DisposeAsync();
        await _app.DisposeAsync();
        SqliteConnection.ClearAllPools();
        File.Delete(_db);
    }

    [Fact]
    public async Task Only_register_proposal_is_not_read_only()
    {
        var tools = await _client.ListToolsAsync();
        Assert.Equal(["get_proposal", "register_proposal", "search_rules", "simulate_installments"],
            tools.Select(t => t.Name).Order());
        Assert.Equal(["register_proposal"],
            tools.Where(t => t.ProtocolTool.Annotations?.ReadOnlyHint != true).Select(t => t.Name));
    }

    [Fact]
    public async Task Registers_and_reads_back_a_proposal()
    {
        var saved = await Call("register_proposal", new()
        {
            ["customerName"] = " Ana Teste ", ["credit"] = 80000, ["months"] = 60,
            ["adminFeePercent"] = 15, ["reserveFundPercent"] = 3,
        });
        var id = saved.GetProperty("id").GetInt64();

        var read = await Call("get_proposal", new() { ["id"] = id });
        Assert.Equal("Ana Teste", read.GetProperty("customerName").GetString());
        Assert.Equal(1573.33m, read.GetProperty("simulation").GetProperty("monthlyInstallment").GetDecimal());
    }

    [Fact]
    public async Task Invalid_input_reaches_the_model_as_a_readable_error()
    {
        var r = await _client.CallToolAsync("simulate_installments", new Dictionary<string, object?>
        {
            ["credit"] = 80000, ["months"] = 0, ["adminFeePercent"] = 15,
        });
        Assert.True(r.IsError);
        Assert.Contains("Este simulador só calcula prazos", Text(r));
    }

    [Fact]
    public async Task Search_returns_at_most_three_passages()
    {
        var r = await _client.CallToolAsync("search_rules", new Dictionary<string, object?> { ["question"] = "Posso usar FGTS?" });
        Assert.NotEqual(true, r.IsError);
        Assert.Contains("texto 3", Text(r));
        Assert.DoesNotContain("texto 4", Text(r));
        Assert.Contains("art. 1 da Resolução", Text(r));
    }

    [Fact]
    public async Task Search_drops_passages_far_below_the_best_one()
    {
        _rules.ScoreStep = 1.5;
        var r = await _client.CallToolAsync("search_rules", new Dictionary<string, object?> { ["question"] = "Posso usar FGTS?" });
        Assert.Contains("texto 2", Text(r));
        Assert.DoesNotContain("texto 3", Text(r));
    }

    [Fact]
    public async Task Search_failure_tells_the_model_not_to_answer_from_memory()
    {
        _rules.Status = HttpStatusCode.InternalServerError;
        var r = await _client.CallToolAsync("search_rules", new Dictionary<string, object?> { ["question"] = "Posso usar FGTS?" });
        Assert.True(r.IsError);
        Assert.Contains("fora do ar", Text(r));
    }

    private async Task<JsonElement> Call(string tool, Dictionary<string, object?> args)
    {
        var r = await _client.CallToolAsync(tool, args);
        Assert.True(r.IsError != true, Text(r));
        return JsonDocument.Parse(Text(r)).RootElement;
    }

    private static string Text(CallToolResult r) => string.Concat(r.Content.OfType<TextContentBlock>().Select(c => c.Text));

    private sealed class FakeRules : HttpMessageHandler
    {
        public HttpStatusCode Status { get; set; } = HttpStatusCode.OK;

        public double ScoreStep { set => _step = value; }
        private double _step = 0.5;

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            var passages = Enumerable.Range(1, 6).Select(i =>
                new { source_title = "Resolução", article = $"{i}", content = $"texto {i}", url = "https://example.test", rerank_score = 5 - i * _step });
            return Task.FromResult(new HttpResponseMessage(Status)
            {
                Content = new StringContent(JsonSerializer.Serialize(passages), Encoding.UTF8, "application/json"),
            });
        }
    }
}
