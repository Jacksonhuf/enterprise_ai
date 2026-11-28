"""Rebuild an explicit batch using the trusted application's configured A4 service."""

import argparse
import importlib
import json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("composition", help="Trusted module:factory returning the configured A4 service")
    parser.add_argument("asset_ids", nargs="+", help="A4 asset IDs from the authorized maintenance inventory")
    args = parser.parse_args()
    module, _, name = args.composition.partition(":")
    service = getattr(importlib.import_module(module), name)()
    print(json.dumps(service.rebuild_projection(tuple(args.asset_ids)), sort_keys=True))


if __name__ == "__main__":
    main()
