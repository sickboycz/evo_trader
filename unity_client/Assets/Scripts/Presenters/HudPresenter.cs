using System.Globalization;

namespace EvoCivTrader.Presenters
{
    public static class HudPresenter
    {
        public static string FormatNav(float nav)
        {
            return nav.ToString("C2", CultureInfo.InvariantCulture);
        }

        public static string FormatFood(float food)
        {
            return food.ToString("N2", CultureInfo.InvariantCulture);
        }

        public static string FormatGoLive(string goLiveState)
        {
            return "Go-live: " + goLiveState;
        }

        public static string FormatDataPolicy(string policy)
        {
            return "DATA: BINANCE (" + policy + ")";
        }

        public static string FormatExecutionPolicy(string executionMode)
        {
            return "EXECUTION: " + executionMode;
        }

        public static string FormatLiveness(string wsState, bool paperExecutionEnabled)
        {
            string execState = paperExecutionEnabled ? "running" : "frozen";
            return "Liveness: " + wsState + " | Paper " + execState;
        }

        public static string FormatFeedQualityPill(string feedQualityState)
        {
            string quality = string.IsNullOrWhiteSpace(feedQualityState) ? "UNKNOWN" : feedQualityState.Trim().ToUpperInvariant();
            return "Feed: " + quality;
        }

        public static string FormatDegradedBanner(string feedQualityState, string lastMarketBarCloseTs, float? stalenessS)
        {
            if (!string.Equals(feedQualityState, "DEGRADED", System.StringComparison.OrdinalIgnoreCase))
            {
                return string.Empty;
            }

            string stale = stalenessS.HasValue ? stalenessS.Value.ToString("N1", CultureInfo.InvariantCulture) + "s" : "n/a";
            string lastBar = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "DATA DEGRADED - RISK CLAMP ACTIVE | Last bar " + lastBar + " | Staleness " + stale;
        }

        public static string FormatFreezeBanner(bool executionFrozen, string frozenReason, string lastMarketBarCloseTs, float? stalenessS)
        {
            if (!executionFrozen)
            {
                return string.Empty;
            }

            string reason = frozenReason == "SIM_STALL" ? "SIM STALL" : "DATA STALE";
            string stale = stalenessS.HasValue ? stalenessS.Value.ToString("N1", CultureInfo.InvariantCulture) + "s" : "n/a";
            string lastBar = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "EXECUTION FROZEN: " + reason + " | Last bar " + lastBar + " | Staleness " + stale;
        }

        public static string FormatLastBarTimestamp(string lastMarketBarCloseTs)
        {
            string value = string.IsNullOrWhiteSpace(lastMarketBarCloseTs) ? "n/a" : lastMarketBarCloseTs;
            return "Last market bar: " + value;
        }

        public static string FormatRecoveryToast(bool executionFrozen, string frozenReason)
        {
            if (executionFrozen)
            {
                return string.Empty;
            }

            if (frozenReason == "DATA_STALE" || frozenReason == "SIM_STALL")
            {
                return "Recovered: execution resumed";
            }

            return string.Empty;
        }

        public static string FormatSidecarRestarts(int restartCount)
        {
            return "Sidecar restarts: " + restartCount.ToString(CultureInfo.InvariantCulture);
        }

        public static string FormatCostDrag(float feeDrag, float slippageDrag)
        {
            return "Costs: fee " + feeDrag.ToString("P3", CultureInfo.InvariantCulture) + ", slip " + slippageDrag.ToString("P3", CultureInfo.InvariantCulture);
        }

        public static string FormatTurnover(float tradesPerDay)
        {
            return "Turnover: " + tradesPerDay.ToString("N2", CultureInfo.InvariantCulture) + " trades/day";
        }

        public static string FormatTradesToday(int tradesToday)
        {
            return "Trades today: " + tradesToday.ToString(CultureInfo.InvariantCulture);
        }

        public static string FormatFarmBudgets(int coreRemaining, int adaptiveRemaining, int ventureRemaining)
        {
            return "Budgets CORE/ADAPT/VENT: "
                + coreRemaining.ToString(CultureInfo.InvariantCulture)
                + "/"
                + adaptiveRemaining.ToString(CultureInfo.InvariantCulture)
                + "/"
                + ventureRemaining.ToString(CultureInfo.InvariantCulture);
        }

        public static string FormatVentureQuarantineBadge(bool active)
        {
            return active ? "Venture: QUARANTINED" : "Venture: normal";
        }

        public static string FormatFarmInspector(
            string farmName,
            float nav,
            float exposure,
            int tradesToday,
            int budgetRemaining,
            string nextAllowedTradeTime,
            string lastGateReason)
        {
            string safeNextTrade = string.IsNullOrWhiteSpace(nextAllowedTradeTime) ? "n/a" : nextAllowedTradeTime;
            string safeReason = string.IsNullOrWhiteSpace(lastGateReason) ? "n/a" : lastGateReason;
            return farmName
                + " | NAV "
                + nav.ToString("N2", CultureInfo.InvariantCulture)
                + " | Exp "
                + exposure.ToString("N3", CultureInfo.InvariantCulture)
                + " | Trades "
                + tradesToday.ToString(CultureInfo.InvariantCulture)
                + " | Budget "
                + budgetRemaining.ToString(CultureInfo.InvariantCulture)
                + " | Next "
                + safeNextTrade
                + " | Gate "
                + safeReason;
        }

        public static string FormatSparkline(string label, float current, string sparkline)
        {
            string safeSparkline = string.IsNullOrWhiteSpace(sparkline) ? "n/a" : sparkline;
            return label + ": " + current.ToString("N2", CultureInfo.InvariantCulture) + " | " + safeSparkline;
        }

        public static string FormatGoScore(float goScore)
        {
            return "Go Score: " + goScore.ToString("N1", CultureInfo.InvariantCulture) + " / 100";
        }

        public static string FormatGoScoreLight(float goScore)
        {
            if (goScore >= 70.0f)
            {
                return "Go/No-Go: GREEN";
            }
            if (goScore >= 45.0f)
            {
                return "Go/No-Go: YELLOW";
            }
            return "Go/No-Go: RED";
        }

        public static string FormatTurnoverAndDrag(float turnoverToday, float feeDragToday, float slippageDragToday)
        {
            return "Turnover today: "
                + turnoverToday.ToString("N2", CultureInfo.InvariantCulture)
                + " | Fee drag "
                + feeDragToday.ToString("P3", CultureInfo.InvariantCulture)
                + " | Slip drag "
                + slippageDragToday.ToString("P3", CultureInfo.InvariantCulture);
        }

        public static string FormatCouncilSummary(string summary)
        {
            string safe = string.IsNullOrWhiteSpace(summary) ? "No council summary yet." : summary;
            return "Council: " + safe;
        }

        public static string FormatActiveSymbols(string[] symbols)
        {
            if (symbols == null || symbols.Length == 0)
            {
                return "Symbols: BTC";
            }
            return "Symbols: " + string.Join(", ", symbols);
        }

        public static string FormatCoreAllocationSplit(float btcWeight, float ethWeight)
        {
            return "Core split BTC/ETH: "
                + btcWeight.ToString("P0", CultureInfo.InvariantCulture)
                + "/"
                + ethWeight.ToString("P0", CultureInfo.InvariantCulture);
        }

        public static string FormatDriftTrafficLight(string driftState)
        {
            string normalized = string.IsNullOrWhiteSpace(driftState) ? "UNKNOWN" : driftState.Trim().ToUpperInvariant();
            return "Drift: " + normalized;
        }

        public static string FormatDriftReason(string reason)
        {
            string safe = string.IsNullOrWhiteSpace(reason) ? "aligned with reference" : reason;
            return "Drift reason: " + safe;
        }

        public static string FormatSettlementCounts(int villages, int towns, int cities)
        {
            return "Settlements V/T/C: "
                + villages.ToString(CultureInfo.InvariantCulture)
                + "/"
                + towns.ToString(CultureInfo.InvariantCulture)
                + "/"
                + cities.ToString(CultureInfo.InvariantCulture);
        }

        public static string FormatAdminLoad(float adminLoad, float maintenanceMultiplier)
        {
            return "Admin load: "
                + adminLoad.ToString("N2", CultureInfo.InvariantCulture)
                + " | Maintenance x"
                + maintenanceMultiplier.ToString("N2", CultureInfo.InvariantCulture);
        }

        public static string FormatDriftPanel(
            string driftState,
            float driftScore,
            string[] topContributors,
            string whatChanged)
        {
            string contributors = (topContributors == null || topContributors.Length == 0) ? "n/a" : string.Join(", ", topContributors);
            string change = string.IsNullOrWhiteSpace(whatChanged) ? "No major deltas." : whatChanged;
            return "Drift panel | State "
                + driftState
                + " | Score "
                + driftScore.ToString("N3", CultureInfo.InvariantCulture)
                + " | Drivers "
                + contributors
                + " | "
                + change;
        }

        public static string FormatSettlementAdminPanel(
            int villages,
            int towns,
            int cities,
            float adminCapacity,
            float adminLoad,
            float maintenanceMultiplier,
            string governmentType,
            string policyPreset)
        {
            string gov = string.IsNullOrWhiteSpace(governmentType) ? "State" : governmentType;
            string preset = string.IsNullOrWhiteSpace(policyPreset) ? "BALANCED" : policyPreset;
            return "Settlements V/T/C "
                + villages.ToString(CultureInfo.InvariantCulture)
                + "/"
                + towns.ToString(CultureInfo.InvariantCulture)
                + "/"
                + cities.ToString(CultureInfo.InvariantCulture)
                + " | Admin cap "
                + adminCapacity.ToString("N1", CultureInfo.InvariantCulture)
                + " | Load "
                + adminLoad.ToString("N2", CultureInfo.InvariantCulture)
                + " | Maint x"
                + maintenanceMultiplier.ToString("N2", CultureInfo.InvariantCulture)
                + " | Gov "
                + gov
                + " | Preset "
                + preset;
        }

        public static string FormatFarmPanelRow(
            string farmName,
            float nav,
            float exposureBtc,
            float exposureEth,
            int budgetRemaining,
            int minHoldMinutes,
            string gateReason,
            bool ventureQuarantined)
        {
            string gate = string.IsNullOrWhiteSpace(gateReason) ? "OK" : gateReason;
            string quarantine = ventureQuarantined ? " | QUARANTINED" : string.Empty;
            return farmName
                + " | NAV "
                + nav.ToString("N2", CultureInfo.InvariantCulture)
                + " | BTC "
                + exposureBtc.ToString("P1", CultureInfo.InvariantCulture)
                + " | ETH "
                + exposureEth.ToString("P1", CultureInfo.InvariantCulture)
                + " | Budget "
                + budgetRemaining.ToString(CultureInfo.InvariantCulture)
                + " | MinHold "
                + minHoldMinutes.ToString(CultureInfo.InvariantCulture)
                + "m | Gate "
                + gate
                + quarantine;
        }

        public static string FormatPolicyPanel(
            string presetName,
            int riskAversion,
            float ventureCap,
            string[] reasons)
        {
            string preset = string.IsNullOrWhiteSpace(presetName) ? "BALANCED" : presetName;
            string reasonText = (reasons == null || reasons.Length == 0) ? "No changes." : string.Join("; ", reasons);
            return "Policy preset "
                + preset
                + " | rho="
                + riskAversion.ToString(CultureInfo.InvariantCulture)
                + " | Venture cap "
                + ventureCap.ToString("P0", CultureInfo.InvariantCulture)
                + " | "
                + reasonText;
        }

        public static string FormatCalibrationPanel(
            string runLabel,
            string[] safeUniverses,
            float greenThreshold,
            float redThreshold)
        {
            string label = string.IsNullOrWhiteSpace(runLabel) ? "latest" : runLabel;
            string universes = (safeUniverses == null || safeUniverses.Length == 0) ? "n/a" : string.Join(", ", safeUniverses);
            return "Calibration "
                + label
                + " | Safe universes "
                + universes
                + " | Drift green/red "
                + greenThreshold.ToString("N2", CultureInfo.InvariantCulture)
                + "/"
                + redThreshold.ToString("N2", CultureInfo.InvariantCulture);
        }

        public static string FormatPolicyTaxRate(float taxRate)
        {
            return "Tax rate: " + taxRate.ToString("P1", CultureInfo.InvariantCulture);
        }

        public static string FormatPolicyBudgets(float research, float scouting, float enforcement, float automation)
        {
            return "Budgets: Research "
                + research.ToString("P0", CultureInfo.InvariantCulture)
                + ", Scouting "
                + scouting.ToString("P0", CultureInfo.InvariantCulture)
                + ", Enforcement "
                + enforcement.ToString("P0", CultureInfo.InvariantCulture)
                + ", Automation "
                + automation.ToString("P0", CultureInfo.InvariantCulture);
        }

        public static string FormatPolicyRiskPosture(int riskAversion)
        {
            string posture = "Balanced";
            if (riskAversion <= 1)
            {
                posture = "Growth";
            }
            else if (riskAversion >= 3)
            {
                posture = "Defensive";
            }
            return "Risk posture: rho=" + riskAversion.ToString(CultureInfo.InvariantCulture) + " (" + posture + ")";
        }

        public static string FormatPolicyVentureCap(float ventureCap)
        {
            return "Venture cap: " + ventureCap.ToString("P0", CultureInfo.InvariantCulture);
        }

        public static string FormatPolicyReasonBullets(string[] reasonLines)
        {
            if (reasonLines == null || reasonLines.Length == 0)
            {
                return "Policy reasons:\n- No change";
            }
            string output = "Policy reasons:";
            for (int i = 0; i < reasonLines.Length; i++)
            {
                output += "\n- " + reasonLines[i];
            }
            return output;
        }
    }
}
