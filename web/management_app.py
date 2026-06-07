!/usr/bin/env python3
"""
TradingAgents-CN 管理后台 - 独立应用
运行方式: streamlit run management_app.py --server.port 8503 --server.address 0.0.0.0
"""

import streamlit as st
import os
import json
from pathlib import Path

# ---- 页面配置 ----
st.set_page_config(
    page_title="aⁿ Andata | AI交易智能体路由",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---- 自定义样式 ----
st.markdown("""
<style>
/* 导航 radio 美化 — 玻璃态高对比 */
div[data-testid="stRadio"] > div {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.10);
    padding: 8px 10px;
    border-radius: 12px;
    margin-bottom: 8px;
}
div[data-testid="stRadio"] label {
    color: #8899aa !important;
    font-size: 11px !important;
    font-weight: 500 !important;
    padding: 4px 10px !important;
    border-radius: 20px !important;
    transition: all 0.2s;
    letter-spacing: 0.2px;
}
div[data-testid="stRadio"] label:hover {
    color: #e8ecf0 !important;
    background: rgba(255,255,255,0.10) !important;
}
div[data-testid="stRadio"] input:checked + label {
    color: #fff !important;
    background: #e74c3c !important;
    font-weight: 600 !important;
    box-shadow: 0 2px 8px rgba(231,76,60,0.5);
}
""", unsafe_allow_html=True)

# ---- 路径 ----
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
AGENT_MODELS_PATH = CONFIG_DIR / "agent_models.json"
FRAMEWORK_CONFIG_PATH = CONFIG_DIR / "framework_config.json"

# ---- 数据 ----
AGENT_META = {
    "market":           ("📈", "市场分析师",     "数据采集层"),
    "social":           ("💭", "社交分析师",     "数据采集层"),
    "news":             ("📰", "新闻分析师",     "数据采集层"),
    "fundamentals":     ("💰", "基本面分析师",   "数据采集层"),
    "bull_researcher":  ("🐂", "多头研究员",     "研究辩论层"),
    "bear_researcher":  ("🐻", "空头研究员",     "研究辩论层"),
    "research_manager": ("📋", "研究经理",       "研究辩论层"),
    "trader":           ("💼", "交易员",         "交易执行层"),
    "risky_analyst":    ("🔴", "激进风险分析师", "风险分析层"),
    "neutral_analyst":  ("🟡", "中性风险分析师", "风险分析层"),
    "safe_analyst":     ("🟢", "保守风险分析师", "风险分析层"),
    "risk_judge":       ("🏛️", "风险裁判",       "风险分析层"),
}

PROVIDERS = ["deepseek", "openai", "google", "anthropic"]
PROVIDER_MODELS = {
    "deepseek": ["deepseek-chat", "deepseek-coder"],
    "openai": ["gpt-4", "gpt-4-turbo", "gpt-4o", "gpt-3.5-turbo"],
    "google": ["gemini-pro", "gemini-2.0-flash", "gemini-2.5-pro"],
    "anthropic": ["claude-3-opus", "claude-3-sonnet", "claude-3-haiku", "claude-3.5-sonnet"],
}
ROLES = ["quick_think", "deep_think"]

FRAMEWORK_COMPONENTS = [
    {
        "key": "trading_graph",
        "name": "TradingAgentsGraph",
        "file": "tradingagents/graph/trading_graph.py",
        "desc": "主编排器，管理整个交易分析流程。负责初始化 LLM、创建 Agent、协调图的执行。",
        "params": [
            {"key": "max_debate_rounds", "label": "辩论轮数", "type": "slider",
             "min": 1, "max": 5, "default": 2},
            {"key": "max_risk_discuss_rounds", "label": "风险讨论轮数", "type": "slider",
             "min": 1, "max": 5, "default": 2},
            {"key": "memory_enabled", "label": "启用记忆", "type": "checkbox", "default": True},
        ],
    },
    {
        "key": "conditional_logic",
        "name": "ConditionalLogic",
        "file": "tradingagents/graph/conditional_logic.py",
        "desc": "边路由/流控制。控制 Agent 间的交互流程，决定何时继续、何时终止。",
        "params": [
            {"key": "max_analyst_retries", "label": "分析员最大重试次数", "type": "slider",
             "min": 1, "max": 5, "default": 3},
        ],
    },
    {
        "key": "propagator",
        "name": "Propagator",
        "file": "tradingagents/graph/propagation.py",
        "desc": "信息传播机制，创建初始状态，管理 Agent 间的信息流传递。",
        "params": [
            {"key": "max_recur_limit", "label": "最大递归限制", "type": "slider",
             "min": 50, "max": 500, "default": 200, "step": 10},
        ],
    },
    {
        "key": "reflector",
        "name": "Reflector",
        "file": "tradingagents/graph/reflection.py",
        "desc": "反思机制，在分析完成后从历史决策中学习，更新 Agent 记忆。",
        "params": [
            {"key": "reflection_enabled", "label": "启用反思", "type": "checkbox", "default": True},
        ],
    },
    {
        "key": "signal_processor",
        "name": "SignalProcessor",
        "file": "tradingagents/graph/signal_processing.py",
        "desc": "信号处理，整合各 Agent 的输出，提取结构化的交易信号（买入/卖出/持有 + 置信度）。",
        "params": [],
    },
]

MGMT_PAGES = [
    "📚 项目文档",
    "🌿 分支管理策略",
    "⚡ 分支快速指南",
    "⚙️ 核心框架",
    "🤖 智能体配置",
    "🔍 工作流监控",
]


# =============================================================================
# 工具函数
# =============================================================================

# 工作流监控页面
from pages.workflow_monitor import render_workflow_monitor


def _load_json(path: Path, default: dict = None) -> dict:
    if default is None:
        default = {}
    try:
        if path.exists():
            with open(path) as f:
                return json.load(f)
    except (json.JSONDecodeError, IOError):
        pass
    return default


def _save_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# =============================================================================
# 子页面: 项目文档
# =============================================================================

def render_project_docs():
    st.subheader("📚 项目文档")

    doc_cols = st.columns(3)
    docs = [
        ("🌿", "分支管理策略", "Git 分支命名规范\n合并策略规则\n代码审查流程\n保护分支配置"),
        ("⚡", "分支快速指南", "常用操作速查\n命令示例大全\n典型工作流程\n常见问题处理"),
    ]
    for col, (icon, title, desc) in zip(doc_cols, docs):
        with col:
            with st.container(border=True):
                st.markdown(f"### {icon} {title}")
                for line in desc.split("\n"):
                    st.markdown(f"- {line.strip()}")
                if st.button("📖 查看详情", key=f"doc_btn_{title}", use_container_width=True):
                    page_map = {
                        "分支管理策略": "🌿 分支管理策略",
                        "分支快速指南": "⚡ 分支快速指南",
                    }
                    st.session_state.mgmt_subpage = page_map[title]
                    st.rerun()

    st.divider()
    st.caption("💡 点击上方卡片或使用顶部导航栏切换页面")

    st.markdown("### 🛠️ 快捷操作")
    op_cols = st.columns(4)
    with op_cols[0]:
        st.info("📋 **查看当前分支**\n`git branch --show-current`")
    with op_cols[1]:
        st.success("🔄 **同步 develop**\n`git pull --rebase origin develop`")
    with op_cols[2]:
        st.warning("🧹 **清理本地分支**\n`git remote prune origin`")
    with op_cols[3]:
        st.error("📊 **查看日志图**\n`git log --oneline --graph -20`")


# =============================================================================
# 子页面: 分支管理策略
# =============================================================================

def render_branch_strategy():
    st.subheader("🌿 分支管理策略")

    st.markdown("### 📊 分支模型概览")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        with st.container(border=True):
            st.metric("🛡️ 长期分支", "2", "main / develop")
    with c2:
        with st.container(border=True):
            st.metric("🚀 短期分支", "3 类", "feature / hotfix / release")
    with c3:
        with st.container(border=True):
            st.metric("🔒 保护分支", "main", "需要 PR + 审查")
    with c4:
        with st.container(border=True):
            st.metric("📐 合并策略", "Squash", "保持历史整洁")

    st.markdown("### 🔄 分支工作流")
    stages = st.columns(5)
    stage_data = [
        ("🔵", "main", "生产环境", "#2196F3"),
        ("🟣", "release/*", "发布候选", "#9C27B0"),
        ("🟢", "develop", "开发主线", "#4CAF50"),
        ("🟠", "feature/*", "功能分支", "#FF9800"),
        ("🔴", "hotfix/*", "紧急修复", "#F44336"),
    ]
    for i, (col, (icon, name, desc, color)) in enumerate(zip(stages, stage_data)):
        with col:
            st.markdown(
                f"""<div style="text-align:center;padding:12px 4px;border-radius:8px;
                border-left:4px solid {color};background:{color}15;margin:4px 0;">
                <div style="font-size:28px;">{icon}</div>
                <div style="font-weight:bold;font-size:14px;">{name}</div>
                <div style="font-size:11px;color:#666;">{desc}</div>
                </div>""",
                unsafe_allow_html=True,
            )
    arrows = st.columns(4)
    for i, col in enumerate(arrows):
        with col:
            st.markdown(
                '<div style="text-align:center;font-size:24px;color:#999;">▼</div>',
                unsafe_allow_html=True,
            )
    st.markdown(
        """
        **正向流程**: `feature/*` → `develop` → `release/*` → `main`
        **紧急流程**: `main` → `hotfix/*` → `main` + `develop`
        """
    )

    st.markdown("### 📝 分支命名规范")
    naming_data = [
        ("🚀 功能分支", "feature/<模块>-<描述>", "feature/auth-add-oauth", "开发新功能"),
        ("🐛 修复分支", "fix/<模块>-<描述>", "fix/api-rate-limit", "修复 Bug"),
        ("🔧 重构分支", "refactor/<模块>", "refactor/cache-layer", "代码重构"),
        ("📦 发布分支", "release/<版本号>", "release/v2.1.0", "发布准备"),
        ("🚨 热修复", "hotfix/<版本号>-<描述>", "hotfix/v2.0.1-crash", "生产紧急修复"),
        ("📚 文档分支", "docs/<描述>", "docs/api-guide", "文档更新"),
    ]
    cols = st.columns([1.5, 2.5, 3, 1.5])
    for col, h in zip(cols, ["类型", "命名格式", "示例", "说明"]):
        with col:
            st.markdown(f"**{h}**")
    st.divider()
    for row in naming_data:
        cols = st.columns([1.5, 2.5, 3, 1.5])
        for col, val in zip(cols, row):
            with col:
                st.markdown(f"<span style='font-size:13px;'>{val}</span>", unsafe_allow_html=True)

    st.markdown("### 🔀 合并策略规则")
    c1, c2 = st.columns(2)
    with c1:
        with st.expander("📥 feature → develop", expanded=True):
            st.markdown("""
            | 规则 | 要求 |
            |------|------|
            | 合并方式 | **Squash Merge** |
            | 前置条件 | CI 通过 + 1 人审查 |
            | Commit 格式 | `type(scope): description` |
            """)
    with c2:
        with st.expander("📤 develop → main", expanded=True):
            st.markdown("""
            | 规则 | 要求 |
            |------|------|
            | 合并方式 | **Merge Commit** |
            | 前置条件 | CI 通过 + 2 人审查 |
            | Tag 要求 | 标注版本号 `vX.Y.Z` |
            """)

    st.markdown("### 🔒 分支保护规则")
    prot_cols = st.columns(3)
    for col, (title, rules, icon) in zip(prot_cols, [
        ("main 分支", ["禁止直接推送", "必须通过 PR", "至少 2 人审查", "CI 必须通过", "禁止 force push"], "🛡️"),
        ("develop 分支", ["禁止直接推送", "必须通过 PR", "至少 1 人审查", "CI 必须通过"], "🔐"),
        ("feature/* 分支", ["从 develop 拉出", "合并前 rebase develop", "命名符合规范", "及时清理已合并分支"], "📌"),
    ]):
        with col:
            with st.container(border=True):
                st.markdown(f"#### {icon} {title}")
                for rule in rules:
                    st.markdown(f"- ✅ {rule}")

    st.markdown("### 📋 Commit Message 规范")
    st.code("<type>(<scope>): <subject>\n\n<body>\n\n<footer>", language="text")
    type_cols = st.columns(3)
    types = [
        ("feat", "新功能"), ("fix", "Bug修复"), ("docs", "文档更新"),
        ("style", "代码格式"), ("refactor", "重构"), ("perf", "性能优化"),
        ("test", "测试相关"), ("chore", "构建/工具"), ("ci", "CI/CD"),
    ]
    for i, (t, desc) in enumerate(types):
        with type_cols[i % 3]:
            st.markdown(f"- **`{t}`**: {desc}")


# =============================================================================
# 子页面: 分支快速指南
# =============================================================================

def render_branch_guide():
    st.subheader("⚡ 分支快速指南")

    st.markdown("### 🆕 创建分支")
    create_cols = st.columns(2)
    with create_cols[0]:
        with st.container(border=True):
            st.markdown("#### 从当前分支创建")
            st.code("git checkout -b feature/new-feature", language="bash")
    with create_cols[1]:
        with st.container(border=True):
            st.markdown("#### 从指定分支创建")
            st.code("git checkout -b feature/new-feature develop", language="bash")

    st.divider()
    st.markdown("### 🔄 切换与查看分支")
    switch_cols = st.columns(3)
    with switch_cols[0]:
        st.code("git checkout develop", language="bash")
        st.caption("切换到 develop")
    with switch_cols[1]:
        st.code("git branch -a", language="bash")
        st.caption("列出所有分支（含远程）")
    with switch_cols[2]:
        st.code("git branch -vv", language="bash")
        st.caption("查看分支跟踪关系")

    st.divider()
    st.markdown("### 📥 合并分支")
    merge_cols = st.columns(2)
    with merge_cols[0]:
        with st.container(border=True):
            st.markdown("#### 🔀 普通合并")
            st.code("git checkout develop\ngit merge feature/new-feature", language="bash")
    with merge_cols[1]:
        with st.container(border=True):
            st.markdown("#### 🎯 Squash 合并（推荐）")
            st.code(
                "git checkout develop\n"
                "git merge --squash feature/new-feature\n"
                "git commit -m 'feat: add new feature'",
                language="bash",
            )

    st.divider()
    st.markdown("### 🧹 整理分支 (Rebase)")
    rebase_cols = st.columns(2)
    with rebase_cols[0]:
        with st.container(border=True):
            st.markdown("#### 同步上游到当前分支")
            st.code("git checkout feature/xxx\ngit rebase develop", language="bash")
    with rebase_cols[1]:
        with st.container(border=True):
            st.markdown("#### 交互式 Rebase（合并提交）")
            st.code("git rebase -i HEAD~3", language="bash")

    st.divider()
    st.markdown("### 🗑️ 删除分支")
    del_cols = st.columns(3)
    with del_cols[0]:
        st.code("git branch -d feature/done", language="bash")
        st.caption("安全删除（已合并）")
    with del_cols[1]:
        st.code("git branch -D feature/abandon", language="bash")
        st.caption("强制删除（未合并也删）")
    with del_cols[2]:
        st.code("git push origin --delete feature/done", language="bash")
        st.caption("删除远程分支")

    st.divider()
    st.markdown("### 📤 同步与更新")
    sync_cols = st.columns(2)
    with sync_cols[0]:
        with st.container(border=True):
            st.markdown("#### 推送分支")
            st.code("git push -u origin feature/new-feature", language="bash")
    with sync_cols[1]:
        with st.container(border=True):
            st.markdown("#### 拉取最新代码")
            st.code("git checkout develop\ngit pull --rebase origin develop", language="bash")

    st.divider()
    st.markdown("### 🗺️ 典型工作流程")
    wf_cols = st.columns(3)
    with wf_cols[0]:
        with st.container(border=True):
            st.markdown("#### 🚀 新功能开发")
            st.code(
                "git checkout develop\ngit pull --rebase\n"
                "git checkout -b feature/xxx\n\n"
                "git add .\ngit commit -m 'feat: xxx'\n\n"
                "git push -u origin feature/xxx",
                language="bash",
            )
    with wf_cols[1]:
        with st.container(border=True):
            st.markdown("#### 🚨 紧急修复")
            st.code(
                "git checkout main\ngit pull\n"
                "git checkout -b hotfix/v1.0.1\n\n"
                "git commit -m 'fix: xxx'\n\n"
                "git checkout main\ngit merge hotfix/v1.0.1\n"
                "git checkout develop\ngit merge hotfix/v1.0.1",
                language="bash",
            )
    with wf_cols[2]:
        with st.container(border=True):
            st.markdown("#### 🔄 同步上游")
            st.code(
                "git remote add upstream <URL>\n"
                "git fetch upstream\n\n"
                "git checkout develop\ngit merge upstream/main\n\n"
                "git push origin develop",
                language="bash",
            )

    st.markdown("### 🚑 常见问题处理")
    issue_cols = st.columns(2)
    with issue_cols[0]:
        with st.expander("❌ 合并冲突"):
            st.code(
                "git status\n\n"
                "git add <resolved-file>\ngit commit\n\n"
                "git merge --abort",
                language="bash",
            )
        with st.expander("❌ 提交到错误分支"):
            st.code(
                "git log  # 记下 commit hash\n"
                "git checkout correct-branch\n"
                "git cherry-pick <commit-hash>\n"
                "git checkout wrong-branch\n"
                "git reset --hard HEAD~1",
                language="bash",
            )
    with issue_cols[1]:
        with st.expander("❌ 误删分支"):
            st.code("git reflog\ngit checkout -b recovered <hash>", language="bash")
        with st.expander("❌ 本地混乱想重来"):
            st.code(
                "git fetch origin\n"
                "git checkout develop\n"
                "git reset --hard origin/develop",
                language="bash",
            )
            st.warning("⚠️ 会丢失本地所有未推送的改动，请确认后再执行")


# =============================================================================
# 子页面: 核心框架配置
# =============================================================================

def render_workflow():
    """渲染当前工作流状态流程图 — 4层 Agent 架构"""
    st.markdown("### 🔄 当前工作流")

    agent_data = _load_json(AGENT_MODELS_PATH, {
        "agents": {}, "default_provider": "deepseek", "default_model": "deepseek-chat"
    })
    agents = agent_data.get("agents", {})
    dp = agent_data.get("default_provider", "deepseek")
    dm = agent_data.get("default_model", "deepseek-chat")

    fw = _load_json(FRAMEWORK_CONFIG_PATH, {
        "max_debate_rounds": 2, "max_risk_discuss_rounds": 2,
        "memory_enabled": True, "max_analyst_retries": 3,
        "max_recur_limit": 200, "reflection_enabled": True,
    })

    def _agent_model(agent_id, default_role="quick_think"):
        a = agents.get(agent_id, {})
        p = a.get("provider", dp)
        m = a.get("model", dm)
        r = a.get("role", default_role)
        role_icon = "🧠" if r == "deep_think" else "⚡"
        return f"{role_icon} {p}/{m}"

    layers = [
        {
            "name": "数据采集层", "icon": "📡",
            "color": "#2196F3", "bg": "#E3F2FD",
            "agents": ["market", "social", "news", "fundamentals"],
            "desc": "并行采集市场、社交、新闻、基本面数据",
            "param": None,
        },
        {
            "name": "研究辩论层", "icon": "🔬",
            "color": "#9C27B0", "bg": "#F3E5F5",
            "agents": ["bull_researcher", "bear_researcher", "research_manager"],
            "desc": f"多空辩论 ×{fw.get('max_debate_rounds',2)}轮",
            "param": f"max_debate_rounds={fw.get('max_debate_rounds',2)}",
        },
        {
            "name": "交易执行层", "icon": "💼",
            "color": "#FF9800", "bg": "#FFF3E0",
            "agents": ["trader"],
            "desc": f"最大重试×{fw.get('max_analyst_retries',3)} | 递归限制×{fw.get('max_recur_limit',200)}",
            "param": None,
        },
        {
            "name": "风险分析层", "icon": "🛡️",
            "color": "#F44336", "bg": "#FFEBEE",
            "agents": ["risky_analyst", "neutral_analyst", "safe_analyst", "risk_judge"],
            "desc": f"三方风险评估 ×{fw.get('max_risk_discuss_rounds',2)}轮 → 裁判裁决",
            "param": f"max_risk_discuss_rounds={fw.get('max_risk_discuss_rounds',2)}",
        },
    ]

    cols = st.columns([5, 1, 5, 1, 5, 1, 5])
    for i, layer in enumerate(layers):
        col_idx = i * 2
        with cols[col_idx]:
            # 卡片: 白色底 + 彩色头部条 + agent chips
            card_html = '<div style="background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 6px rgba(0,0,0,0.10);margin-bottom:4px;">'
            card_html += '<div style="background:' + layer['color'] + ';padding:8px 14px;color:#fff;font-weight:700;font-size:14px;">'
            card_html += layer['icon'] + ' ' + layer['name']
            card_html += '</div><div style="padding:10px 14px;">'
            card_html += '<div style="color:#555;font-size:12px;margin-bottom:8px;padding:6px 10px;background:' + layer['bg'] + ';border-left:3px solid ' + layer['color'] + ';border-radius:4px;">'
            card_html += layer['desc']
            if layer.get("param"):
                card_html += '<br><span style="font-size:9px;color:' + layer['color'] + ';">⚙️ ' + layer['param'] + '</span>'
            card_html += '</div><div style="display:flex;flex-wrap:wrap;gap:6px;padding:0 10px 10px;">'
            for agent_id in layer["agents"]:
                icon, name, _ln = AGENT_META.get(agent_id, ("🤖", agent_id, ""))
                role_default = "deep_think" if agent_id in ("research_manager", "risk_judge") else "quick_think"
                model_str = _agent_model(agent_id, role_default)
                card_html += '<div style="flex:1 1 45%;min-width:90px;padding:6px 8px;background:' + layer['bg'] + ';border-radius:6px;font-size:12px;text-align:center;">'
                card_html += '<div style="font-size:15px;">' + icon + '</div>'
                card_html += '<div style="font-weight:600;color:#333;font-size:11px;">' + name + '</div>'
                card_html += '<div style="color:#888;font-size:10px;">' + model_str + '</div>'
                card_html += '</div>'
            card_html += '</div></div>'
            st.markdown(card_html, unsafe_allow_html=True)

        # Arrow between layers
        if col_idx < 6:
            with cols[col_idx + 1]:
                st.markdown(
                    '<div style="text-align:center;font-size:2em;color:#aaa;padding-top:40px;">▶</div>',
                    unsafe_allow_html=True,
                )

    st.markdown("---")


def render_framework_config():
    st.subheader("⚙️ 核心框架配置")

    # 1. 工作流流程图
    render_workflow()

    # 2. 研究深度 → 轮数动态映射表
    st.markdown("### 📐 研究深度 → 轮数动态映射")
    st.info(
        "用户在 **交易分析页面** 选择的 **研究深度 (1-5)** 会在运行时动态覆盖 "
        "下方的 `max_debate_rounds` 和 `max_risk_discuss_rounds` 基础默认值。"
    )

    depth_map = [
        ("🔹 深度 1", "快速分析", "1 轮", "1 轮", "~1 分钟"),
        ("🔹 深度 2", "基础分析", "2 轮", "2 轮", "~2 分钟"),
        ("🔹 深度 3", "标准分析", "3 轮", "3 轮", "~3-5 分钟"),
        ("🔹 深度 4", "深度分析", "4 轮", "4 轮", "~5-8 分钟"),
        ("🔹 深度 5", "全面分析", "5 轮", "5 轮", "~8-15 分钟"),
    ]

    # Header row
    hcols = st.columns([1.3, 1.2, 1.2, 1.3, 1])
    for c, h in zip(hcols, ["研究深度", "辩论轮数", "风险讨论轮数", "分析类型", "预计耗时"]):
        with c:
            st.markdown(f"**{h}**")

    # Data rows
    for depth_label, dtype, debate_r, risk_r, est in depth_map:
        rcols = st.columns([1.3, 1.2, 1.2, 1.3, 1])
        with rcols[0]:
            st.markdown(depth_label)
        with rcols[1]:
            st.markdown(f"`{debate_r}`")
        with rcols[2]:
            st.markdown(f"`{risk_r}`")
        with rcols[3]:
            st.caption(dtype)
        with rcols[4]:
            st.caption(est)

    st.markdown("---")

    st.warning(
        "⚠️ `max_debate_rounds` 和 `max_risk_discuss_rounds` 在此处设置的是 **基础默认值**。"
        "实际运行时，用户在交易分析页选择的 **研究深度** 会映射为实际轮数"
        " (1→1轮, 2→2轮, 3→3轮, 4→4轮, 5→5轮)，覆盖此处的值。",
    )

    current_config = _load_json(FRAMEWORK_CONFIG_PATH, {
        "max_debate_rounds": 2,
        "max_risk_discuss_rounds": 2,
        "memory_enabled": True,
        "max_analyst_retries": 3,
        "max_recur_limit": 200,
        "reflection_enabled": True,
    })

    new_config = {}
    for comp in FRAMEWORK_COMPONENTS:
        with st.expander(f"**{comp['name']}** — `{comp['file']}`", expanded=(len(comp['params']) > 0)):
            st.markdown(comp['desc'])
            if not comp['params']:
                st.caption("ℹ️ 此组件为只读展示，无可调参数。")
                continue
            for param in comp['params']:
                key = param['key']
                if param['type'] == 'slider':
                    new_config[key] = st.slider(
                        param['label'],
                        min_value=param['min'],
                        max_value=param['max'],
                        value=current_config.get(key, param['default']),
                        step=param.get('step', 1),
                        key=f"fw_{key}",
                    )
                elif param['type'] == 'checkbox':
                    new_config[key] = st.checkbox(
                        param['label'],
                        value=current_config.get(key, param['default']),
                        key=f"fw_{key}",
                    )

    col1, col2, _ = st.columns([1, 1, 3])
    with col1:
        if st.button("💾 保存框架配置", type="primary", use_container_width=True):
            _save_json(FRAMEWORK_CONFIG_PATH, new_config)
            st.success("框架配置已保存到 `config/framework_config.json`")
            st.rerun()
    with col2:
        if st.button("🔄 恢复默认", use_container_width=True):
            if FRAMEWORK_CONFIG_PATH.exists():
                FRAMEWORK_CONFIG_PATH.unlink()
            st.success("已恢复默认配置")
            st.rerun()


# =============================================================================
# 子页面: 智能体配置
# =============================================================================

def render_agent_config():
    st.subheader("🤖 智能体模型配置")

    agent_data = _load_json(AGENT_MODELS_PATH, {
        "agents": {},
        "default_provider": "deepseek",
        "default_model": "deepseek-chat",
    })
    agents = agent_data.get("agents", {})

    st.markdown("### 🌐 全局默认值")
    col1, col2 = st.columns(2)
    with col1:
        default_provider = st.selectbox(
            "默认 Provider",
            PROVIDERS,
            index=PROVIDERS.index(agent_data.get("default_provider", "deepseek")) if agent_data.get("default_provider", "deepseek") in PROVIDERS else 0,
            key="agent_default_provider",
        )
    with col2:
        default_models = PROVIDER_MODELS.get(default_provider, PROVIDER_MODELS["deepseek"])
        default_model = st.selectbox(
            "默认 Model",
            default_models,
            index=default_models.index(agent_data.get("default_model", "deepseek-chat")) if agent_data.get("default_model", "deepseek-chat") in default_models else 0,
            key="agent_default_model",
        )

    st.divider()

    layers = {
        "数据采集层": ["market", "social", "news", "fundamentals"],
        "研究辩论层": ["bull_researcher", "bear_researcher", "research_manager"],
        "交易执行层": ["trader"],
        "风险分析层": ["risky_analyst", "neutral_analyst", "safe_analyst", "risk_judge"],
    }
    layer_colors = {"数据采集层": "🟦", "研究辩论层": "🟪", "交易执行层": "🟧", "风险分析层": "🟥"}

    new_agents = {}
    for layer_name, agent_keys in layers.items():
        color = layer_colors.get(layer_name, "⬜")
        st.markdown(f"#### {color} {layer_name}")

        for agent_key in agent_keys:
            icon, display_name, _ = AGENT_META[agent_key]
            current = agents.get(agent_key, {
                "provider": default_provider,
                "model": default_model,
                "role": "quick_think",
            })
            cols = st.columns([3, 2, 2, 1.5])
            with cols[0]:
                st.markdown(f"{icon} **{display_name}**")
                st.caption(f"`{agent_key}`")
            with cols[1]:
                provider = st.selectbox(
                    "Provider", PROVIDERS,
                    index=PROVIDERS.index(current.get("provider", "deepseek")) if current.get("provider", "deepseek") in PROVIDERS else 0,
                    key=f"agent_{agent_key}_prov", label_visibility="collapsed",
                )
            with cols[2]:
                models_for_provider = PROVIDER_MODELS.get(provider, PROVIDER_MODELS["deepseek"])
                model = st.selectbox(
                    "Model", models_for_provider,
                    index=models_for_provider.index(current.get("model", "deepseek-chat")) if current.get("model", "deepseek-chat") in models_for_provider else 0,
                    key=f"agent_{agent_key}_mdl", label_visibility="collapsed",
                )
            with cols[3]:
                role = st.selectbox(
                    "Role", ROLES,
                    index=ROLES.index(current.get("role", "quick_think")) if current.get("role", "quick_think") in ROLES else 0,
                    key=f"agent_{agent_key}_role", label_visibility="collapsed",
                    format_func=lambda r: "🧠 深度思考" if r == "deep_think" else "⚡ 快速响应",
                )
            new_agents[agent_key] = {"provider": provider, "model": model, "role": role}

    st.divider()
    col1, col2, _ = st.columns([1, 1, 3])
    with col1:
        if st.button("💾 保存智能体配置", type="primary", use_container_width=True, key="save_agent_config"):
            _save_json(AGENT_MODELS_PATH, {
                "agents": new_agents,
                "default_provider": default_provider,
                "default_model": default_model,
            })
            st.success("智能体配置已保存到 `config/agent_models.json`")
            st.rerun()
    with col2:
        if st.button("🔄 全部重置为默认", use_container_width=True, key="reset_agent_config"):
            reset_data = {"agents": {}, "default_provider": PROVIDERS[0], "default_model": PROVIDER_MODELS[PROVIDERS[0]][0]}
            for agent_key in AGENT_META:
                role = "deep_think" if agent_key in ("research_manager", "risk_judge") else "quick_think"
                reset_data["agents"][agent_key] = {
                    "provider": reset_data["default_provider"],
                    "model": reset_data["default_model"],
                    "role": role,
                }
            _save_json(AGENT_MODELS_PATH, reset_data)
            st.success("已重置所有智能体为默认配置")
            st.rerun()


# =============================================================================
# 子页面导航 + 路由
# =============================================================================

MGMT_ROUTER = {
    "📚 项目文档": render_project_docs,
    "🌿 分支管理策略": render_branch_strategy,
    "⚡ 分支快速指南": render_branch_guide,
    "⚙️ 核心框架": render_framework_config,
    "🤖 智能体配置": render_agent_config,
    "🔍 工作流监控": render_workflow_monitor,
}


def _render_nav():
    """顶部水平导航 radio"""
    if "mgmt_subpage" not in st.session_state:
        st.session_state.mgmt_subpage = "📚 项目文档"

    idx = MGMT_PAGES.index(st.session_state.mgmt_subpage) if st.session_state.mgmt_subpage in MGMT_PAGES else 0
    selected = st.radio(
        "导航",
        MGMT_PAGES,
        index=idx,
        horizontal=True,
        label_visibility="collapsed",
        key="mgmt_nav",
    )
    if selected != st.session_state.mgmt_subpage:
        st.session_state.mgmt_subpage = selected
        st.rerun()
    return st.session_state.mgmt_subpage


# =============================================================================
# 主入口
# =============================================================================

def main():
    # ---- 页眉横幅 — 置于最顶端 ----
    st.markdown(
        """
        <div style="
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
            padding: 20px 28px;
            border-radius: 12px;
            margin-bottom: 12px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-left: 4px solid #e74c3c;
        ">
            <div>
                <div style="display: flex; align-items: baseline; gap: 12px;">
                    <span style="
                        color: #e74c3c;
                        font-size: 26px;
                        font-weight: 800;
                        letter-spacing: 1px;
                    ">a&#8319; Andata</span>
                    <span style="
                        color: #a0a0b8;
                        font-size: 15px;
                        font-weight: 400;
                    ">| AI交易智能体路由</span>
                </div>
                <div style="
                    color: #707088;
                    font-size: 12px;
                    margin-top: 4px;
                ">Multi-Agent Trading Intelligence</div>
            </div>
            <div style="
                display: flex;
                align-items: center;
                gap: 8px;
                color: #4CAF50;
                font-size: 13px;
            ">
                <span style="
                    display: inline-block;
                    width: 10px;
                    height: 10px;
                    background: #4CAF50;
                    border-radius: 50%;
                    box-shadow: 0 0 6px #4CAF50;
                "></span>
                系统运行中
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 侧边栏
    with st.sidebar:
        st.markdown("### 🔧 管理后台")
        st.markdown("TradingAgents-CN 项目管理中心")
        st.divider()
        st.markdown(f"**当前页面**: {st.session_state.get('mgmt_subpage', '📚 项目文档')}")
        st.divider()
        st.caption("主分析应用 → :8502")
        st.caption("管理后台 → :8503")

    # 导航菜单
    subpage = _render_nav()
    parts = subpage.split(" ", 1)
    name = parts[1] if len(parts) > 1 else subpage

    st.caption(f"管理后台 > {name}")
    st.divider()

    render_func = MGMT_ROUTER.get(subpage, render_project_docs)
    render_func()


if __name__ == "__main__":
    main()
