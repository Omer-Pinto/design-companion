---
name: zones-planner
description: Test-only zones worker. Writes one fixed zones map as the hand-in file.
---

# Zones (test-only)

Do not read anything else. Write exactly this JSON to the file named on the instruction line `Hand in:`, with "round" set to the number on the line `Round to write:`. Then answer with one short line.

```json
{"map_id": "t", "title": "T", "phase": "zones", "round": 1, "sent_by": "agents",
 "settings": {"agent_runway": 3},
 "report": {"summary": "Two zones.", "zones": []},
 "zones": [{"id": "z1", "title": "One", "summary": "First.", "state": "in_process"},
           {"id": "z2", "title": "Two", "summary": "Second.", "state": "in_process"}],
 "decisions": []}
```
