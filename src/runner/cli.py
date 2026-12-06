import argparse

from src.runner.orchestrator import BH3Runner
from src.runner.state import MODULE_ORDER


def main() -> None:
    """CLI entrypoint for running maa-bh3 pipelines directly."""
    parser = argparse.ArgumentParser(description="maa-bh3 CLI runner")
    parser.add_argument("--module", choices=MODULE_ORDER, help="Run a single module")
    parser.add_argument("--modules", nargs="+", choices=MODULE_ORDER, help="Run specific modules in order")
    parser.add_argument("--all", action="store_true", help="Run all modules")
    args = parser.parse_args()

    runner = BH3Runner()
    if args.module:
        ok = runner.sync_stats(manage_app=True) if args.module == "sync" else runner.run_module(args.module)
        raise SystemExit(0 if ok else 1)
    if args.modules:
        res = runner.run_all(args.modules)
        print("Results:", res)
    elif args.all:
        res = runner.run_all()
        print("Results:", res)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
