#!/usr/bin/env python3
"""Run tests/validate_pack.py's checks (incl. the "listing cost" line) on any copy of the plugin.

Usage: python tests/ab/listing_cost.py <plugin dir> [--quiet]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import validate_pack as vp  # noqa: E402

if __name__ == "__main__":
    vp.PLUGIN = os.path.abspath(sys.argv[1])
    vp.ROOT = os.path.dirname(os.path.dirname(vp.PLUGIN))  # rel() paths: <copy parent>/studio/...
    vp.check_manifests = lambda: None  # marketplace.json points at the repo copy
    sys.argv = [sys.argv[0]] + sys.argv[2:]
    sys.exit(vp.main())
