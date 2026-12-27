"""Absolute-path entry point for MCP clients, independent of their working directory."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from job_studio.mcp_server import main

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--read-only", action="store_true")
    main(read_only=parser.parse_args().read_only)
