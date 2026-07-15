"""
财务报告爬虫基类

定义统一接口：各市场爬虫需实现 download_reports() 方法，
将报告下载到 analysis/公司库/{市场}/{代码}/reports/ 目录。
"""

import os
import logging
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
COMPANY_DB = PROJECT_ROOT / "analysis" / "公司库"

MARKET_DIRS = {
    "hk": COMPANY_DB / "港股",
    "a": COMPANY_DB / "A股",
    "us": COMPANY_DB / "美股",
}


class BaseCrawler(ABC):
    """爬虫基类"""

    market: str = ""  # hk / a / us

    def get_company_dir(self, code: str) -> Path:
        """获取公司目录路径"""
        market_dir = MARKET_DIRS.get(self.market)
        if market_dir is None:
            raise ValueError(f"未知市场: {self.market}")
        return market_dir / code

    def ensure_report_dirs(self, code: str) -> dict:
        """确保公司的报告子目录存在，返回各子目录路径"""
        company_dir = self.get_company_dir(code)
        dirs = {
            "root": company_dir,
            "annual": company_dir / "reports" / "annual",
            "semi_annual": company_dir / "reports" / "semi-annual",
            "quarterly": company_dir / "reports" / "quarterly",
        }
        for d in dirs.values():
            d.mkdir(parents=True, exist_ok=True)
        return dirs

    @abstractmethod
    def download_reports(self, code: str, name: str = "", years: int = 10) -> dict:
        """
        下载指定公司近 N 年的财报

        Args:
            code: 股票代码
            name: 公司名称（可选）
            years: 下载年数，默认 10 年

        Returns:
            dict: {"annual": [...], "semi_annual": [...], "quarterly": [...]}
        """
        ...

    def init_company(self, code: str, name: str = "") -> Path:
        """初始化公司目录，从 _template 拷贝模板"""
        import shutil

        company_dir = self.get_company_dir(code)
        dirs = self.ensure_report_dirs(code)

        template_dir = COMPANY_DB / "_template"
        if template_dir.exists():
            for md_file in template_dir.glob("*.md"):
                dest = company_dir / md_file.name
                if not dest.exists():
                    content = md_file.read_text(encoding="utf-8")
                    content = content.replace("{公司名称}", name or code)
                    content = content.replace("{股票代码}", code)
                    dest.write_text(content, encoding="utf-8")
                    logger.info(f"创建模板: {dest}")

        return company_dir
