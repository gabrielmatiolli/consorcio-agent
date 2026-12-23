using System.Text.Json.Serialization;

namespace ConsorcioMcp;

/// <summary>What the model reads. The citation comes first, ready to copy.</summary>
public sealed record Passage(string Citation, string Article, string Content, string Url);

internal sealed record SearchRow(
    [property: JsonPropertyName("source_title")] string Source,
    [property: JsonPropertyName("article")] string Article,
    [property: JsonPropertyName("content")] string Content,
    [property: JsonPropertyName("url")] string Url,
    [property: JsonPropertyName("rerank_score")] double Score);

/// <summary>Searches the official texts through the rag-consorcio API (project 1).</summary>
public sealed class RulesClient(HttpClient http)
{
    public const int MaxPassages = 3;

    /// <summary>
    /// Passages scoring further than this from the best one are dropped. On project 1's 27
    /// questions, 2 points keep the right article as often as always sending three (26 of 27),
    /// with 1.9 passages on average. The small model mixes in whatever else it is given.
    /// </summary>
    public const double MaxScoreGap = 2;

    public async Task<IReadOnlyList<Passage>> SearchAsync(string question, CancellationToken ct)
    {
        using var response = await http.PostAsJsonAsync("/search", new { question }, ct);
        response.EnsureSuccessStatusCode();
        var rows = await response.Content.ReadFromJsonAsync<List<SearchRow>>(ct) ?? [];
        return [.. rows
            .Take(MaxPassages)
            .Where(r => rows[0].Score - r.Score <= MaxScoreGap)
            .Select(r => new Passage($"art. {r.Article} da {r.Source}", r.Article, r.Content, r.Url))];
    }
}
