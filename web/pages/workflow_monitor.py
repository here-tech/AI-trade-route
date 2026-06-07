""
工作流有向图监控页面
使用 vis.js CDN 渲染 DAG，实时显示分析进度
"""

import streamlit as st
import time
import sys
from pathlib import Path

_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from utils.workflow_state import get_state, NODE_ID_TO_NAME

VIS_JS_CDN = "https://cdn.jsdelivr.net/npm/vis-network@9.1.2/dist/vis-network.min.js"

NODES_DEF = [
    {"id": "market_analyst",      "label": "市场分析师",   "icon": "📈", "level": 0},
    {"id": "social_analyst",      "label": "社交分析师",   "icon": "💭", "level": 0},
    {"id": "news_analyst",        "label": "新闻分析师",   "icon": "📰", "level": 0},
    {"id": "fundamentals_analyst","label": "基本面分析师", "icon": "💰", "level": 0},
    {"id": "bull_researcher",     "label": "多头研究员",   "icon": "🐂", "level": 1},
    {"id": "bear_researcher",     "label": "空头研究员",   "icon": "🐻", "level": 1},
    {"id": "research_manager",    "label": "研究经理",     "icon": "📋", "level": 2},
    {"id": "trader",              "label": "交易员",       "icon": "💼", "level": 3},
    {"id": "risky_analyst",       "label": "激进分析师",   "icon": "🔴", "level": 4},
    {"id": "neutral_analyst",     "label": "中性分析师",   "icon": "🟡", "level": 4},
    {"id": "safe_analyst",        "label": "保守分析师",   "icon": "🟢", "level": 4},
    {"id": "risk_judge",          "label": "风险裁判",     "icon": "🏛️", "level": 5},
]

EDGES_DEF = [
    {"from": "market_analyst",      "to": "bull_researcher"},
    {"from": "market_analyst",      "to": "bear_researcher"},
    {"from": "social_analyst",      "to": "bull_researcher"},
    {"from": "social_analyst",      "to": "bear_researcher"},
    {"from": "news_analyst",        "to": "bull_researcher"},
    {"from": "news_analyst",        "to": "bear_researcher"},
    {"from": "fundamentals_analyst","to": "bull_researcher"},
    {"from": "fundamentals_analyst","to": "bear_researcher"},
    {"from": "bull_researcher",     "to": "research_manager"},
    {"from": "bear_researcher",     "to": "research_manager"},
    {"from": "research_manager",    "to": "trader"},
    {"from": "trader",              "to": "risky_analyst"},
    {"from": "trader",              "to": "neutral_analyst"},
    {"from": "trader",              "to": "safe_analyst"},
    {"from": "risky_analyst",       "to": "risk_judge"},
    {"from": "neutral_analyst",     "to": "risk_judge"},
    {"from": "safe_analyst",        "to": "risk_judge"},
]


def build_dag_html(state):
    """构建 vis.js DAG HTML"""
    active_node = state.get("active_node")
    completed_nodes = state.get("completed_nodes", [])

    nodes_js = []
    for nd in NODES_DEF:
        nid = nd["id"]
        if nid == active_node:
            bg, bd, fc, fs, bw = "#e74c3c", "#c0392b", "#fff", 14, 3
        elif nid in completed_nodes:
            bg, bd, fc, fs, bw = "#27ae60", "#1e8449", "#fff", 13, 2
        else:
            bg, bd, fc, fs, bw = "#bdc3c7", "#95a5a6", "#555", 12, 2

        nodes_js.append(
            '{id:"%s",label:"%s %s",level:%d,'
            'color:{background:"%s",border:"%s"},'
            'font:{color:"%s",size:%d},borderWidth:%d}' % (
                nid, nd["icon"], nd["label"], nd["level"],
                bg, bd, fc, fs, bw
            )
        )

    edges_js = []
    for e in EDGES_DEF:
        fr, to = e["from"], e["to"]
        if fr in completed_nodes and to in completed_nodes:
            clr = '"color":"#27ae60","width":2'
        elif fr == active_node or to == active_node:
            clr = '"color":"#e74c3c","width":2.5'
        else:
            clr = '"color":"#d5d5d5","width":1'
        edges_js.append('{from:"%s",to:"%s",%s,arrows:"to"}' % (fr, to, clr))

    status_text = {"idle": "⏳ 等待分析", "running": "⚡ 分析运行中",
                   "completed": "✅ 分析完成", "error": "❌ 分析出错"}
    status_label = status_text.get(state.get("status", "idle"), "")
    stock = state.get("stock_symbol", "")
    stock_str = " — %s" % stock if stock else ""

    debate_r = state.get("debate_round", {})
    risk_r = state.get("risk_round", {})
    round_info = ""
    if debate_r.get("active"):
        round_info += "辩论%s/%s " % (debate_r.get("current", 0), debate_r.get("max", 2))
    if risk_r.get("active"):
        round_info += "风险%s/%s" % (risk_r.get("current", 0), risk_r.get("max", 2))

    active_id = active_node or ""

    # Build compact HTML with minimal newlines
    html_parts = [
        '<!DOCTYPE html><html><head><meta charset="utf-8">',
        '<script src="', VIS_JS_CDN, '"></script>',
        '<style>',
        'body{margin:0;padding:0;font-family:"Microsoft YaHei",sans-serif;background:#f8f9fa;}',
        '#graph{width:100%;height:600px;border:1px solid #dee2e6;border-radius:8px;background:#fff;}',
        '.bar{display:flex;align-items:center;gap:12px;padding:8px 0;font-size:13px;flex-wrap:wrap;}',
        '.lg{display:flex;gap:16px;}.lg-i{display:flex;align-items:center;gap:4px;font-size:12px;}',
        '.lg-d{width:12px;height:12px;border-radius:3px;display:inline-block;}',
        '</style></head><body>',
        '<div class="bar">',
        '<b style="font-size:15px;">a&#8319; Andata | AI交易智能体路由</b>',
        '<span style="color:#666;">| ', status_label, stock_str, '</span>',
    ]
    if round_info:
        html_parts.append('<span style="color:#e74c3c;font-weight:600;">🔄 ')
        html_parts.append(round_info)
        html_parts.append('</span>')
    html_parts.extend([
        '<span class="lg">',
        '<span class="lg-i"><span class="lg-d" style="background:#e74c3c;"></span>进行中</span>',
        '<span class="lg-i"><span class="lg-d" style="background:#27ae60;"></span>已完成</span>',
        '<span class="lg-i"><span class="lg-d" style="background:#bdc3c7;"></span>等待中</span>',
        '</span></div>',
        '<div id="graph"></div><script>',
        'var nodes=new vis.DataSet([', ",\n".join(nodes_js), ']);',
        'var edges=new vis.DataSet([', ",\n".join(edges_js), ']);',
        'var network=new vis.Network(',
        "document.getElementById('graph'),",
        '{nodes:nodes,edges:edges},',
        '{layout:{hierarchical:{direction:"UD",sortMethod:"directed",nodeSpacing:160,levelSeparation:100}},',
        'physics:{enabled:false},',
        'edges:{smooth:{type:"cubicBezier",forceDirection:"vertical"}},',
        'nodes:{shape:"box",shapeProperties:{borderRadius:8},margin:{top:6,bottom:6,left:10,right:10},widthConstraint:{minimum:90,maximum:170}},',
        'interaction:{hover:true,tooltipDelay:80},',
        '});',
    ])
    if active_id and active_id != "None":
        html_parts.append(
            "network.once('stabilized',function(){network.focus('%s',{scale:1.08,animation:{duration:400}})});" % active_id
        )
    html_parts.append('</script></body></html>')

    return "".join(html_parts)


def render_workflow_monitor():
    """渲染工作流监控主页面"""
    st.markdown("### 🔍 工作流实时监控")

    state = get_state()

    col1, col2, col3 = st.columns([1, 1, 3])
    with col1:
        auto_refresh = st.checkbox("🔄 自动刷新", value=True, key="wf_ar")
    with col2:
        refresh_sec = st.selectbox("刷新间隔", [1, 2, 3, 5], index=1, key="wf_rs")

    status_map = {"idle": "⏳ 等待分析", "running": "⚡ 分析运行中",
                  "completed": "✅ 分析完成", "error": "❌ 分析出错"}
    active_name = NODE_ID_TO_NAME.get(state.get("active_node"), "-") if state.get("active_node") else "-"
    st.info(
        "%s  |  股票: %s  |  活跃节点: %s  |  更新: %.0f" % (
            status_map.get(state.get("status", "idle"), "未知"),
            state.get("stock_symbol") or "-",
            active_name,
            state.get("last_update", 0),
        )
    )

    dag_html = build_dag_html(state)
    st.components.v1.html(dag_html, height=680, scrolling=False)

    st.markdown("---")
    _show_details(state)

    if auto_refresh and state.get("status") == "running":
        time.sleep(refresh_sec)
        st.rerun()


def _show_details(state):
    completed = state.get("completed_nodes", [])
    active = state.get("active_node")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("📊 状态", {"idle": "等待中", "running": "运行中", "completed": "已完成", "error": "出错"}.get(state.get("status"), "?"))
    c2.metric("🎯 当前节点", NODE_ID_TO_NAME.get(active, "-") if active else "-")
    c3.metric("✅ 已完成", "%d/12" % len(completed))
    debate_r = state.get("debate_round", {})
    risk_r = state.get("risk_round", {})
    parts = []
    if debate_r.get("active"):
        parts.append("辩论%s/%s" % (debate_r.get("current", 0), debate_r.get("max", 2)))
    if risk_r.get("active"):
        parts.append("风险%s/%s" % (risk_r.get("current", 0), risk_r.get("max", 2)))
    c4.metric("🔄 循环", " | ".join(parts) if parts else "无")
    st.caption("已完成: " + (" → ".join([NODE_ID_TO_NAME.get(n, n) for n in completed]) if completed else "（暂无）"))
    pct = min(len(completed) / 12, 1.0) if state.get("status") != "idle" else 0
    st.progress(pct, text="进度: %d/12 节点 (%d%%)" % (len(completed), int(pct * 100)))


if __name__ == "__main__":
    st.set_page_config(page_title="工作流监控", page_icon="🔍", layout="wide")
    render_workflow_monitor()
