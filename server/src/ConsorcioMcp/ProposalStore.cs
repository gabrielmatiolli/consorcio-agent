using System.Globalization;
using Microsoft.Data.Sqlite;

namespace ConsorcioMcp;

public sealed record Proposal(long Id, string CustomerName, DateTimeOffset CreatedAt, Simulation Simulation);

/// <summary>Fictitious proposals in a local SQLite file. Money is stored as text to keep it exact.</summary>
public sealed class ProposalStore
{
    private readonly string _connectionString;
    private readonly TimeProvider _time;

    public ProposalStore(string path, TimeProvider time)
    {
        _connectionString = new SqliteConnectionStringBuilder { DataSource = path }.ToString();
        _time = time;
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = """
            CREATE TABLE IF NOT EXISTS proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                credit TEXT NOT NULL,
                months INTEGER NOT NULL,
                admin_fee_percent TEXT NOT NULL,
                reserve_fund_percent TEXT NOT NULL
            )
            """;
        cmd.ExecuteNonQuery();
    }

    public Proposal Add(string customerName, Simulation s)
    {
        var createdAt = _time.GetUtcNow();
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = """
            INSERT INTO proposals (customer_name, created_at, credit, months, admin_fee_percent, reserve_fund_percent)
            VALUES ($name, $at, $credit, $months, $fee, $reserve) RETURNING id
            """;
        cmd.Parameters.AddWithValue("$name", customerName);
        cmd.Parameters.AddWithValue("$at", createdAt.ToString("O", CultureInfo.InvariantCulture));
        cmd.Parameters.AddWithValue("$credit", Text(s.Credit));
        cmd.Parameters.AddWithValue("$months", s.Months);
        cmd.Parameters.AddWithValue("$fee", Text(s.AdminFeePercent));
        cmd.Parameters.AddWithValue("$reserve", Text(s.ReserveFundPercent));
        return new((long)cmd.ExecuteScalar()!, customerName, createdAt, s);
    }

    public Proposal? Find(long id)
    {
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = """
            SELECT id, customer_name, created_at, credit, months, admin_fee_percent, reserve_fund_percent
            FROM proposals WHERE id = $id
            """;
        cmd.Parameters.AddWithValue("$id", id);
        using var r = cmd.ExecuteReader();
        if (!r.Read()) return null;
        return new(r.GetInt64(0), r.GetString(1), DateTimeOffset.Parse(r.GetString(2), CultureInfo.InvariantCulture),
            Simulator.Run(Money(r.GetString(3)), r.GetInt32(4), Money(r.GetString(5)), Money(r.GetString(6))));
    }

    private SqliteConnection Open()
    {
        var db = new SqliteConnection(_connectionString);
        db.Open();
        return db;
    }

    private static string Text(decimal v) => v.ToString(CultureInfo.InvariantCulture);
    private static decimal Money(string v) => decimal.Parse(v, CultureInfo.InvariantCulture);
}
