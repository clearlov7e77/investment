"""
富途 OpenD 客户端

通过 WSL2 → Windows TCP 中继连接富途 OpenD，拉取：
- 持仓列表
- 账户资产
- 实时报价

架构：Python(WSL2) → 127.0.0.1:11113 → WSL2转发 → 172.27.192.1:11112 → Windows中继 → OpenD

注意：API 下单受内地 IP 限制，行情和账户查询不受限制。
"""

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DATA_FILE = Path(__file__).parent / "data.json"

# OpenD 连接配置 (双重中继后的入口)
OPEND_HOST = "127.0.0.1"
OPEND_PORT = 11113


class FutuClient:
    """富途 OpenD 客户端封装"""

    def __init__(self, host: str = OPEND_HOST, port: int = OPEND_PORT):
        self.host = host
        self.port = port
        self._quote_ctx = None
        self._trade_ctx = None

    # ----- 行情查询 -----

    def get_quote_context(self):
        """获取行情连接（复用）"""
        if self._quote_ctx is None:
            import moomoo as ft
            self._quote_ctx = ft.OpenQuoteContext(host=self.host, port=self.port)
        return self._quote_ctx

    def get_trade_context(self, market: str = "HK"):
        """获取交易连接（复用）"""
        import moomoo as ft
        from moomoo import TrdMarket

        market_map = {"HK": TrdMarket.HK, "US": TrdMarket.US, "CN": TrdMarket.CN}
        ft_market = market_map.get(market, TrdMarket.HK)

        self._trade_ctx = ft.OpenSecTradeContext(
            host=self.host, port=self.port,
            filter_trdmarket=ft_market
        )
        return self._trade_ctx

    def fetch_positions(self) -> list[dict]:
        """拉取所有市场的持仓"""
        import moomoo as ft

        all_positions = []

        for market_label, trd_market in [("HK", ft.TrdMarket.HK),
                                          ("US", ft.TrdMarket.US),
                                          ("CN", ft.TrdMarket.CN)]:
            try:
                ctx = ft.OpenSecTradeContext(
                    host=self.host, port=self.port,
                    filter_trdmarket=trd_market
                )
                ret, data = ctx.position_list_query()
                if ret == ft.RET_OK and not data.empty:
                    for _, row in data.iterrows():
                        all_positions.append({
                            "code": row.get("code", ""),
                            "name": row.get("stock_name", ""),
                            "market": market_label,
                            "shares": int(row.get("qty", 0)),
                            "cost_price": float(row.get("cost_price", 0)),
                            "cost_price_currency": "HKD" if market_label == "HK" else (
                                "USD" if market_label == "US" else "CNY"
                            ),
                            "market_val": float(row.get("market_val", 0)),
                            "pl_ratio": float(row.get("pl_ratio", 0)),
                        })
                ctx.close()
            except Exception as e:
                logger.warning(f"拉取 {market_label} 持仓失败: {e}")

        return all_positions

    def fetch_account_assets(self) -> dict:
        """拉取账户资产概览"""
        import moomoo as ft

        result = {"HKD": 0, "USD": 0, "CNY": 0}

        try:
            ctx = ft.OpenSecTradeContext(
                host=self.host, port=self.port,
                filter_trdmarket=ft.TrdMarket.HK
            )
            ret, data = ctx.accinfo_query()
            if ret == ft.RET_OK and not data.empty:
                row = data.iloc[0]
                result["HKD"] = float(row.get("total_assets", 0))
                result["market_val"] = float(row.get("market_val", 0))
                result["cash"] = float(row.get("cash", 0))
                result["pl_ratio_total"] = float(row.get("pl_ratio_total", 0))
            ctx.close()
        except Exception as e:
            logger.warning(f"拉取账户资产失败: {e}")

        return result

    def fetch_realtime_quote(self, codes: list[str], market: str = "HK") -> dict:
        """拉取实时报价"""
        import moomoo as ft
        from moomoo import RET_OK

        result = {}
        try:
            ctx = self.get_quote_context()
            ret, data = ctx.get_stock_quote(codes)
            if ret == RET_OK and not data.empty:
                for _, row in data.iterrows():
                    result[row.get("code", "")] = {
                        "price": float(row.get("last_price", 0)),
                        "change": float(row.get("change_val", 0)),
                        "change_ratio": float(row.get("change_rate", 0)),
                        "volume": float(row.get("volume", 0)),
                        "turnover": float(row.get("turnover", 0)),
                    }
        except Exception as e:
            logger.warning(f"拉取实时报价失败: {e}")

        return result

    def sync_to_json(self) -> dict:
        """从 OpenD 拉取数据并更新 data.json"""
        positions = self.fetch_positions()
        assets = self.fetch_account_assets()

        # 读取现有 data.json
        if DATA_FILE.exists():
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        else:
            data = {"meta": {}, "cash": {}, "positions": [], "fx_rates": {}}

        # 更新持仓
        if positions:
            data["positions"] = positions

        # 更新现金
        if assets.get("cash"):
            data["cash"] = {
                "HKD": assets.get("cash", 0),
                "USD": 0,
                "CNY": 0,
            }

        # 添加资产概览
        data["account_summary"] = {
            "total_assets": assets.get("HKD", 0),
            "market_val": assets.get("market_val", 0),
            "cash": assets.get("cash", 0),
            "total_pl_ratio": assets.get("pl_ratio_total", 0),
        }

        data["meta"]["last_updated"] = __import__("datetime").datetime.now().isoformat()

        DATA_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        logger.info(f"持仓数据已同步到 {DATA_FILE}")
        return data

    def close(self):
        """关闭所有连接"""
        if self._quote_ctx:
            self._quote_ctx.close()
        if self._trade_ctx:
            self._trade_ctx.close()


# ----- 命令行入口 -----

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="富途 OpenD 客户端")
    parser.add_argument("action", choices=["positions", "assets", "quote", "sync"],
                       help="操作类型")
    parser.add_argument("--codes", nargs="+", default=[],
                       help="股票代码列表 (quote 操作使用)")
    parser.add_argument("--market", default="HK",
                       help="市场 (quote 操作使用)")

    args = parser.parse_args()
    client = FutuClient()

    try:
        if args.action == "positions":
            positions = client.fetch_positions()
            print(json.dumps(positions, indent=2, ensure_ascii=False))

        elif args.action == "assets":
            assets = client.fetch_account_assets()
            print(json.dumps(assets, indent=2, ensure_ascii=False))

        elif args.action == "quote":
            quotes = client.fetch_realtime_quote(args.codes, args.market)
            print(json.dumps(quotes, indent=2, ensure_ascii=False))

        elif args.action == "sync":
            data = client.sync_to_json()
            print(f"同步完成: {len(data.get('positions', []))} 个持仓")

    finally:
        client.close()
