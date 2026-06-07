# aⁿ AI trading route — 多智能体股票交易分析平台

基于 LangGraph 的多智能体大语言模型金融交易决策框架，支持 A 股 / 港股 / 美股分析。

## 1. 项目架构总览

```
AI-trade-route/
├── main.py                          # 入口：命令行分析
├── setup.py                         # 包安装配置
├── requirements.txt                 # Python 依赖
├── config/                          # 模型与策略配置
│   ├── models.json                  # LLM 模型定义
│   └── settings.json                # 系统设置
├── cli/                             # 命令行交互界面
├── web/                             # Web UI (Streamlit)
│   ├── app.py                       # 8502 交易分析页面
│   ├── management_app.py            # 8503 管理后台
│   ├── components/                  # UI 组件
│   │   ├── analysis_form.py         # 分析表单
│   │   ├── results_display.py       # 结果展示
│   │   ├── header.py                # 页面头部
│   │   └── sidebar.py               # 侧边栏
│   ├── pages/
│   │   ├── workflow_monitor.py      # 🔍 工作流 DAG 监控
│   │   ├── config_management.py     # 配置管理
│   │   ├── model_config.py          # 模型配置
│   │   └── cache_management.py      # 缓存管理
│   └── utils/
│       ├── analysis_runner.py       # 分析执行引擎
│       ├── workflow_state.py        # 工作流状态管理器
│       ├── progress_tracker.py      # 进度追踪
│       └── api_checker.py           # API 密钥检查
└── tradingagents/                   # 核心引擎
    ├── agents/                      # 12 个 AI Agent
    │   ├── analysts/                # 4 个分析师
    │   ├── researchers/             # 2 个研究员
    │   ├── managers/                # 2 个决策经理
    │   ├── risk_mgmt/               # 3 个风险分析师
    │   ├── trader/                  # 1 个交易员
    │   └── utils/                   # Agent 工具类
    ├── graph/                       # LangGraph 工作流引擎
    │   ├── trading_graph.py         # 主控制器
    │   ├── setup.py                 # DAG 图构建
    │   ├── propagation.py           # 节点传播与流式输出
    │   ├── conditional_logic.py     # 条件路由逻辑
    │   ├── reflection.py            # 反思与记忆
    │   └── signal_processing.py     # 信号处理
    ├── dataflows/                   # 数据获取层
    ├── llm_adapters/                # LLM 适配器
    ├── config/                      # 配置管理
    └── default_config.py            # 默认配置
```

## 2. DAG 工作流 — 12 节点有向图

```
START
  │
  ├── 📈 市场分析师 (Market Analyst)
  ├── 💭 社交分析师 (Social Analyst)
  ├── 📰 新闻分析师 (News Analyst)
  └── 💰 基本面分析师 (Fundamentals Analyst)
           │
     ┌─────┴─────┐
     ▼           ▼
  🐂 多头     🐻 空头
  研究员 ──→ 研究员
     │  辩论循环  │
     └─────┬─────┘
           ▼
     ⚖️ 研究经理 (Research Manager)
           │
           ▼
     💼 交易员 (Trader)
           │
   ┌───────┼───────┐
   ▼       ▼       ▼
  🔴 激进 🟡 中性 🟢 保守
  分析师   分析师   分析师
   │ 风险循环  │       │
   └───────┼───────┘
           ▼
     🏛️ 风险裁判 (Risk Judge)
           │
          END
```

### 节点职责

| 层级 | 节点 | 职责 |
|------|------|------|
| 分析层 | 市场分析师 | 技术指标分析 (MACD/RSI/均线) |
| 分析层 | 社交分析师 | 社交媒体情绪抓取 |
| 分析层 | 新闻分析师 | 新闻舆情分析 |
| 分析层 | 基本面分析师 | 财务报表分析 |
| 辩论层 | 多头研究员 | 看涨论据 (Bull Case) |
| 辩论层 | 空头研究员 | 看跌论据 (Bear Case) |
| 决策层 | 研究经理 | 综合决策：买入 / 卖出 / 持有 + 投资计划 |
| 执行层 | 交易员 | 交易计划制定 |
| 风险层 | 激进/中性/保守分析师 | 三维风险评估 |
| 裁决层 | 风险裁判 | 最终风控裁定 |

### 辩论与风险循环

- **辩论循环**: Bull ↔ Bear 研究员互相回应，最多 `max_debate_rounds × 2` 轮
- **风险循环**: 激进 → 保守 → 中性 三角辩论，最多 `max_risk_discuss_rounds × 3` 轮

## 3. LangGraph 工作流引擎

### 核心组件

```
TradingAgentsGraph (主控制器)
    ├── GraphSetup         — 构建 StateGraph + 注册节点/边
    ├── ConditionalLogic   — 条件路由 (辩论/风险循环控制)
    ├── Propagator         — 流式传播 (stream_mode=["values","updates"])
    ├── Reflector          — 反思记忆 (交易反馈学习)
    └── SignalProcessor    — 信号预处理
```

### 流式传播

```python
# propagation.py
stream_mode=["values", "updates"]
# values  → 获取完整状态快照
# updates → 获取每个节点的输出 (用于进度追踪)
```

## 4. Agent 体系 (12 个智能体)

| Agent | 文件 | LLM |
|-------|------|-----|
| 市场分析师 | `analysts/market_analyst.py` | quick_thinking |
| 社交分析师 | `analysts/social_media_analyst.py` | quick_thinking |
| 新闻分析师 | `analysts/news_analyst.py` | quick_thinking |
| 基本面分析师 | `analysts/fundamentals_analyst.py` | quick_thinking |
| 多头研究员 | `researchers/bull_researcher.py` | quick_thinking |
| 空头研究员 | `researchers/bear_researcher.py` | quick_thinking |
| 研究经理 | `managers/research_manager.py` | deep_thinking |
| 交易员 | `trader/trader.py` | quick_thinking |
| 激进分析师 | `risk_mgmt/aggresive_debator.py` | quick_thinking |
| 保守分析师 | `risk_mgmt/conservative_debator.py` | quick_thinking |
| 中性分析师 | `risk_mgmt/neutral_debator.py` | quick_thinking |
| 风险裁判 | `managers/risk_manager.py` | deep_thinking |

每个 Agent 通过 `memory` 组件获取历史反思经验。

## 5. LLM 适配器层

```
tradingagents/llm_adapters/
├── deepseek_adapter.py              # DeepSeek 云端 API (OpenAI 兼容)
├── deepseek_anthropic_adapter.py    # DeepSeek Anthropic 协议适配器
├── dashscope_adapter.py             # 阿里百炼适配器
├── openai_adapter.py                # OpenAI 适配器
└── google_adapter.py                # Google Gemini 适配器
```

默认使用 `deepseek-anthropic` 协议：
```bash
ANTHROPIC_AUTH_TOKEN=sk-xxx
ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
ANTHROPIC_MODEL=deepseek-v4-flash
```

## 6. 数据获取层

| 数据源 | 模块 | 用途 |
|------|------|------|
| Yahoo Finance | `yfin_utils.py` | 行情数据 (国际) |
| FinnHub | `finnhub_utils.py` | 新闻/财务数据 |
| Reddit | `reddit_utils.py` | 社交媒体情绪 |
| Google News | `googlenews_utils.py` | 实时新闻 |
| StockStats | `stockstats_utils.py` | 技术指标 |
| 通达信 (TDX) | `tdx_utils.py` | A 股实时行情 |
| AKShare | `chinese_finance_utils.py` | 中国财经数据 |
| Tushare | `interface.py` | A 股数据 |

## 7. Web 服务 (双端口架构)

### 8502 — 交易分析页面
```bash
streamlit run web/app.py --server.port 8502 --server.address 0.0.0.0
```
- 股票代码输入 → 分析参数配置 → 启动分析
- 实时进度追踪 → 结果报告展示
- 进程间状态同步到 `/tmp/tradingagents_workflow_state.json`

### 8503 — 管理后台
```bash
streamlit run web/management_app.py --server.port 8503 --server.address 0.0.0.0
```
- **工作流监控**: vis.js DAG 有向图，12 节点实时变色 (灰→红→绿)
- **配置管理**: LLM 模型配置、API Key 管理
- **框架配置**: 分析师选择、辩论轮次、后台地址
- **Agent 配置**: 每个 Agent 独立配置 LLM 和记忆

### 进程间通信

```
8502 analysis_runner.py ──→ workflow_state.py ──→ /tmp/tradingagents_workflow_state.json
                                                          │
8503 workflow_monitor.py ←── workflow_state.py ←──────────┘
           │
    vis.js DAG 渲染 (st.components.v1.html)
    每 2 秒轮询 get_state()
```

## 8. 状态管理

### AgentState (LangGraph 状态)

```python
class AgentState(TypedDict):
    messages: List[BaseMessage]          # 消息历史
    market_report: str                   # 市场分析报告
    sentiment_report: str                # 情绪分析报告
    news_report: str                     # 新闻分析报告
    fundamentals_report: str              # 基本面报告
    investment_debate_state: InvestDebateState  # 辩论状态
    risk_debate_state: RiskDebateState   # 风险辩论状态
    investment_plan: str                 # 投资计划
    final_trade_decision: str            # 最终决策
```

### WorkflowState (跨进程状态)

```json
{
  "session_id": "analysis_xxx",
  "status": "running|completed|error",
  "stock_symbol": "000858",
  "active_node": "market_analyst",
  "completed_nodes": ["market_analyst", "social_analyst", ...],
  "debate_round": {"current": 1, "max": 2, "active": true},
  "risk_round": {"current": 2, "max": 2, "active": true}
}
```

## 9. 核心配置

```python
# default_config.py
DEFAULT_CONFIG = {
    "llm_provider": "deepseek-anthropic",  # LLM 提供商
    "deep_think_llm": "deepseek-v4-flash", # 深度思考模型
    "quick_think_llm": "deepseek-v4-flash",# 快速思考模型
    "max_debate_rounds": 1,                # 最大辩论轮次
    "max_risk_discuss_rounds": 1,          # 最大风险讨论轮次
    "max_recur_limit": 200,                # 最大递归深度
    "online_tools": True,                  # 启用在线工具
    "language": "zh",                      # 输出语言
}
```

## 10. 快速开始

### 安装
```bash
cd AI-trade-route
pip install -r requirements.txt
```

### 配置 (复制 .env.example → .env)
```bash
# DeepSeek Anthropic API
ANTHROPIC_AUTH_TOKEN=sk-xxx
ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
ANTHROPIC_MODEL=deepseek-v4-flash

# 数据 API
FINNHUB_API_KEY=xxx
```

### 命令行
```bash
python main.py           # 分析 NVDA (示例)
```

### Web 界面
```bash
# 终端 1: 交易分析
streamlit run web/app.py --server.port 8502 --server.address 0.0.0.0

# 终端 2: 管理后台
streamlit run web/management_app.py --server.port 8503 --server.address 0.0.0.0
```

访问 `http://<host>:8502` 进行分析，`http://<host>:8503` 查看工作流监控。

## 11. 技术栈

| 层级 | 技术 |
|------|------|
| 工作流引擎 | LangGraph 0.5.x |
| LLM 框架 | LangChain |
| Web UI | Streamlit |
| 图表 | Plotly |
| DAG 可视化 | vis.js (CDN) |
| 数据 | yfinance, AKShare, FinnHub, Tushare |
| 向量存储 | ChromaDB |
| 缓存 | Redis |
| 语言 | Python ≥ 3.10 |
