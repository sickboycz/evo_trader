using System;
using UnityEngine;

namespace EvoCivTrader.UI.Status
{
    [Serializable]
    public class SymbolFeedStateModel
    {
        public string symbol;
        public string feed_quality_state;
        public float staleness_s;
        public int gaps_detected_5m;
        public string reason;
    }

    [Serializable]
    public class DriftSymbolStateModel
    {
        public string symbol;
        public string drift_state;
    }

    [Serializable]
    public class FarmBudgetRowModel
    {
        public string farm_type;
        public int budget_remaining;
        public int trades_today;
        public float turnover_per_day;
    }

    [Serializable]
    public class BinStatusModel
    {
        public string instance_id;
        public int restart_count;
        public string feed_quality_state;
        public string ws_state;
        public float staleness_s;
        public string last_kline_close_ts;
    }

    [Serializable]
    public class SettlementsModel
    {
        public int villages;
        public int towns;
        public int cities;
    }

    [Serializable]
    public class AdminModel
    {
        public float admin_load;
        public float maintenance_multiplier;
        public int population_total;
    }

    [Serializable]
    public class PolicyRuntimeModel
    {
        public float tax_rate;
        public float budget_research;
        public float budget_scouting;
        public float budget_enforcement;
        public float budget_automation;
        public int risk_aversion;
        public float venture_cap;
        public string preset_name;
        public string[] reasons;
    }

    [Serializable]
    public class CalibrationModel
    {
        public string[] safe_universes;
        public float green_threshold;
        public float red_threshold;
        public string summary_hash;
    }

    [Serializable]
    public class StatusModel
    {
        public bool execution_frozen;
        public string frozen_reason;
        public bool market_data_ready;
        public string feed_quality_state;
        public string drift_state;
        public float drift_score;
        public string drift_reason;
        public string[] drift_top_contributors;
        public string drift_reference_profile_id;
        public string drift_reference_profile_hash;
        public string[] active_symbols;
        public string[] disabled_symbols;
        public float nav_total;
        public float food_total;
        public float go_score_current;
        public float turnover_today;
        public float fee_drag_today;
        public float slippage_drag_today;
        public int trades_today;
        public bool venture_quarantine_active;
        public string last_market_bar_close_ts;
        public float staleness_s;
        public string council_summary;
        public SettlementsModel settlements;
        public AdminModel admin;
        public PolicyRuntimeModel policy_runtime;
        public CalibrationModel calibration;
        public BinStatusModel binance;
        public SymbolFeedStateModel[] symbol_feed_states;
        public DriftSymbolStateModel[] drift_symbol_states_list;
        public FarmBudgetRowModel[] farm_budget_rows;

        public static bool TryParse(string json, out StatusModel status)
        {
            status = null;
            if (string.IsNullOrWhiteSpace(json))
            {
                return false;
            }

            try
            {
                status = JsonUtility.FromJson<StatusModel>(json);
                return status != null;
            }
            catch (Exception)
            {
                return false;
            }
        }

        public string[] ActiveSymbolsOrEmpty()
        {
            return active_symbols ?? Array.Empty<string>();
        }

        public SymbolFeedStateModel[] SymbolFeedStatesOrEmpty()
        {
            return symbol_feed_states ?? Array.Empty<SymbolFeedStateModel>();
        }

        public DriftSymbolStateModel[] DriftSymbolStatesOrEmpty()
        {
            return drift_symbol_states_list ?? Array.Empty<DriftSymbolStateModel>();
        }

        public FarmBudgetRowModel[] FarmBudgetRowsOrEmpty()
        {
            return farm_budget_rows ?? Array.Empty<FarmBudgetRowModel>();
        }
    }
}
