"""
爬虫命令行入口

用法：
    python -m analysis.crawler download --market hk --code 00700 --name 腾讯控股
    python -m analysis.crawler download --market a  --code 000858 --name 五粮液
    python -m analysis.crawler download --market us --code AAPL  --name Apple
"""

import argparse
import logging
from . import get_crawler


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    parser = argparse.ArgumentParser(
        description="财务报告爬虫 - 下载港/A/美股财报"
    )
    sub = parser.add_subparsers(dest="cmd")

    # download 命令
    dl = sub.add_parser("download", help="下载财报")
    dl.add_argument("--market", required=True, choices=["hk", "a", "us"],
                    help="市场: hk=港股, a=A股, us=美股")
    dl.add_argument("--code", required=True, help="股票代码")
    dl.add_argument("--name", default="", help="公司名称")
    dl.add_argument("--years", type=int, default=10, help="下载年数 (默认10)")

    args = parser.parse_args()

    if args.cmd == "download":
        crawler = get_crawler(args.market)
        crawler.init_company(args.code, args.name)
        result = crawler.download_reports(args.code, args.name, args.years)
        print(f"\n下载完成:")
        for report_type, files in result.items():
            print(f"  {report_type}: {len(files)} 个文件")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
