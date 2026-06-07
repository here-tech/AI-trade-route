 TradingAgents/graph/trading_graph.py

import os
from pathlib import Path
import json
from datetime import date
from typing import Dict, Any, Tuple, List, Optional

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from tradingagents.llm_adapters import ChatDeepSeek

from langgraph.prebuilt import ToolNode

from tradingagents.agents import *
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.agents.utils.memory import FinancialSituationMemory
from tradingagents.agents.utils.agent_states import (
    AgentState,
    InvestDebateState,
    RiskDebateState,
)
from tradingagents.dataflows.interface import set_config

from .conditional_logic import ConditionalLogic
from .setup import GraphSetup
from .propagation import Propagator

# 工作流状态追踪回调
try:
    from langchain_core.callbacks import BaseCallbackHandler
    _HAS_CALLBACKS = True
except ImportError:
    _HAS_CALLBACKS = False
from .reflection import Reflector
from .signal_processing import SignalProcessor


class TradingAgentsGraph:
    """Main class that orchestrates the trading agents framework."""

    def __init__(
        self,
        selected_analysts=["market", "social", "news", "fundamentals"],
        debug=False,
        config: Dict[str, Any] = None,
        agent_models: Dict[str, Any] = None,
        default_provider: str = "deepseek",
        default_model: str = "deepseek-chat",
    ):
        """Initialize the trading agents graph and components.

        Args:
            selected_analysts: List of analyst types to include
            debug: Enable debug mode
            config: Configuration dict (defaults to DEFAULT_CONFIG)
            agent_models: Per-agent model assignments from agent_models.json
            default_provider: Default LLM provider when agent not configured
            default_model: Default model when agent not configured
        """
        self.debug = debug
        self.config = config or DEFAULT_CONFIG
        self.agent_models = agent_models or {}
        self.default_provider = default_provider
        self.default_model = default_model
        self._llm_cache = {}

        set_config(self.config)

        os.makedirs(
            os.path.join(self.config["project_dir"], "dataflows/data_cache"),
            exist_ok=True,
        )

        # Initialize default LLMs (fallback for agents without per-agent config)
        _api_key = os.getenv("DEEPSEEK_API_KEY", "EMPTY")
        _base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
        _model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        _timeout = float(os.getenv("API_TIMEOUT_MS", "3000000")) / 1000.0

        self.deep_thinking_llm = ChatOpenAI(
            model=_model,
            base_url=_base_url,
            api_key=_api_key,
            max_tokens=4096,
            timeout=_timeout,
        )
        self.quick_thinking_llm = ChatOpenAI(
            model=_model,
            base_url=_base_url,
            api_key=_api_key,
            max_tokens=4096,
            timeout=_timeout,
        )

        # Resolve per-agent LLMs (overrides defaults for configured agents)
        self._resolve_agent_llms()

        self.toolkit = Toolkit(config=self.config)

        memory_enabled = self.config.get("memory_enabled", True)
        if memory_enabled:
            self.bull_memory = FinancialSituationMemory("bull_memory", self.config)
            self.bear_memory = FinancialSituationMemory("bear_memory", self.config)
            self.trader_memory = FinancialSituationMemory("trader_memory", self.config)
            self.invest_judge_memory = FinancialSituationMemory("invest_judge_memory", self.config)
            self.risk_manager_memory = FinancialSituationMemory("risk_manager_memory", self.config)
        else:
            self.bull_memory = None
            self.bear_memory = None
            self.trader_memory = None
            self.invest_judge_memory = None
            self.risk_manager_memory = None

        self.tool_nodes = self._create_tool_nodes()

        self.conditional_logic = ConditionalLogic(
            max_debate_rounds=self.config.get("max_debate_rounds", 1),
            max_risk_discuss_rounds=self.config.get("max_risk_discuss_rounds", 1),
        )
        self.graph_setup = GraphSetup(
            self.quick_thinking_llm,
            self.deep_thinking_llm,
            self.toolkit,
            self.tool_nodes,
            self.bull_memory,
            self.bear_memory,
            self.trader_memory,
            self.invest_judge_memory,
            self.risk_manager_memory,
            self.conditional_logic,
            self.config,
            getattr(self, 'react_llm', None),
            self._agent_llms,
        )

        self.propagator = Propagator(max_recur_limit=self.config.get('max_recur_limit', 100))
        self.reflector = Reflector(self.quick_thinking_llm)
        self.signal_processor = SignalProcessor(self.quick_thinking_llm)

        self.curr_state = None
        self.ticker = None
        self.log_states_dict = {}

        self.graph = self.graph_setup.setup_graph(selected_analysts)

    def _resolve_agent_llms(self):
        """Resolve per-agent LLMs based on agent_models configuration.

        Creates self._agent_llms dict mapping agent_key -> ChatOpenAI instance
        and optionally self.react_llm for agents that support ReAct mode.
        """
        self._agent_llms = {}

        # All agent keys that need LLM resolution
        all_agent_keys = [
            "market", "social", "news", "fundamentals",
            "bull_researcher", "bear_researcher", "research_manager",
            "trader", "risky_analyst", "neutral_analyst", "safe_analyst", "risk_judge",
        ]

        for agent_key in all_agent_keys:
            llm = self._get_llm(agent_key)
            self._agent_llms[agent_key] = llm

        # Create react_llm for agents that support it (currently market + fundamentals)
        market_cfg = self.agent_models.get("market", {})
        if market_cfg and "deepseek" in market_cfg.get("provider", "").lower():
            from langchain_openai import ChatOpenAI
            llm = self._get_llm("market")
            self.react_llm = ChatOpenAI(
                model=market_cfg.get("model", self.default_model),
                base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                api_key=os.getenv("DEEPSEEK_API_KEY", "EMPTY"),
                max_tokens=4096,
                timeout=_timeout if '_timeout' in dir() else 120.0,
            )

    def _get_llm(self, agent_key: str) -> ChatOpenAI:
        """Get the LLM instance for a specific agent (with caching).

        Args:
            agent_key: Agent identifier (e.g., "market", "bull_researcher", "risk_judge")

        Returns:
            ChatOpenAI instance configured per agent_models.json or default
        """
        agent_cfg = self.agent_models.get(agent_key, {})
        provider = agent_cfg.get("provider", self.default_provider)
        model = agent_cfg.get("model", self.default_model)
        role = agent_cfg.get("role", "deep_think")

        # If provider's API key is not configured, fall back to default
        if not self._has_provider_key(provider):
            provider = self.default_provider
            model = self.default_model

        cache_key = f"{provider}:{model}:{role}"
        if cache_key in self._llm_cache:
            return self._llm_cache[cache_key]

        api_key, base_url, timeout = self._get_provider_config(provider)
        max_tokens = 4096 if role == "deep_think" else 1024

        llm = ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=api_key,
            max_tokens=max_tokens,
            timeout=timeout,
        )
        self._llm_cache[cache_key] = llm
        return llm

    def _has_provider_key(self, provider: str) -> bool:
        """Check if a provider has a valid API key configured."""
        key_map = {
            "deepseek": "DEEPSEEK_API_KEY",
            "openai": "OPENAI_API_KEY",
            "google": "GOOGLE_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
        }
        env_key = key_map.get(provider)
        if not env_key:
            return False
        val = os.getenv(env_key, "")
        return bool(val) and "your_" not in val.lower() and len(val) > 5

    def _get_provider_config(self, provider: str) -> tuple:
        """Get (api_key, base_url, timeout) for a given provider."""
        if provider == "deepseek":
            return (
                os.getenv("DEEPSEEK_API_KEY", "EMPTY"),
                os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                float(os.getenv("API_TIMEOUT_MS", "3000000")) / 1000.0,
            )
        elif provider == "openai":
            return (
                os.getenv("OPENAI_API_KEY", ""),
                os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                120.0,
            )
        elif provider == "google":
            return (
                os.getenv("GOOGLE_API_KEY", ""),
                os.getenv("GOOGLE_BASE_URL", ""),
                120.0,
            )
        elif provider == "anthropic":
            return (
                os.getenv("ANTHROPIC_API_KEY", ""),
                os.getenv("ANTHROPIC_BASE_URL", ""),
                120.0,
            )
        else:
            # Unknown provider — fallback to DeepSeek default
            return (
                os.getenv("DEEPSEEK_API_KEY", "EMPTY"),
                os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
                float(os.getenv("API_TIMEOUT_MS", "3000000")) / 1000.0,
            )

    def _create_tool_nodes(self) -> Dict[str, ToolNode]:
        """Create tool nodes for different data sources."""
        return {
            "market": ToolNode([


                self.toolkit.get_china_stock_data,
                self.toolkit.get_YFin_data,
                self.toolkit.get_stockstats_indicators_report,
            ]),
            "social": ToolNode([
                self.toolkit.get_stock_news_openai,
                self.toolkit.get_reddit_stock_info,
            ]),
            "news": ToolNode([
                self.toolkit.get_global_news_openai,

                self.toolkit.get_finnhub_news,
                self.toolkit.get_reddit_news,
            ]),
            "fundamentals": ToolNode([
                self.toolkit.get_fundamentals_openai,
                self.toolkit.get_china_stock_data,
                self.toolkit.get_china_fundamentals,
                self.toolkit.get_finnhub_company_insider_sentiment,
                self.toolkit.get_finnhub_company_insider_transactions,
                self.toolkit.get_simfin_balance_sheet,
                self.toolkit.get_simfin_cashflow,
                self.toolkit.get_simfin_income_stmt,
            ]),
        }

    def propagate(self, company_name, trade_date, progress_callback=None):
        """Run the trading agents graph for a company on a specific date."""
        self.ticker = company_name

        init_agent_state = self.propagator.create_initial_state(company_name, trade_date)
        args = self.propagator.get_graph_args()

        # Track which major nodes have been seen for progress reporting
        _seen_nodes = set()
        _node_labels = {
            "Market Analyst": "📈 市场分析师 — 技术分析中...",
            "Msg Clear Market": None,
            "tools_market": None,
            "Social Analyst": "💭 社交媒体分析师 — 情绪分析中...",
            "Msg Clear Social": None,
            "tools_social": None,
            "News Analyst": "📰 新闻分析师 — 新闻分析中...",
            "Msg Clear News": None,
            "tools_news": None,
            "Fundamentals Analyst": "💰 基本面分析师 — 财务分析中...",
            "Msg Clear Fundamentals": None,
            "tools_fundamentals": None,
            "Bull Researcher": "🐂 多头研究员 — 辩论进行中...",
            "Bear Researcher": "🐻 空头研究员 — 辩论进行中...",
            "Research Manager": "⚖️ 研究经理 — 综合决策中...",
            "Trader": "💼 交易员 — 制定交易计划中...",
            "Risky Analyst": "🔴 风险分析师 — 风险评估中...",
            "Neutral Analyst": "🟡 风险分析师 — 风险评估中...",
            "Safe Analyst": "🟢 风险分析师 — 风险评估中...",
            "Risk Judge": "🏛️ 风险裁判 — 最终裁定中...",
        }

        final_state = None
        _chunk_count = 0
        for stream_event in self.graph.stream(init_agent_state, **args):
            _chunk_count += 1
            # With stream_mode=["values","updates"], events are (mode, chunk) tuples
            if isinstance(stream_event, tuple) and len(stream_event) == 2:
                mode, chunk = stream_event
            else:
                mode, chunk = "values", stream_event

            # Extract node names from "updates" mode events
            if mode == "updates":
                for node_name in chunk.keys():
                    if node_name in _node_labels and node_name not in _seen_nodes:
                        _seen_nodes.add(node_name)
                        label = _node_labels.get(node_name)
                        if label and progress_callback:
                            progress_callback(f"{label}[{node_name}]")
                continue  # Don't use updates for state tracking

            # DEBUG: print first values chunks
            if _chunk_count <= 3:
                print(f"[DEBUG_PROPAGATE] values keys: {list(chunk.keys())}")

            if self.debug:
                if "messages" in chunk and len(chunk.get("messages", [])) > 0:
                    chunk["messages"][-1].pretty_print()
                    if "risk_debate_state" in chunk:
                        risk_state = chunk["risk_debate_state"]
                        print(f"Risk analysis: count={risk_state.get('count', 0)}, speaker={risk_state.get('latest_speaker', 'None')}")
            final_state = chunk

        self.curr_state = final_state
        self._log_state(trade_date, final_state)

        return final_state, self.process_signal(final_state["final_trade_decision"], company_name)

    def _log_state(self, trade_date, final_state):
        """Log the final state to a JSON file."""
        self.log_states_dict[str(trade_date)] = {
            "company_of_interest": final_state["company_of_interest"],
            "trade_date": final_state["trade_date"],
            "market_report": final_state["market_report"],
            "sentiment_report": final_state["sentiment_report"],
            "news_report": final_state["news_report"],
            "fundamentals_report": final_state["fundamentals_report"],
            "investment_debate_state": {
                "bull_history": final_state["investment_debate_state"]["bull_history"],
                "bear_history": final_state["investment_debate_state"]["bear_history"],
                "history": final_state["investment_debate_state"]["history"],
                "current_response": final_state["investment_debate_state"]["current_response"],
                "judge_decision": final_state["investment_debate_state"]["judge_decision"],
            },
            "trader_investment_decision": final_state["trader_investment_plan"],
            "risk_debate_state": {
                "risky_history": final_state["risk_debate_state"]["risky_history"],
                "safe_history": final_state["risk_debate_state"]["safe_history"],
                "neutral_history": final_state["risk_debate_state"]["neutral_history"],
                "history": final_state["risk_debate_state"]["history"],
                "judge_decision": final_state["risk_debate_state"]["judge_decision"],
            },
            "investment_plan": final_state["investment_plan"],
            "final_trade_decision": final_state["final_trade_decision"],
        }

        directory = Path(f"eval_results/{self.ticker}/TradingAgentsStrategy_logs/")
        directory.mkdir(parents=True, exist_ok=True)

        with open(
            f"eval_results/{self.ticker}/TradingAgentsStrategy_logs/full_states_log.json",
            "w",
        ) as f:
            json.dump(self.log_states_dict, f, indent=4)

    def reflect_and_remember(self, returns_losses):
        """Reflect on decisions and update memory based on returns."""
        self.reflector.reflect_bull_researcher(self.curr_state, returns_losses, self.bull_memory)
        self.reflector.reflect_bear_researcher(self.curr_state, returns_losses, self.bear_memory)
        self.reflector.reflect_trader(self.curr_state, returns_losses, self.trader_memory)
        self.reflector.reflect_invest_judge(self.curr_state, returns_losses, self.invest_judge_memory)
        self.reflector.reflect_risk_manager(self.curr_state, returns_losses, self.risk_manager_memory)

    def process_signal(self, full_signal, stock_symbol=None):
        """Process a signal to extract the core decision."""
        return self.signal_processor.process_signal(full_signal, stock_symbol)
