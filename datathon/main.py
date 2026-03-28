"""
End-to-end pipeline: generate synthetic data → train → predict.

Usage:
    python main.py
"""

import pathlib
import subprocess
import sys


def run(cmd: list[str]):
    print(f"\n>>> {' '.join(cmd)}")
    result = subprocess.run(cmd, check=True)
    return result


def main():
    root = pathlib.Path(__file__).parent

    # 1. Generate synthetic data (replace with real data loading in competition)
    data_path = root / "data" / "call_center.csv"
    if not data_path.exists():
        print("Generating synthetic data...")
        run([sys.executable, str(root / "data" / "generate_synthetic_data.py")])

    # 2. Train models
    run([sys.executable, str(root / "train.py"), "--data", str(data_path)])

    # 3. Generate August predictions
    run([sys.executable, str(root / "predict.py"),
         "--data",   str(data_path),
         "--output", str(root / "submission.csv")])

    print("\n=== Pipeline complete.  See submission.csv ===")


if __name__ == "__main__":
    main()
