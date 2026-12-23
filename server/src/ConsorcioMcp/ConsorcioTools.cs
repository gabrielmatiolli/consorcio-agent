using System.ComponentModel;
using ModelContextProtocol;
using ModelContextProtocol.Server;

namespace ConsorcioMcp;

/// <summary>
/// The tools the agent sees. An McpException reaches the model as a tool error it can
/// read and correct; any other exception is hidden behind a generic message.
/// </summary>
[McpServerToolType]
public sealed class ConsorcioTools(ProposalStore store, RulesClient rules, ILogger<ConsorcioTools> log)
{
    [McpServerTool(Name = "simulate_installments", ReadOnly = true, Idempotent = true, OpenWorld = false, UseStructuredContent = true)]
    [Description("Calcula a parcela mensal de um consórcio. Não grava nada. Não inclui seguro nem reajuste do crédito.")]
    public Simulation SimulateInstallments(
        [Description("Valor do crédito em reais, ex.: 80000")] decimal credit,
        [Description("Prazo em meses, ex.: 60")] int months,
        [Description("Taxa de administração total do plano, em %, ex.: 15")] decimal adminFeePercent,
        [Description("Fundo de reserva total do plano, em %. Use 0 se a pessoa não informar.")] decimal reserveFundPercent = 0)
        => Simulate(credit, months, adminFeePercent, reserveFundPercent);

    [McpServerTool(Name = "search_rules", ReadOnly = true, Idempotent = true, OpenWorld = false, UseStructuredContent = true)]
    [Description("Busca artigos da Lei 11.795/2008 e da Resolução BCB 285/2023. Use para qualquer pergunta sobre regras de consórcio.")]
    public async Task<IReadOnlyList<Passage>> SearchRules(
        [Description("A pergunta completa, em português")] string question, CancellationToken ct)
    {
        if (question.Trim().Length is < 3 or > 1000)
            throw new McpException("question deve ter entre 3 e 1000 caracteres.");
        try
        {
            return await rules.SearchAsync(question.Trim(), ct);
        }
        catch (Exception e) when (e is HttpRequestException || (e is TaskCanceledException && !ct.IsCancellationRequested))
        {
            log.LogError(e, "rules search failed");
            throw new McpException("A busca de regras está fora do ar. Diga isso à pessoa e não responda de memória.");
        }
    }

    [McpServerTool(Name = "register_proposal", ReadOnly = false, Destructive = false, Idempotent = false, OpenWorld = false, UseStructuredContent = true)]
    [Description("Grava uma proposta fictícia de adesão. Só use quando a pessoa pedir para registrar. A parcela é recalculada pelo servidor.")]
    public Proposal RegisterProposal(
        [Description("Nome do cliente, como a pessoa informou")] string customerName,
        [Description("Valor do crédito em reais")] decimal credit,
        [Description("Prazo em meses")] int months,
        [Description("Taxa de administração total do plano, em %")] decimal adminFeePercent,
        [Description("Fundo de reserva total do plano, em %. Use 0 se a pessoa não informar.")] decimal reserveFundPercent = 0)
    {
        var name = customerName.Trim();
        if (name.Length is < 2 or > 100)
            throw new McpException("customerName deve ter entre 2 e 100 caracteres. Pergunte o nome à pessoa.");
        return store.Add(name, Simulate(credit, months, adminFeePercent, reserveFundPercent));
    }

    [McpServerTool(Name = "get_proposal", ReadOnly = true, Idempotent = true, OpenWorld = false, UseStructuredContent = true)]
    [Description("Consulta uma proposta já registrada pelo número.")]
    public Proposal GetProposal([Description("Número da proposta")] long id)
        => store.Find(id) ?? throw new McpException($"Não existe proposta com o número {id}.");

    private static Simulation Simulate(decimal credit, int months, decimal fee, decimal reserve)
    {
        try
        {
            return Simulator.Run(credit, months, fee, reserve);
        }
        catch (ArgumentException e)
        {
            throw new McpException(e.Message);
        }
    }
}
