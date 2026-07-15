"""
分析模块 — 财务报告爬虫

支持三地市场：
- 港股：港交所披露易 (HKEX e-Disclosure)
- A股：东方财富 / akshare
- 美股：SEC EDGAR

使用方式：
    python -m analysis.crawler download --market hk --code 00700 --name 腾讯控股
    python -m analysis.crawler download --market a  --code 000858 --name 五粮液
    python -m analysis.crawler download --market us --code AAPL  --name Apple
"""

from .base import BaseCrawler
from .hkex import HkexCrawler
from .a_share import AShareCrawler
from .sec import SecCrawler

__all__ = ["BaseCrawler", "HkexCrawler", "AShareCrawler", "SecCrawler"]

MARKET_CRAWLERS = {
    "hk": HkexCrawler,
    "a": AShareCrawler,
    "us": SecCrawler,
}


def get_crawler(market: str) -> BaseCrawler:
    """根据市场代码返回对应的爬虫实例"""
    market = market.lower()
    if market not in MARKET_CRAWLERS:
        raise ValueError(f"不支持的市场: {market}，可选: {list(MARKET_CRAWLERS.keys())}")
    return MARKET_CRAWLERS[market]()
