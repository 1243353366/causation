from __future__ import annotations
import hashlib, json
from .models import EvidenceItem

GENESIS = "0"*64

def _hash(payload: str, prev: str) -> str:
    return hashlib.sha256((prev + "\n" + payload).encode()).hexdigest()

class Vault:
    """Append-only, hash-chained evidence vault. Tampering breaks verify()."""
    def __init__(self): self.records: list[dict] = []
    def add(self, item: EvidenceItem) -> dict:
        payload = json.dumps(item.to_dict(), sort_keys=True, ensure_ascii=False)
        prev = self.records[-1]["hash"] if self.records else GENESIS
        rec = {"item": item.to_dict(), "prev_hash": prev, "hash": _hash(payload, prev)}
        self.records.append(rec); return rec
    def verify(self) -> bool:
        prev = GENESIS
        for rec in self.records:
            payload = json.dumps(rec["item"], sort_keys=True, ensure_ascii=False)
            if rec["prev_hash"] != prev or rec["hash"] != _hash(payload, prev): return False
            prev = rec["hash"]
        return True
    def save(self, path):
        with open(path,"w") as f:
            for r in self.records: f.write(json.dumps(r, ensure_ascii=False)+"\n")
    @classmethod
    def load(cls, path):
        v = cls()
        with open(path) as f:
            for line in f:
                if line.strip(): v.records.append(json.loads(line))
        return v
    def items(self): return [EvidenceItem.from_dict(r["item"]) for r in self.records]
