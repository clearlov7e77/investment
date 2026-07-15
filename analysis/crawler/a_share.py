"""
A股 — 财务报告爬虫

数据来源：东方财富 API（通过 akshare / 直接 HTTP 请求）

优先使用 akshare 库，它封装了东方财富的财报接口。
"""

import time
import requests
from pathlib import Path
from datetime import datetime

from .base import BaseCrawler, logger


class AShareCrawler(BaseCrawler):
    """A股报告爬虫（东方财富源）"""

    market = "a"

    # 东方财富财报 API
    FINANCIAL_API = "https://datacenter.eastmoney.com/securities/api/data/v1/get"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://data.eastmoney.com/",
    }

    def download_reports(self, code: str, name: str = "", years: int = 10) -> dict:
        """
        下载 A 股财报

        使用 akshare 拉取财务数据表（资产负债表、利润表、现金流量表），
        生成结构化的 financial_data.md。
        """
        dirs = self.ensure_report_dirs(code)
        self.init_company(code, name)

        downloaded = {"annual": [], "semi_annual": [], "quarterly": []}

        try:
            import akshare as ak

            current_year = datetime.now().year
            start_year = current_year - years

            # 1. 资产负债表
            balance = ak.stock_financial_balance_sheet_by_report_em(
                symbol=code
            )
            if balance is not None and not balance.empty:
                self._save_to_excel(balance, dirs["annual"] / f"{code}_balance_sheet.xlsx",
                                    code, name, "资产负债表")

            # 2. 利润表
            income = ak.stock_financial_profit_by_report_em(symbol=code)
            if income is not None and not income.empty:
                self._save_to_excel(income, dirs["annual"] / f"{code}_income_statement.xlsx",
                                    code, name, "利润表")

            # 3. 现金流量表
            cashflow = ak.stock_financial_cash_flow_by_report_em(symbol=code)
            if cashflow is not None and not cashflow.empty:
                self._save_to_excel(cashflow, dirs["annual"] / f"{code}_cash_flow.xlsx",
                                    code, name, "现金流量表")

            # 4. 主要财务指标
            indicators = ak.stock_financial_abstract_ths(symbol=code, indicator="按报告期")
            if indicators is not None and not indicators.empty:
                self._save_to_excel(indicators, dirs["annual"] / f"{code}_indicators.xlsx",
                                    code, name, "主要财务指标")

            downloaded["annual"].append(str(dirs["annual"]))
            logger.info(f"A股 {code} {name} 财务数据下载完成")

        except ImportError:
            logger.warning("akshare 未安装，使用东方财富 API 直接请求")
            downloaded = self._download_via_eastmoney(code, name, years, dirs)
        except Exception as e:
            logger.error(f"下载 A 股 {code} 报告失败: {e}")
            downloaded = self._download_via_eastmoney(code, name, years, dirs)

        return downloaded

    def _save_to_excel(self, df, path: Path, code: str, name: str, sheet_name: str):
        """保存 DataFrame 到 Excel"""
        try:
            df.to_excel(path, sheet_name=sheet_name, index=False)
            logger.info(f"保存: {path}")
        except Exception as e:
            # 回退到 CSV
            csv_path = path.with_suffix(".csv")
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"保存 CSV: {csv_path}")

    def _download_via_eastmoney(self, code: str, name: str, years: int, dirs: dict) -> dict:
        """备选方案：直接请求东方财富 API"""
        downloaded = {"annual": [], "semi_annual": [], "quarterly": []}

        # 确定市场前缀 (sh/sz)
        market_prefix = "0" if code.startswith(("6", "9")) else "1"
        full_code = f"{market_prefix}.{code}"

        # 获取利润表（示例）
        try:
            params = {
                "reportName": "RPT_LICO_FN_CPD",
                "columns": "ALL",
                "filter": f'(SECURITY_CODE="{code}")',
                "pageNumber": 1,
                "pageSize": 50,
                "sortTypes": -1,
                "sortColumns": "REPORT_DATE",
                "source": "WEB",
                "client": "WEB",
            }
            resp = requests.get(self.FINANCIAL_API, params=params,
                              headers=self.HEADERS, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            if data.get("success"):
                import pandas as pd
                records = data.get("result", {}).get("data", [])
                if records:
                    df = pd.DataFrame(records)
                    self._save_to_excel(df, dirs["annual"] / f"{code}_profit.xlsx",
                                      code, name, "利润表")
                    downloaded["annual"].append(str(dirs["annual"] / f"{code}_profit.xlsx"))
        except Exception as e:
            logger.error(f"东方财富 API 请求失败: {e}")

        return downloaded
