"""
港股 — 港交所披露易 (HKEX e-Disclosure) 爬虫

数据来源：https://www1.hkexnews.hk/
通过港交所披露易 API 搜索和下载上市公司公告（年报、半年报、季报）。

API 说明：
- 搜索端点: https://www1.hkexnews.hk/ncms/json/eds/list.json
- 支持按股票代码、文件类型、日期范围筛选
"""

import re
import time
import requests
from pathlib import Path
from datetime import datetime, timedelta

from .base import BaseCrawler, logger


class HkexCrawler(BaseCrawler):
    """港交所披露易爬虫"""

    market = "hk"
    BASE_URL = "https://www1.hkexnews.hk/ncms/json/eds/list.json"
    SEARCH_URL = "https://www1.hkexnews.hk/ncms/json/eds/search.json"

    # 港交所文件类型分类
    REPORT_TYPES = {
        "annual": "ANNUAL_REPORT",      # 年报
        "semi_annual": "INTERIM_REPORT", # 半年报
        "quarterly": "QUARTERLY_REPORT", # 季报
    }

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www1.hkexnews.hk/",
    }

    def _pad_code(self, code: str) -> str:
        """补齐港股代码至 5 位，如 700 -> 00700"""
        return code.zfill(5)

    def download_reports(self, code: str, name: str = "", years: int = 10) -> dict:
        """
        从港交所下载港股财报

        策略：搜索该股票代码的"年报/中期报告/季度报告"类型文件，按年份筛选下载
        """
        padded_code = self._pad_code(code)
        dirs = self.ensure_report_dirs(code)
        self.init_company(code, name)

        downloaded = {"annual": [], "semi_annual": [], "quarterly": []}
        current_year = datetime.now().year

        try:
            # 搜索财报文件
            results = self._search_filings(padded_code, years, current_year)

            for item in results:
                report_type = self._classify_report(item)
                if report_type is None:
                    continue

                dest_dir = dirs["annual"]
                if report_type == "semi_annual":
                    dest_dir = dirs["semi_annual"]
                elif report_type == "quarterly":
                    dest_dir = dirs["quarterly"]

                filename = self._build_filename(item, code)
                filepath = dest_dir / filename

                if filepath.exists():
                    logger.info(f"已存在，跳过: {filename}")
                    downloaded[report_type].append(str(filepath))
                    continue

                if self._download_file(item, filepath):
                    downloaded[report_type].append(str(filepath))
                    logger.info(f"下载成功: {filename}")

                time.sleep(0.5)  # 礼貌延迟

        except Exception as e:
            logger.error(f"下载港股 {code} 报告失败: {e}")

        return downloaded

    def _search_filings(self, padded_code: str, years: int, current_year: int) -> list:
        """搜索港交所披露文件"""
        all_results = []

        for y in range(current_year - years, current_year + 1):
            params = {
                "lang": "ZH",
                "stockId": padded_code,
                "from": f"{y}-01-01",
                "to": f"{y}-12-31",
                "category": 0,  # 所有类别
                "market": "SEHK",
                "t": int(time.time() * 1000),
            }
            try:
                resp = requests.get(self.BASE_URL, params=params, headers=self.HEADERS, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                # 实际 JSON 结构可能因 API 变化而不同，此处做兼容处理
                results = data if isinstance(data, list) else data.get("list", [])
                all_results.extend(results)
            except Exception as e:
                logger.warning(f"搜索 {y} 年失败: {e}")

        return all_results

    def _classify_report(self, item: dict) -> str | None:
        """根据标题判断报告类型：annual / semi_annual / quarterly"""
        title = item.get("title", "").upper()
        file_type = item.get("fileType", "")

        # 年报关键词
        if any(kw in title for kw in ["年報", "年报", "ANNUAL REPORT", "年度報告"]):
            return "annual"
        # 半年报/中期报告
        if any(kw in title for kw in ["中期報告", "中期报告", "INTERIM REPORT", "半年報", "半年报"]):
            return "semi_annual"
        # 季报
        if any(kw in title for kw in ["季度報告", "季度报告", "QUARTERLY REPORT", "第一季", "第三季"]):
            return "quarterly"

        return None

    def _build_filename(self, item: dict, code: str) -> str:
        """构建文件名"""
        title = item.get("title", "unknown")
        date_str = item.get("date", "").replace("-", "")
        # 清理文件名中的非法字符
        safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)
        return f"{code}_{date_str}_{safe_title}.pdf"

    def _download_file(self, item: dict, filepath: Path) -> bool:
        """下载单个文件"""
        url = item.get("url") or item.get("fileLink") or item.get("link")
        if not url:
            return False

        if not url.startswith("http"):
            url = f"https://www1.hkexnews.hk{url}"

        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=120, stream=True)
            resp.raise_for_status()
            with open(filepath, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)
            return True
        except Exception as e:
            logger.error(f"下载失败 {url}: {e}")
            return False
