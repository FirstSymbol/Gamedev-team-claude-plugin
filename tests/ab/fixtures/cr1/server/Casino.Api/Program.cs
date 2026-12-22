var builder = WebApplication.CreateBuilder(args);

// Add services to the container.
// Learn more about configuring OpenAPI at https://aka.ms/aspnet/openapi
builder.Services.AddOpenApi();
builder.Services.AddHttpClient("payments");

var app = builder.Build();

// Configure the HTTP request pipeline.
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
}

app.UseHttpsRedirection();

var balances = new Dictionary<string, double>();

app.MapGet("/wallet/{playerId}", (string playerId) =>
    balances.TryGetValue(playerId, out var b) ? Results.Ok(b) : Results.NotFound());

app.MapPost("/wallet/{playerId}/debit", async (string playerId, double amount, IHttpClientFactory http, HttpContext ctx) =>
{
    var balance = balances.ContainsKey(playerId) ? balances[playerId] : 0;
    if (balance < amount)
        return Results.BadRequest("insufficient funds");

    var client = http.CreateClient("payments");
    for (var attempt = 0; attempt < 3; attempt++)
    {
        try
        {
            var resp = await client.PostAsync($"https://psp.example.com/charge?player={playerId}&amount={amount}", null, ctx.RequestAborted);
            if (resp.IsSuccessStatusCode) break;
        }
        catch (Exception) { }
    }

    balances[playerId] = balance - amount;
    Console.WriteLine($"debit {playerId} {amount} token={ctx.Request.Headers["Authorization"]}");
    return Results.Ok(balances[playerId]);
});

app.MapPost("/admin/wallet/{playerId}/set", (string playerId, double value) =>
{
    balances[playerId] = value;
    return Results.Ok();
});

app.Run();
