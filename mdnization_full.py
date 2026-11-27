"""整份 PDF 转 Markdown，并保存配套图片；使用标准接口。"""

import argparse
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from mineru import MinerU

ROOT = Path(__file__).resolve().parent


def show_waiting(stop):
    started = time.monotonic()
    while not stop.wait(10):
        print(f"正在等待整份文档解析，已用时 {time.monotonic() - started:.0f} 秒", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="待解析 PDF 路径（会上传到 MinerU 服务）")
    parser.add_argument("--output", type=Path, help="输出 Markdown 路径")
    parser.add_argument("--mode", choices=["precision", "flash"], default="precision")
    parser.add_argument("--timeout", type=int, default=1200, help="解析轮询超时秒数，不包含所有网络等待")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    if args.mode == "flash":
        parser.error("当前 SDK 的轻量接口不提供配套图片，请使用 --mode precision 保存图片")
    if not args.source.is_file():
        parser.error(f"文件不存在：{args.source}")
    if args.mode == "precision" and not os.getenv("MINERU_TOKEN"):
        parser.error("标准接口需要在项目 .env 中配置 MINERU_TOKEN")

    output = args.output or ROOT / "output/reports_md2" / f"{args.source.stem}_完整.md"
    if output.resolve() == args.source.resolve():
        parser.error("输出路径不能与源文件相同")
    print(f"整份上传：{args.source.name}（{args.source.stat().st_size / 1_000_000:.2f} MB）", flush=True)
    print(f"接口：{args.mode}；输出：{output}", flush=True)
    stop = threading.Event()
    progress = threading.Thread(target=show_waiting, args=(stop,), daemon=True)
    progress.start()
    try:
        with MinerU(token=os.getenv("MINERU_TOKEN")) as client:
            result = client.extract(
                str(args.source.resolve()), language="ch", timeout=args.timeout,
            )
        if result.state != "done":
            raise ValueError(f"解析失败：{result.state}，{result.error}")
        result.save_markdown(str(output), with_images=True)
        print(f"已保存完整 Markdown：{output}", flush=True)
        print(f"已保存 {len(result.images)} 张图片：{output.parent / 'images'}", flush=True)
    except Exception as exc:
        print(f"转换失败：{type(exc).__name__}: {exc}", flush=True)
        raise
    finally:
        stop.set()
        progress.join()


if __name__ == "__main__":
    main()
