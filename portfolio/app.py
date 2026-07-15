"""
资产管理系统 — Flask Web 服务

提供：
- GET  /              - 前端页面
- GET  /api/portfolio - 持仓数据 JSON
- POST /api/refresh   - 从 OpenD 刷新数据
"""

import json
import logging
from pathlib import Path
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder="static", static_url_path="")
logger = logging.getLogger(__name__)

DATA_FILE = Path(__file__).parent / "data.json"


def load_data() -> dict:
    """加载持仓数据"""
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {"positions": [], "cash": {}, "meta": {}, "fx_rates": {}}


def save_data(data: dict):
    """保存持仓数据"""
    data["meta"]["last_updated"] = datetime.now().isoformat()
    DATA_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                         encoding="utf-8")


# ----- API Routes -----

@app.route("/")
def index():
    """前端入口"""
    return send_from_directory("static", "index.html")


@app.route("/api/portfolio")
def get_portfolio():
    """获取完整持仓数据"""
    data = load_data()

    # 计算汇总指标
    total_market_val = 0
    total_cost = 0
    total_pl = 0

    for pos in data.get("positions", []):
        mv = pos.get("market_val", 0)
        cost = pos.get("shares", 0) * pos.get("cost_price", 0)
        total_market_val += mv
        total_cost += cost
        total_pl += mv - cost

    return jsonify({
        **data,
        "summary": {
            "total_market_val": round(total_market_val, 2),
            "total_cost": round(total_cost, 2),
            "total_pl": round(total_pl, 2),
            "total_pl_ratio": round((total_pl / total_cost * 100) if total_cost else 0, 2),
            "position_count": len(data.get("positions", [])),
        }
    })


@app.route("/api/refresh", methods=["POST"])
def refresh_data():
    """从 OpenD 刷新数据"""
    try:
        from futu_client import FutuClient
        client = FutuClient()
        data = client.sync_to_json()
        client.close()
        return jsonify({"status": "ok", "message": "数据已刷新", "data": data})
    except Exception as e:
        logger.error(f"刷新失败: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/positions", methods=["PUT"])
def update_positions():
    """手动更新持仓（从截图 OCR 或其他来源）"""
    data = load_data()
    body = request.get_json()

    if "positions" in body:
        data["positions"] = body["positions"]
    if "cash" in body:
        data["cash"] = body["cash"]
    if "fx_rates" in body:
        data["fx_rates"] = body["fx_rates"]

    save_data(data)
    return jsonify({"status": "ok", "message": "持仓已更新"})


# ----- 入口 -----

def main():
    import sys
    logging.basicConfig(level=logging.INFO)

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"资产管理服务启动: http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=True)


if __name__ == "__main__":
    main()
