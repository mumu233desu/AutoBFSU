"""
AutoBFSU Release Manifest & Ed25519 Signing Utility.

Usage:
  1. Generate a one-time Ed25519 keypair:
       python scripts/sign_release.py keygen
     - Put the PRIVATE key into GitHub Repository Secrets as `RELEASE_SIGNING_KEY`
     - Put the PUBLIC key into `auto_bfsu/config.py` -> `Config.UPDATE_PUBLIC_KEY`

  2. Build & sign release-manifest.json (used automatically by GitHub Actions or locally):
       python scripts/sign_release.py build \
         --version v1.0.1 \
         --repo mumu233desu/AutoBFSU \
         --notes "修复若干问题" \
         --out-dir dist \
         dist/AutoBFSU-windows-x64.zip
"""

import argparse
import base64
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from auto_bfsu.utils.ed25519 import generate_keypair_b64, sign, verify, public_key_from_seed


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_keygen():
    priv_b64, pub_b64 = generate_keypair_b64()
    print("=" * 68)
    print("  AutoBFSU Ed25519 Release Signing Keypair Generated")
    print("=" * 68)
    print("\n[1] PRIVATE KEY (Keep SECRET! Save to GitHub Repo Secret: RELEASE_SIGNING_KEY):")
    print(f"    {priv_b64}")
    print("\n[2] PUBLIC KEY (Safe to commit! Paste into Config.UPDATE_PUBLIC_KEY):")
    print(f"    {pub_b64}\n")


def cmd_build(args):
    assets_info = {}
    for asset_arg in args.assets:
        p = Path(asset_arg)
        if not p.is_file():
            print(f"[sign_release] Warning: asset not found, skipping: {p}", file=sys.stderr)
            continue
        assets_info[p.name] = {
            "sha256": sha256_file(p),
            "size": p.stat().st_size,
        }

    if not assets_info:
        print("[sign_release] Error: no valid asset files provided.", file=sys.stderr)
        sys.exit(1)

    manifest = {
        "schema": 1,
        "repo": args.repo,
        "version": args.version.strip(),
        "published_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes": (args.notes or "").strip(),
        "assets": assets_info,
    }

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "release-manifest.json"
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    print(f"[sign_release] Wrote {manifest_path} ({len(manifest_bytes)} bytes)")

    priv_b64 = (os.environ.get(args.key_env, "") or "").strip()
    if not priv_b64:
        print(f"[sign_release] Warning: env var {args.key_env} is empty; skipping signature generation.")
        return

    seed = base64.b64decode(priv_b64, validate=True)
    sig_bytes = sign(seed, manifest_bytes)
    pub_bytes = public_key_from_seed(seed)
    assert verify(pub_bytes, manifest_bytes, sig_bytes), "Self-verification of Ed25519 signature failed!"

    sig_path = out_dir / "release-manifest.json.sig"
    sig_path.write_text(base64.b64encode(sig_bytes).decode("ascii") + "\n", encoding="utf-8")
    print(f"[sign_release] Wrote {sig_path} (Ed25519 signature verified OK)")


def main():
    parser = argparse.ArgumentParser(description="AutoBFSU Release Manifest & Ed25519 Signing Tool")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("keygen", help="Generate a new Ed25519 signing keypair")

    p_build = sub.add_parser("build", help="Generate and sign release-manifest.json")
    p_build.add_argument("--version", required=True, help="Release tag/version (e.g. v1.0.1)")
    p_build.add_argument("--repo", default="mumu233desu/AutoBFSU", help="GitHub repo (owner/name)")
    p_build.add_argument("--notes", default="", help="Release notes text")
    p_build.add_argument("--out-dir", default=".", help="Output directory for manifest and .sig")
    p_build.add_argument("--key-env", default="RELEASE_SIGNING_KEY", help="Env var holding base64 private seed")
    p_build.add_argument("assets", nargs="+", help="Release archive files to hash and include")

    args = parser.parse_args()
    if args.command == "keygen":
        cmd_keygen()
    elif args.command == "build":
        cmd_build(args)


if __name__ == "__main__":
    main()
