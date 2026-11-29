from __future__ import annotations
import argparse, json, sys
from .models import EvidenceItem
from .vault import Vault
from .report import write_report, build_report

def _load_items(path):
    data = json.load(open(path))
    rows = data["items"] if isinstance(data, dict) else data
    return [EvidenceItem.from_dict(r) for r in rows]

def _vault_from(path):
    v = Vault()
    for it in _load_items(path): v.add(it)
    return v

def main(argv=None):
    p = argparse.ArgumentParser(prog="causation", description="Evidence-symmetry forensics")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("ingest","analyze","demo"):
        sp = sub.add_parser(name); sp.add_argument("--input", required=True)
        sp.add_argument("--vault", default="vault.jsonl"); sp.add_argument("--out", default="report")
    pv = sub.add_parser("verify"); pv.add_argument("--vault", required=True)
    a = p.parse_args(argv)
    if a.cmd == "verify":
        v = Vault.load(a.vault); ok = v.verify()
        print(f"Vault chain intact: {ok}"); return 0 if ok else 1
    v = _vault_from(a.input)
    if a.cmd == "ingest": v.save(a.vault); print(f"Ingested {len(v.records)} items -> {a.vault}")
    else:
        if a.cmd == "demo": v.save("report/vault.jsonl") if False else None
        r = write_report(v, a.out); print(json.dumps(r, indent=2))
    return 0

if __name__ == "__main__": sys.exit(main())
