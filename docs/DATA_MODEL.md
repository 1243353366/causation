# Data model

```json
{
  "case": "my-case",
  "items": [{
    "id": "e01", "source_id": "account_or_witness",
    "timestamp": "2026-01-01T09:00:00+00:00",
    "text": "...", "stance": "supporting|contradicting|neutral|unknown",
    "kind": "fact|interpretation|claim",
    "provenance": "where this came from / archive link",
    "uncertainty": "what is not known about this item"
  }]
}
```
