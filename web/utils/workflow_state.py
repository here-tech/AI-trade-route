"""
工作流状态共享管理器
写入 /tmp/tradingagents_workflow_state.json，供 8502 和 8503 进程间通信
"""

import json
import os
import re
import time
from pathlib import Path

STATE_FILE = Path("/tmp/tradingagents_workflow_state.json")

# 12 个用户可见的 Agent 节点 — 中文名 → node_id
NODE_LABELS = {
    "市场分析师":    "market_analyst",
    "社交媒体分析师": "social_analyst",
    "新闻分析师":    "news_analyst",
    "基本面分析师":  "fundamentals_analyst",
    "多头研究员":    "bull_researcher",
    "空头研究员":    "bear_researcher",
    "研究经理":      "research_manager",
    "交易员":        "trader",
    "激进风险分析师": "risky_analyst",
    "中性风险分析师": "neutral_analyst",
    "保守风险分析师": "safe_analyst",
    "风险裁判":      "risk_judge",
}

# node_id → 中文名（反向映射）
NODE_ID_TO_NAME = {v: k for k, v in NODE_LABELS.items()}

# 哪些 node 属于辩论组/风险组（用于高亮框判断）
DEBATE_NODES = {"bull_researcher", "bear_researcher", "research_manager"}
RISK_NODES = {"risky_analyst", "neutral_analyst", "safe_analyst", "risk_judge"}

# trading_graph.py 的 12 个节点 key → node_id（用于解析 [NodeName] 后缀）
GRAPH_NODE_MAP = {
    "Market Analyst":       "market_analyst",
    "Social Analyst":       "social_analyst",
    "News Analyst":         "news_analyst",
    "Fundamentals Analyst": "fundamentals_analyst",
    "Bull Researcher":      "bull_researcher",
    "Bear Researcher":      "bear_researcher",
    "Research Manager":     "research_manager",
    "Trader":               "trader",
    "Risky Analyst":        "risky_analyst",
    "Neutral Analyst":      "neutral_analyst",
    "Safe Analyst":         "safe_analyst",
    "Risk Judge":           "risk_judge",
}

# 备用：通过 emoji 精准识别 3 个风险分析师（emoji = 唯一标识）
EMOJI_NODE_MAP = {
    "🔴": "risky_analyst",
    "🟡": "neutral_analyst",
    "🟢": "safe_analyst",
}

# 备用：通过关键词模糊匹配（用于非 graph 节点消息的兼容）
FALLBACK_KEYWORDS = [
    ("市场分析师",     "market_analyst"),
    ("社交媒体分析师", "social_analyst"),
    ("新闻分析师",     "news_analyst"),
    ("基本面分析师",   "fundamentals_analyst"),
    ("🐂",             "bull_researcher"),
    ("多头",           "bull_researcher"),
    ("🐻",             "bear_researcher"),
    ("空头",           "bear_researcher"),
    ("研究经理",       "research_manager"),
    ("综合决策",       "research_manager"),
    ("交易员",         "trader"),
    ("交易计划",       "trader"),
    ("风险裁判",       "risk_judge"),
    ("最终裁定",       "risk_judge"),
]


def _default_state():
    return {
        "session_id": "",
        "status": "idle",       # idle | running | completed | error
        "stock_symbol": "",
        "start_time": 0,
        "active_node": None,    # node_id 或 None
        "completed_nodes": [],  # [node_id, ...]
        "debate_round": {"current": 0, "max": 2, "active": False},
        "risk_round": {"current": 0, "max": 2, "active": False},
        "last_update": 0,
    }


def get_state():
    """读取当前状态"""
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return _default_state()


def _save_state(state):
    """写入状态文件"""
    state["last_update"] = time.time()
    # 原子写入：先写临时文件再 rename
    tmp = str(STATE_FILE) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, str(STATE_FILE))


def init_state(session_id, stock_symbol):
    """初始化新分析"""
    state = _default_state()
    state["session_id"] = session_id
    state["stock_symbol"] = stock_symbol
    state["status"] = "running"
    state["start_time"] = time.time()
    _save_state(state)


def set_node_active(node_name):
    """
    将某个节点标记为"进行中"
    同时将上一个活跃节点（如果有）标记为完成
    """
    state = get_state()
    prev = state.get("active_node")

    # 如果和当前活跃节点相同，不重复标记
    if prev == node_name:
        return

    # 将上一个活跃节点移入完成列表
    completed = state.setdefault("completed_nodes", [])
    if prev and prev != node_name and prev not in completed:
        completed.append(prev)

    # 检测辩论轮次 — 如果节点头在辩论组，debate_round.active=True
    if node_name in DEBATE_NODES:
        rnd = state.setdefault("debate_round", {"current": 0, "max": 2, "active": False})
        if not rnd.get("active"):
            # 新辩论周期开始
            rnd["active"] = True
        if node_name in ("bull_researcher", "bear_researcher"):
            rnd["current"] = rnd.get("current", 0) + 1
    else:
        # 离开辩论组时关闭辩论框
        if prev and prev in DEBATE_NODES:
            rnd = state.setdefault("debate_round", {})
            rnd["active"] = False

    # 检测风险轮次
    if node_name in RISK_NODES:
        rnd = state.setdefault("risk_round", {"current": 0, "max": 2, "active": False})
        if not rnd.get("active"):
            rnd["active"] = True
        if node_name in ("risky_analyst", "neutral_analyst", "safe_analyst"):
            rnd["current"] = rnd.get("current", 0) + 1
    else:
        if prev and prev in RISK_NODES:
            rnd = state.setdefault("risk_round", {})
            rnd["active"] = False

    state["active_node"] = node_name
    _save_state(state)


def set_node_completed(node_name):
    """将某个节点标记为完成"""
    state = get_state()
    completed = state.setdefault("completed_nodes", [])
    if node_name not in completed:
        completed.append(node_name)
    if state.get("active_node") == node_name:
        state["active_node"] = None
    _save_state(state)


def set_status(status):
    """设置分析状态"""
    state = get_state()
    state["status"] = status
    if status in ("completed", "error"):
        # 将最后的活跃节点也标记为完成
        completed = state.setdefault("completed_nodes", [])
        if state.get("active_node") and state["active_node"] not in completed:
            completed.append(state["active_node"])
        state["active_node"] = None
        state["debate_round"]["active"] = False
        state["risk_round"]["active"] = False
    _save_state(state)


def identify_node_from_message(message):
    """
    从进度消息中识别 node_id
    优先解析 [NodeName] 后缀（由 trading_graph.py 注入）
    其次按 emoji 精准识别（3 个风险分析师）
    最后按关键词模糊匹配
    返回 node_id 或 None
    """
    # 方法1: 解析 [NodeName] 后缀（最可靠）
    m = re.search(r'\[([^\]]+)\]$', message)
    if m:
        graph_name = m.group(1)
        node_id = GRAPH_NODE_MAP.get(graph_name)
        if node_id:
            return node_id

    # 方法2: emoji 精准匹配（3 个风险分析师靠 emoji 区分）
    for emoji, node_id in EMOJI_NODE_MAP.items():
        if emoji in message:
            return node_id

    # 方法3: 中英文关键词模糊匹配（兼容旧格式 / 非 graph 消息）
    for keyword, node_id in FALLBACK_KEYWORDS:
        if keyword in message:
            return node_id

    return None


def reset():
    """清理状态"""
    state = _default_state()
    _save_state(state)
