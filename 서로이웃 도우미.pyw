import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "skills" / "naver-mutual-neighbors" / "scripts"))

from neighbor_app import main

if __name__ == "__main__":
    main()
