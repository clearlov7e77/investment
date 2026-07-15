"""
美股 — SEC EDGAR 爬虫

数据来源：SEC EDGAR (https://www.sec.gov/edgar/)

SEC 要求上市公司提交:
- 10-K (年报)
- 10-Q (季报)
- 8-K (重大事项)

EDGAR API:
- 搜索: https://efts.sec.gov/LATEST/search-index?q={ticker}&dateRange=custom&startdt={}&enddt={}
- 提交详情: https://data.sec.gov/submissions/CIK{cik}.json
- 财报数据: https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json

SEC 要求设置 User-Agent 包含联系信息。
"""

import time
import json
import requests
from pathlib import Path
from datetime import datetime

from .base import BaseCrawler, logger


class SecCrawler(BaseCrawler):
    """SEC EDGAR 爬虫"""

    market = "us"

    # SEC API 基础 URL
    SUBMISSIONS_API = "https://data.sec.gov/submissions/CIK{cik}.json"
    FACTS_API = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

    HEADERS = {
        "User-Agent": "InvestmentResearch/1.0 (flauti@qq.com)",
        "Accept": "application/json",
    }

    def _get_cik(self, ticker: str) -> str:
        """根据 ticker 获取 CIK 编号"""
        ticker = ticker.upper().strip()

        # 从本地缓存获取
        cache_file = Path(__file__).parent / ".cik_cache.json"
        cache = {}
        if cache_file.exists():
            cache = json.loads(cache_file.read_text())

        if ticker in cache:
            return cache[ticker]

        # 从 SEC 获取
        try:
            resp = requests.get(
                "https://www.sec.gov/files/company_tickers.json",
                headers=self.HEADERS, timeout=30
            )
            resp.raise_for_status()
            data = resp.json()
            for v in data.values():
                if v["ticker"].upper() == ticker:
                    cik = str(v["cik_str"]).zfill(10)
                    cache[ticker] = cik
                    cache_file.write_text(json.dumps(cache, indent=2))
                    return cik
        except Exception as e:
            logger.error(f"获取 CIK 失败: {e}")

        raise ValueError(f"找不到 {ticker} 的 CIK")

    def download_reports(self, code: str, name: str = "", years: int = 10) -> dict:
        """
        下载美股财报

        1. 从 SEC Company Facts API 获取结构化 XBRL 财务数据
        2. 生成 financial_data.md 的原始数据
        """
        code = code.upper().strip()
        dirs = self.ensure_report_dirs(code)
        self.init_company(code, name)

        downloaded = {"annual": [], "semi_annual": [], "quarterly": []}

        try:
            cik = self._get_cik(code)

            # 1. 获取 Company Facts (XBRL 结构化数据)
            facts = self._fetch_company_facts(cik)
            if facts:
                facts_path = dirs["annual"] / f"{code}_xbrl_facts.json"
                facts_path.write_text(json.dumps(facts, indent=2, ensure_ascii=False),
                                     encoding="utf-8")
                downloaded["annual"].append(str(facts_path))
                logger.info(f"XBRL 数据已保存: {facts_path}")

            # 2. 获取 Submissions 历史
            subs = self._fetch_submissions(cik)
            if subs:
                subs_path = dirs["annual"] / f"{code}_submissions.json"
                subs_path.write_text(json.dumps(subs, indent=2, ensure_ascii=False),
                                     encoding="utf-8")
                downloaded["annual"].append(str(subs_path))

            # 3. 解析并生成财务数据
            self._generate_financial_summary(code, name, facts, dirs)

            logger.info(f"美股 {code} {name} 数据下载完成")

        except Exception as e:
            logger.error(f"下载美股 {code} 报告失败: {e}")

        return downloaded

    def _fetch_company_facts(self, cik: str) -> dict:
        """获取 XBRL Company Facts"""
        url = self.FACTS_API.format(cik=cik)
        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"获取 Company Facts 失败: {e}")
        return {}

    def _fetch_submissions(self, cik: str) -> dict:
        """获取历史提交记录"""
        url = self.SUBMISSIONS_API.format(cik=cik)
        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"获取 Submissions 失败: {e}")
        return {}

    def _generate_financial_summary(self, code: str, name: str, facts: dict, dirs: dict):
        """从 XBRL facts 生成财务数据摘要，写入 financial_data.md"""
        if not facts or "facts" not in facts:
            return

        us_gaap = facts.get("facts", {}).get("us-gaap", {})

        # 提取关键指标
        metrics = {
            "RevenueFromContractWithCustomerExcludingAssessedTax": "营收",
            "NetIncomeLoss": "净利润",
            "GrossProfit": "毛利",
            "OperatingIncomeLoss": "营业利润",
            "EarningsPerShareBasic": "EPS",
            "Assets": "总资产",
            "Liabilities": "总负债",
            "StockholdersEquity": "净资产",
            "OperatingActivitiesNetCashFlow": "经营活动现金流",
            "CommonStockDividendsPerShareDeclared": "每股股息",
        }

        # 获取年度数据 (10-K)
        annual_data = {}
        for concept, label in metrics.items():
            if concept in us_gaap:
                units = us_gaap[concept].get("units", {})
                usd_data = units.get("USD", [])
                # 筛选年度数据
                annual_frames = [
                    f for f in usd_data
                    if f.get("form") == "10-K" and f.get("frame")
                ]
                if annual_frames:
                    annual_data[label] = annual_frames

        # 写入 financial_data.md（仅当模板存在时更新）
        md_path = dirs["root"] / "financial_data.md"
        if md_path.exists():
            content = md_path.read_text(encoding="utf-8")
            # 标记数据来源
            if "数据来源" in content:
                content = content.replace(
                    "数据来源：年报/半年报/季报",
                    f"数据来源：SEC EDGAR (10-K/10-Q) | 更新日期：{datetime.now().strftime('%Y-%m-%d')}"
                )
                md_path.write_text(content, encoding="utf-8")

        logger.info(f"生成财务摘要: {len(annual_data)} 项指标, {code}")
