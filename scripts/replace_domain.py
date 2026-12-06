#!/usr/bin/env python3
"""
Replace every meridian.example.com placeholder with your real domain.

Usage:
    python scripts/replace_domain.py --domain api.yourcompany.com

What it updates (dry-run first, then writes):
    infra/k8s/base/ingress.yaml
    infra/k8s/base/configmap.yaml
    infra/k8s/overlays/dev/kustomization.yaml
    infra/k8s/overlays/staging/kustomization.yaml   (if present)
    infra/k8s/overlays/prod/kustomization.yaml      (if present)
    infra/terraform/environments/dev.tfvars
    infra/terraform/environments/prod.tfvars
    infra/terraform/environments/staging.tfvars     (if present)
    README.md

It will NOT touch:
    - Any .py source files
    - Lock files
    - .git/ directory
    - This script itself

Always run with --dry-run first to preview changes.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDER_PROD = "api.meridian.example.com"
PLACEHOLDER_DEV = "api.dev.meridian.example.com"

TARGET_FILES = [
    "infra/k8s/base/ingress.yaml",
    "infra/k8s/base/configmap.yaml",
    "infra/k8s/overlays/dev/kustomization.yaml",
    "infra/k8s/overlays/staging/kustomization.yaml",
    "infra/k8s/overlays/prod/kustomization.yaml",
    "infra/terraform/environments/dev.tfvars",
    "infra/terraform/environments/prod.tfvars",
    "infra/terraform/environments/staging.tfvars",
    "README.md",
]


def derive_dev_domain(prod_domain: str) -> str:
    """api.acme.com  ->  api.dev.acme.com"""
    parts = prod_domain.split(".", 1)
    if len(parts) == 2:
        return f"{parts[0]}.dev.{parts[1]}"
    return f"dev.{prod_domain}"


def replace_in_file(path: Path, prod: str, dev: str, dry_run: bool) -> bool:
    if not path.exists():
        return False
    original = path.read_text(encoding="utf-8")
    updated = original.replace(PLACEHOLDER_PROD, prod).replace(PLACEHOLDER_DEV, dev)
    if updated == original:
        return False
    if dry_run:
        print(f"  [DRY RUN] would update: {path}")
        # Show diff summary
        old_lines = set(original.splitlines())
        new_lines = set(updated.splitlines())
        for line in sorted(new_lines - old_lines):
            print(f"    + {line.strip()}")
    else:
        path.write_text(updated, encoding="utf-8")
        print(f"  updated: {path}")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Replace domain placeholders")
    parser.add_argument(
        "--domain",
        required=True,
        help="Your production API domain, e.g. api.yourcompany.com",
    )
    parser.add_argument(
        "--dev-domain",
        default=None,
        help="Dev domain (default: api.dev.<your-domain>)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Preview changes without writing any files",
    )
    args = parser.parse_args()

    prod_domain = args.domain.strip().removeprefix("https://").removesuffix("/")
    dev_domain = args.dev_domain or derive_dev_domain(prod_domain)

    if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$", prod_domain):
        print(f"ERROR: '{prod_domain}' doesn't look like a valid domain.", file=sys.stderr)
        sys.exit(1)

    root = Path(__file__).resolve().parent.parent
    mode = "DRY RUN" if args.dry_run else "WRITING"

    print(f"\n{mode}: replacing placeholders")
    print(f"  {PLACEHOLDER_PROD!r}  ->  {prod_domain!r}")
    print(f"  {PLACEHOLDER_DEV!r}  ->  {dev_domain!r}\n")

    changed = 0
    for rel in TARGET_FILES:
        if replace_in_file(root / rel, prod_domain, dev_domain, args.dry_run):
            changed += 1

    print(f"\n{'Would update' if args.dry_run else 'Updated'} {changed} file(s).")

    if args.dry_run and changed:
        print("\nRe-run without --dry-run to apply.")
    elif not args.dry_run and changed:
        print("\nNext steps:")
        print("  git add -p   # review each change")
        print("  git commit -m 'chore: set real domain for deployment'")
        print("  git push origin main")


if __name__ == "__main__":
    main()
