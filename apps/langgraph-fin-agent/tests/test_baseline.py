"""Source characterization executable before installing the legacy runtime."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "langgraph_fin_agent"


def test_original_tool_surface():
    tree = ast.parse((ROOT / "tools.py").read_text())
    names = {
        n.name
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert {
        "get_stock_price",
        "get_company_profile",
        "get_financial_ratios",
        "get_key_metrics",
        "get_market_cap",
        "get_stock_screener",
        "generate_single_line_item_query",
        "read_webpage",
    } <= names


def test_worker_return_and_finish_edges():
    tree = ast.parse((ROOT / "graph.py").read_text())
    edges = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "add_edge":
                edges.append(tuple(ast.unparse(a) for a in node.args))
    for worker in ("Financial_Data_Agent", "Web_Research_Agent"):
        assert (repr(worker), repr("Supervisor_Agent")) in edges
    assert '"FINISH": "Output_Summarizing_Agent"' in (ROOT / "graph.py").read_text()
