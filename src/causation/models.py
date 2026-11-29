from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum

class Stance(str, Enum):
    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    NEUTRAL = "neutral"
    UNKNOWN = "unknown"

class Kind(str, Enum):
    FACT = "fact"                # verifiable record
    INTERPRETATION = "interpretation"  # someone's reading of a fact
    CLAIM = "claim"

@dataclass
class EvidenceItem:
    id: str
    source_id: str               # account / witness / outlet
    timestamp: str               # ISO-8601
    text: str
    stance: Stance = Stance.UNKNOWN
    kind: Kind = Kind.CLAIM
    provenance: str = ""         # URL, archive, original file, etc.
    uncertainty: str = ""        # what is unknown about this item
    def to_dict(self): 
        d = asdict(self); d["stance"]=self.stance.value; d["kind"]=self.kind.value; return d
    @classmethod
    def from_dict(cls, d):
        return cls(id=d["id"], source_id=d["source_id"], timestamp=d["timestamp"], text=d["text"],
                   stance=Stance(d.get("stance","unknown")), kind=Kind(d.get("kind","claim")),
                   provenance=d.get("provenance",""), uncertainty=d.get("uncertainty",""))
