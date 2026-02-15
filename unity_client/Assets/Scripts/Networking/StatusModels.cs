using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Serialization;
using EvoCivTrader.UI.Status;

namespace EvoCiv.Status
{
    // Root object mapped from engine control-plane /status
    public sealed class ControlPlaneStatus
    {
        // Policy / posture
        [JsonPropertyName("market_data_ready")] public bool MarketDataReady { get; set; }
        [JsonPropertyName("paper_execution_enabled")] public bool PaperExecutionEnabled { get; set; }
        [JsonPropertyName("broker_execution_ready")] public bool BrokerExecutionReady { get; set; }
        [JsonPropertyName("live_trading_enabled")] public bool LiveTradingEnabled { get; set; }

        // Freeze and feed quality
        [JsonPropertyName("execution_frozen")] public bool ExecutionFrozen { get; set; }
        [JsonPropertyName("frozen_reason")] public string? FrozenReason { get; set; }
        [JsonPropertyName("feed_quality_state")] public string? FeedQualityState { get; set; }
        [JsonPropertyName("ws_state")] public string? WsState { get; set; }
        [JsonPropertyName("staleness_s")] public double? StalenessSeconds { get; set; }
        [JsonPropertyName("last_market_bar_close_ts")] public string? LastMarketBarCloseTs { get; set; }
        [JsonPropertyName("last_sim_bar_close_ts")] public string? LastSimBarCloseTs { get; set; }

        // Flat surfaces used by current runtime payload
        [JsonPropertyName("drift_state")] public string? DriftState { get; set; }
        [JsonPropertyName("drift_score")] public double? DriftScore { get; set; }
        [JsonPropertyName("drift_reason")] public string? DriftReason { get; set; }
        [JsonPropertyName("drift_top_contributors")] public List<string>? DriftTopContributors { get; set; }
        [JsonPropertyName("drift_reference_profile_id")] public string? DriftReferenceProfileId { get; set; }
        [JsonPropertyName("drift_reference_profile_hash")] public string? DriftReferenceProfileHash { get; set; }

        [JsonPropertyName("nav_total")] public double? NavTotal { get; set; }
        [JsonPropertyName("food_total")] public double? FoodTotal { get; set; }
        [JsonPropertyName("go_score_current")] public double? GoScoreCurrent { get; set; }
        [JsonPropertyName("turnover_today")] public double? TurnoverToday { get; set; }
        [JsonPropertyName("fee_drag_today")] public double? FeeDragToday { get; set; }
        [JsonPropertyName("slippage_drag_today")] public double? SlippageDragToday { get; set; }
        [JsonPropertyName("trades_today")] public int? TradesToday { get; set; }
        [JsonPropertyName("venture_quarantine_active")] public bool? VentureQuarantineActive { get; set; }
        [JsonPropertyName("council_summary")] public string? CouncilSummary { get; set; }

        // Policy runtime (preset surfaced)
        [JsonPropertyName("policy_runtime")] public PolicyRuntimeStatus? PolicyRuntime { get; set; }

        // Binance liveness (instance heartbeat + per-symbol status)
        [JsonPropertyName("binance")] public BinanceStatus? Binance { get; set; }

        // Drift object (optional nested shape)
        [JsonPropertyName("drift")] public DriftStatus? Drift { get; set; }

        // Settlements/admin snapshot
        [JsonPropertyName("settlements")] public SettlementStatus? Settlements { get; set; }
        [JsonPropertyName("admin")] public AdminStatus? Admin { get; set; }

        // Farms + budgets surfaces
        [JsonPropertyName("farms")] public FarmsStatus? Farms { get; set; }
        [JsonPropertyName("farm_budget_rows")] public List<FarmBudgetRow>? FarmBudgetRows { get; set; }

        // Optional packed score object
        [JsonPropertyName("scores")] public ScoreStatus? Scores { get; set; }

        [JsonPropertyName("active_symbols")] public List<string>? ActiveSymbols { get; set; }
        [JsonPropertyName("disabled_symbols")] public List<string>? DisabledSymbols { get; set; }
        [JsonPropertyName("symbol_feed_states")] public List<BinanceSymbolStatus>? SymbolFeedStates { get; set; }
        [JsonPropertyName("drift_symbol_states_list")] public List<DriftSymbolListItem>? DriftSymbolStatesList { get; set; }

        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class PolicyRuntimeStatus
    {
        [JsonPropertyName("preset_name")] public string? PresetName { get; set; }
        [JsonPropertyName("trading_symbol")] public string? TradingSymbol { get; set; }
        [JsonPropertyName("stablecoin_quotes")] public string? StablecoinQuotesCsv { get; set; }
        [JsonPropertyName("tax_rate")] public double? TaxRate { get; set; }
        [JsonPropertyName("budget_research")] public double? BudgetResearch { get; set; }
        [JsonPropertyName("budget_scouting")] public double? BudgetScouting { get; set; }
        [JsonPropertyName("budget_enforcement")] public double? BudgetEnforcement { get; set; }
        [JsonPropertyName("budget_automation")] public double? BudgetAutomation { get; set; }
        [JsonPropertyName("risk_aversion")] public int? RiskAversion { get; set; }
        [JsonPropertyName("venture_cap")] public double? VentureCap { get; set; }
        [JsonPropertyName("reasons")] public List<string>? Reasons { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class BinanceStatus
    {
        [JsonPropertyName("instance_id")] public string? InstanceId { get; set; }
        [JsonPropertyName("started_at_ts")] public string? StartedAtTs { get; set; }
        [JsonPropertyName("status_seq")] public long? StatusSeq { get; set; }
        [JsonPropertyName("last_status_emit_ts")] public double? LastStatusEmitTs { get; set; }
        [JsonPropertyName("restart_count")] public int? RestartCount { get; set; }
        [JsonPropertyName("last_seen_wall_ts")] public double? LastSeenWallTs { get; set; }

        [JsonPropertyName("feed_quality_state")] public string? FeedQualityState { get; set; }
        [JsonPropertyName("staleness_s")] public double? StalenessSeconds { get; set; }
        [JsonPropertyName("gaps_detected_5m")] public int? GapsDetected5m { get; set; }
        [JsonPropertyName("bars_received_5m")] public int? BarsReceived5m { get; set; }
        [JsonPropertyName("last_kline_close_ts")] public string? LastKlineCloseTs { get; set; }

        [JsonPropertyName("symbols_available")] public List<string>? SymbolsAvailable { get; set; }
        [JsonPropertyName("symbol_status")] public Dictionary<string, BinanceSymbolStatus>? SymbolStatus { get; set; }

        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class BinanceSymbolStatus
    {
        [JsonPropertyName("symbol")] public string? Symbol { get; set; }
        [JsonPropertyName("ws_state")] public string? WsState { get; set; }
        [JsonPropertyName("feed_quality_state")] public string? FeedQualityState { get; set; }
        [JsonPropertyName("staleness_s")] public double? StalenessSeconds { get; set; }
        [JsonPropertyName("gaps_detected_5m")] public int? GapsDetected5m { get; set; }
        [JsonPropertyName("bars_received_5m")] public int? BarsReceived5m { get; set; }
        [JsonPropertyName("last_kline_close_ts")] public string? LastKlineCloseTs { get; set; }
        [JsonPropertyName("disabled_reason")] public string? DisabledReason { get; set; }
        [JsonPropertyName("reason")] public string? Reason { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class DriftStatus
    {
        [JsonPropertyName("drift_state")] public string? DriftState { get; set; }
        [JsonPropertyName("drift_score")] public double? DriftScore { get; set; }
        [JsonPropertyName("top_contributors")] public List<DriftContributor>? TopContributors { get; set; }
        [JsonPropertyName("per_symbol")] public Dictionary<string, DriftSymbolStatus>? PerSymbol { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class DriftContributor
    {
        [JsonPropertyName("name")] public string? Name { get; set; }
        [JsonPropertyName("value")] public double? Value { get; set; }
        [JsonPropertyName("detail")] public string? Detail { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class DriftSymbolStatus
    {
        [JsonPropertyName("state")] public string? State { get; set; }
        [JsonPropertyName("score")] public double? Score { get; set; }
        [JsonPropertyName("jsd")] public double? Jsd { get; set; }
        [JsonPropertyName("psi")] public double? Psi { get; set; }
        [JsonPropertyName("vol_ratio")] public double? VolRatio { get; set; }
        [JsonPropertyName("disabled")] public bool? Disabled { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class DriftSymbolListItem
    {
        [JsonPropertyName("symbol")] public string? Symbol { get; set; }
        [JsonPropertyName("drift_state")] public string? DriftState { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class SettlementStatus
    {
        [JsonPropertyName("villages")] public int? Villages { get; set; }
        [JsonPropertyName("towns")] public int? Towns { get; set; }
        [JsonPropertyName("cities")] public int? Cities { get; set; }

        [JsonPropertyName("admin_capacity")] public double? AdminCapacity { get; set; }
        [JsonPropertyName("admin_load")] public double? AdminLoad { get; set; }
        [JsonPropertyName("maintenance_multiplier")] public double? MaintenanceMultiplier { get; set; }

        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class AdminStatus
    {
        [JsonPropertyName("admin_capacity")] public double? AdminCapacity { get; set; }
        [JsonPropertyName("admin_load")] public double? AdminLoad { get; set; }
        [JsonPropertyName("maintenance_multiplier")] public double? MaintenanceMultiplier { get; set; }
        [JsonPropertyName("population_total")] public int? PopulationTotal { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class FarmsStatus
    {
        [JsonPropertyName("core")] public FarmStatus? Core { get; set; }
        [JsonPropertyName("adaptive")] public FarmStatus? Adaptive { get; set; }
        [JsonPropertyName("venture")] public FarmStatus? Venture { get; set; }

        [JsonPropertyName("state_trades_today")] public int? StateTradesToday { get; set; }
        [JsonPropertyName("state_turnover_today")] public double? StateTurnoverToday { get; set; }

        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class FarmStatus
    {
        [JsonPropertyName("farm_id")] public string? FarmId { get; set; }
        [JsonPropertyName("nav")] public double? Nav { get; set; }
        [JsonPropertyName("exposure")] public Dictionary<string, double>? ExposureBySymbol { get; set; }
        [JsonPropertyName("trades_today")] public int? TradesToday { get; set; }
        [JsonPropertyName("budget_remaining")] public int? BudgetRemaining { get; set; }
        [JsonPropertyName("daily_trade_budget")] public int? DailyTradeBudget { get; set; }
        [JsonPropertyName("next_allowed_trade_ts")] public string? NextAllowedTradeTs { get; set; }
        [JsonPropertyName("last_gate_reason")] public string? LastGateReason { get; set; }
        [JsonPropertyName("venture_quarantined")] public bool? VentureQuarantined { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class FarmBudgetRow
    {
        [JsonPropertyName("farm_type")] public string? FarmType { get; set; }
        [JsonPropertyName("budget_remaining")] public int? BudgetRemaining { get; set; }
        [JsonPropertyName("trades_today")] public int? TradesToday { get; set; }
        [JsonPropertyName("turnover_per_day")] public double? TurnoverPerDay { get; set; }
        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public sealed class ScoreStatus
    {
        [JsonPropertyName("nav_total")] public double? NavTotal { get; set; }
        [JsonPropertyName("food_total")] public double? FoodTotal { get; set; }
        [JsonPropertyName("food_security_index")] public double? FoodSecurityIndex { get; set; }
        [JsonPropertyName("go_score_current")] public double? GoScoreCurrent { get; set; }
        [JsonPropertyName("go_score_rolling_7d")] public double? GoScoreRolling7d { get; set; }

        [JsonPropertyName("sharpe")] public double? Sharpe { get; set; }
        [JsonPropertyName("sortino")] public double? Sortino { get; set; }
        [JsonPropertyName("calmar")] public double? Calmar { get; set; }
        [JsonPropertyName("max_drawdown")] public double? MaxDrawdown { get; set; }

        [JsonPropertyName("fee_drag")] public double? FeeDrag { get; set; }
        [JsonPropertyName("slippage_drag")] public double? SlippageDrag { get; set; }
        [JsonPropertyName("turnover")] public double? Turnover { get; set; }

        [JsonExtensionData] public Dictionary<string, JsonElement>? Extra { get; set; }
    }

    public static class StatusJson
    {
        private static readonly JsonSerializerOptions Options = new()
        {
            PropertyNameCaseInsensitive = true,
            ReadCommentHandling = JsonCommentHandling.Skip,
            AllowTrailingCommas = true
        };

        public static ControlPlaneStatus Parse(string json)
            => JsonSerializer.Deserialize<ControlPlaneStatus>(json, Options)
               ?? throw new InvalidOperationException("Failed to deserialize ControlPlaneStatus.");

        public static bool TryParse(string json, out ControlPlaneStatus? status)
        {
            status = null;
            if (string.IsNullOrWhiteSpace(json))
            {
                return false;
            }

            try
            {
                status = Parse(json);
                return status != null;
            }
            catch
            {
                return false;
            }
        }
    }

    public static class ControlPlaneStatusMapper
    {
        public static StatusModel ToUiStatus(ControlPlaneStatus src)
        {
            var policy = src.PolicyRuntime;
            var binance = src.Binance;
            var settlements = src.Settlements;
            var admin = src.Admin;

            var outModel = new StatusModel
            {
                market_data_ready = src.MarketDataReady,
                execution_frozen = src.ExecutionFrozen,
                frozen_reason = src.FrozenReason ?? string.Empty,
                feed_quality_state = src.FeedQualityState ?? binance?.FeedQualityState ?? string.Empty,
                drift_state = src.DriftState ?? src.Drift?.DriftState ?? string.Empty,
                drift_score = (float)(src.DriftScore ?? src.Drift?.DriftScore ?? 0.0),
                drift_reason = src.DriftReason ?? string.Empty,
                drift_top_contributors = (src.DriftTopContributors ?? new List<string>()).ToArray(),
                drift_reference_profile_id = src.DriftReferenceProfileId ?? string.Empty,
                drift_reference_profile_hash = src.DriftReferenceProfileHash ?? string.Empty,
                active_symbols = (src.ActiveSymbols ?? new List<string>()).ToArray(),
                disabled_symbols = (src.DisabledSymbols ?? new List<string>()).ToArray(),
                nav_total = (float)(src.NavTotal ?? src.Scores?.NavTotal ?? 0.0),
                food_total = (float)(src.FoodTotal ?? src.Scores?.FoodTotal ?? 0.0),
                go_score_current = (float)(src.GoScoreCurrent ?? src.Scores?.GoScoreCurrent ?? 0.0),
                turnover_today = (float)(src.TurnoverToday ?? src.Scores?.Turnover ?? 0.0),
                fee_drag_today = (float)(src.FeeDragToday ?? src.Scores?.FeeDrag ?? 0.0),
                slippage_drag_today = (float)(src.SlippageDragToday ?? src.Scores?.SlippageDrag ?? 0.0),
                trades_today = src.TradesToday ?? src.Farms?.StateTradesToday ?? 0,
                venture_quarantine_active = src.VentureQuarantineActive ?? false,
                last_market_bar_close_ts = src.LastMarketBarCloseTs ?? binance?.LastKlineCloseTs ?? string.Empty,
                staleness_s = (float)(src.StalenessSeconds ?? binance?.StalenessSeconds ?? 0.0),
                council_summary = src.CouncilSummary ?? string.Empty,
                policy_runtime = new PolicyRuntimeModel
                {
                    preset_name = policy?.PresetName ?? string.Empty,
                    tax_rate = (float)(policy?.TaxRate ?? 0.0),
                    budget_research = (float)(policy?.BudgetResearch ?? 0.0),
                    budget_scouting = (float)(policy?.BudgetScouting ?? 0.0),
                    budget_enforcement = (float)(policy?.BudgetEnforcement ?? 0.0),
                    budget_automation = (float)(policy?.BudgetAutomation ?? 0.0),
                    risk_aversion = policy?.RiskAversion ?? 0,
                    venture_cap = (float)(policy?.VentureCap ?? 0.0),
                    reasons = (policy?.Reasons ?? new List<string>()).ToArray(),
                },
                binance = new BinStatusModel
                {
                    instance_id = binance?.InstanceId ?? string.Empty,
                    restart_count = binance?.RestartCount ?? 0,
                    feed_quality_state = binance?.FeedQualityState ?? string.Empty,
                    ws_state = src.WsState ?? binance?.FeedQualityState ?? string.Empty,
                    staleness_s = (float)(binance?.StalenessSeconds ?? 0.0),
                    last_kline_close_ts = binance?.LastKlineCloseTs ?? string.Empty,
                },
                settlements = new SettlementsModel
                {
                    villages = settlements?.Villages ?? 0,
                    towns = settlements?.Towns ?? 0,
                    cities = settlements?.Cities ?? 0,
                },
                admin = new AdminModel
                {
                    admin_load = (float)(admin?.AdminLoad ?? settlements?.AdminLoad ?? 0.0),
                    maintenance_multiplier = (float)(admin?.MaintenanceMultiplier ?? settlements?.MaintenanceMultiplier ?? 0.0),
                    population_total = admin?.PopulationTotal ?? 0,
                },
            };

            var symbolRows = new List<SymbolFeedStateModel>();
            if (src.SymbolFeedStates != null)
            {
                symbolRows.AddRange(src.SymbolFeedStates.Select(ToSymbolFeedState));
            }
            else if (binance?.SymbolStatus != null)
            {
                symbolRows.AddRange(
                    binance.SymbolStatus
                        .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                        .Select(kv =>
                        {
                            var row = ToSymbolFeedState(kv.Value);
                            row.symbol = string.IsNullOrWhiteSpace(row.symbol) ? kv.Key : row.symbol;
                            return row;
                        })
                );
            }
            outModel.symbol_feed_states = symbolRows.ToArray();

            var driftRows = new List<DriftSymbolStateModel>();
            if (src.DriftSymbolStatesList != null)
            {
                driftRows.AddRange(
                    src.DriftSymbolStatesList.Select(row => new DriftSymbolStateModel
                    {
                        symbol = row.Symbol ?? string.Empty,
                        drift_state = row.DriftState ?? string.Empty,
                    })
                );
            }
            else if (src.Drift?.PerSymbol != null)
            {
                driftRows.AddRange(
                    src.Drift.PerSymbol
                        .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                        .Select(kv => new DriftSymbolStateModel
                        {
                            symbol = kv.Key,
                            drift_state = kv.Value?.State ?? string.Empty,
                        })
                );
            }
            outModel.drift_symbol_states_list = driftRows.ToArray();

            var farmRows = new List<FarmBudgetRowModel>();
            if (src.FarmBudgetRows != null)
            {
                farmRows.AddRange(
                    src.FarmBudgetRows.Select(row => new FarmBudgetRowModel
                    {
                        farm_type = row.FarmType ?? string.Empty,
                        budget_remaining = row.BudgetRemaining ?? 0,
                        trades_today = row.TradesToday ?? 0,
                        turnover_per_day = (float)(row.TurnoverPerDay ?? 0.0),
                    })
                );
            }
            outModel.farm_budget_rows = farmRows.ToArray();
            return outModel;
        }

        private static SymbolFeedStateModel ToSymbolFeedState(BinanceSymbolStatus? row)
        {
            return new SymbolFeedStateModel
            {
                symbol = row?.Symbol ?? string.Empty,
                feed_quality_state = row?.FeedQualityState ?? row?.WsState ?? string.Empty,
                staleness_s = (float)(row?.StalenessSeconds ?? 0.0),
                gaps_detected_5m = row?.GapsDetected5m ?? 0,
                reason = row?.Reason ?? row?.DisabledReason ?? string.Empty,
            };
        }
    }
}
