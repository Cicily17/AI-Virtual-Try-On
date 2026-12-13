"""本地办公交接，以平台结算文件为准。"""
import argparse
from . import store
from pathlib import Path

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", type=Path, help="已授权的 C01-V1 CSV 文件")
    args = parser.parse_args()
    if args.orders:
        store.ingest(args.orders)
    print(store.metrics())
    print(store.report())
