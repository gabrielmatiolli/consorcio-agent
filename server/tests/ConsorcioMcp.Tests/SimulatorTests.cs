namespace ConsorcioMcp.Tests;

public class SimulatorTests
{
    [Fact]
    public void Adds_fee_and_reserve_fund_to_the_credit()
    {
        var s = Simulator.Run(80_000m, 60, 15m, 3m);
        Assert.Equal(12_000m, s.AdminFeeTotal);
        Assert.Equal(2_400m, s.ReserveFundTotal);
        Assert.Equal(94_400m, s.Total);
        Assert.Equal(1_573.33m, s.MonthlyInstallment);
        Assert.Equal(1_573.53m, s.LastInstallment);
        Assert.Contains("arredondamento", s.LastInstallmentNote);
        Assert.Null(Simulator.Run(60_000m, 60, 16m, 0m).LastInstallmentNote);
    }

    [Theory]
    [InlineData(100_000, 7, 17.5, 1.3)]
    [InlineData(33_333.33, 180, 20, 0)]
    [InlineData(500, 1, 10, 2)]
    public void Installments_add_up_to_the_total(decimal credit, int months, decimal fee, decimal reserve)
    {
        var s = Simulator.Run(credit, months, fee, reserve);
        Assert.Equal(s.Total, s.MonthlyInstallment * (months - 1) + s.LastInstallment);
    }

    [Theory]
    [InlineData(0, 60, 15, 0)]
    [InlineData(80_000, 0, 15, 0)]
    [InlineData(80_000, 301, 15, 0)]
    [InlineData(80_000, 60, -1, 0)]
    [InlineData(80_000, 60, 15, 101)]
    public void Rejects_invalid_input(decimal credit, int months, decimal fee, decimal reserve)
        => Assert.Throws<ArgumentException>(() => Simulator.Run(credit, months, fee, reserve));
}
