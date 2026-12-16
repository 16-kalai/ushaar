"""Export everything the Android app must share with Python, from one source of truth.

    python -m pipelines.tools.export_app_resources --out android/app/src/main/assets

Writes:
  shield_resources.json  brands, link lists, limits, prompt template, taxonomy labels
  public_suffixes.txt    the public-suffix rules tldextract uses here (private section excluded)
  verdict.gbnf           the decoding grammar (shield.grammar)

Never edit these files by hand; the Kotlin golden tests fail if they drift.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import tldextract

from shield import link_features as lf
from shield.grammar import verdict_grammar
from shield.model_input import CHAT_PREFIX, CHAT_SUFFIX, MAX_LINKS, MAX_MSG_CHARS
from shield.taxonomy import load_taxonomy


def public_suffixes() -> List[str]:
    extractor = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)._get_tld_extractor()
    return sorted(extractor.tlds_excl_private)


def resources() -> Dict[str, Any]:
    tax = load_taxonomy()
    return {
        "version": 1,
        "max_msg_chars": MAX_MSG_CHARS,
        "max_links": MAX_LINKS,
        "chat_prefix": CHAT_PREFIX,
        "chat_suffix": CHAT_SUFFIX,
        "shorteners": sorted(lf.SHORTENERS),
        "odd_tlds": sorted(lf.ODD_TLDS),
        "free_hosting": list(lf.FREE_HOSTING),
        "trusted_registries": list(lf.TRUSTED_REGISTRIES),
        "confusables": {chr(k): v for k, v in lf._CONFUSABLES.items()},
        "digit_homoglyphs": {chr(k): v for k, v in lf._DIGIT_HOMOGLYPHS.items()},
        "brands": [
            {
                "name": b.name,
                "primary": b.primary,
                "domains": list(b.domains),
                "tokens": list(b.tokens),
                "labels": list(b.labels),
            }
            for b in lf._brands()
        ],
        "taxonomy": {
            "verdicts": tax.verdicts,
            "categories": {k: {"kind": c.kind, "desc": c.desc} for k, c in tax.categories.items()},
            "flags": tax.flags,
        },
    }


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.tools.export_app_resources")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "shield_resources.json").write_text(
        json.dumps(resources(), ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    suffixes = public_suffixes()
    (args.out / "public_suffixes.txt").write_text("\n".join(suffixes) + "\n", "utf-8")
    (args.out / "verdict.gbnf").write_text(verdict_grammar(), "utf-8")
    print(f"wrote resources ({len(suffixes)} public suffixes) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
