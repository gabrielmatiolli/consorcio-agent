namespace ConsorcioMcp;

public sealed record Simulation(
    decimal Credit,
    int Months,
    decimal AdminFeePercent,
    decimal ReserveFundPercent,
    decimal AdminFeeTotal,
    decimal ReserveFundTotal,
    decimal Total,
    decimal MonthlyInstallment,
    decimal LastInstallment)
{
    /// <summary>Without this, the model explains the difference as a yearly adjustment.</summary>
    public string? LastInstallmentNote => LastInstallment == MonthlyInstallment
        ? null
        : "A última parcela difere só pelo arredondamento dos centavos. Não é reajuste.";
}

/// <summary>
/// Level installments: credit + administration fee + reserve fund, split over the term.
/// It leaves out insurance and the yearly adjustment of the credit, which vary by contract.
/// </summary>
public static class Simulator
{
    public const decimal MaxCredit = 10_000_000m;
    public const int MaxMonths = 300;

    public static Simulation Run(decimal credit, int months, decimal adminFeePercent, decimal reserveFundPercent)
    {
        Check(credit is > 0 and <= MaxCredit, $"Este simulador só calcula créditos (credit) acima de 0 e até {MaxCredit:0} reais.");
        Check(months is >= 1 and <= MaxMonths, $"Este simulador só calcula prazos (months) de 1 a {MaxMonths}.");
        Check(adminFeePercent is >= 0 and <= 100, "adminFeePercent é a taxa total do plano, em %, de 0 a 100.");
        Check(reserveFundPercent is >= 0 and <= 100, "reserveFundPercent é o total do plano, em %, de 0 a 100.");

        var fee = Round(credit * adminFeePercent / 100);
        var reserve = Round(credit * reserveFundPercent / 100);
        var total = Round(credit) + fee + reserve;
        var monthly = Round(total / months);
        // The last installment absorbs the rounding, so the installments add up to the total.
        var last = total - monthly * (months - 1);
        return new(Round(credit), months, adminFeePercent, reserveFundPercent, fee, reserve, total, monthly, last);
    }

    private static decimal Round(decimal value) => Math.Round(value, 2, MidpointRounding.AwayFromZero);

    private static void Check(bool ok, string message)
    {
        if (!ok) throw new ArgumentException(message);
    }
}
