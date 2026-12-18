# A sync window that stalls the device cursor

I compared 8dbfe3b with [48242fb](https://github.com/teavamc/AgentTeams/commit/48242fba986411a107352f6abfc5cf471b583ecb). From the [replay setup](../README.md), run `bash evidence/replay.sh wire`.

[probe.py](probe.py) starts a raw consumer at token `old`. Each room supplies ten messages, each with 3,000 copies of one character. It records the actual encoded request body reaching the urllib double. It checks the Go handler and constant in both trees and enforces their 1,048,576 byte limit locally. On rejection the next poll sees the same window. The driver stops after success or five attempts.

| Input | Original bytes per poll | Patched bytes per poll | Original to patched unique IDs accepted |
|---|---:|---:|---:|
| Five rooms, 中 | 912,028 | 460,933 | 50 to 50 |
| Six rooms, 中 | 1,094,386 | 553,076 | 0 to 60 |
| Six rooms, a | 194,386 | 193,076 | 60 to 60 |
| Twelve rooms, 中 | 2,188,578 | 552,949 + 553,120 | 0 to 120 |

The sixth room pushes the ASCII-escaped body over the limit. All five baseline attempts start at the same token. The patched worker sends compact UTF-8 and splits oversized windows between rooms before transmission. The driver checks the conditional version on every write and requires all IDs before moving the cursor.

With one final HTTP 503 on the twelve-room case, the first 60 IDs are offered again on the second poll. All 120 unique IDs reach the fixture, which models deduplication by Matrix key. Five consecutive final failures leave 60 unique IDs stored and the token unchanged. The test for a lost response checks that the worker makes no immediate split after an ambiguous failure. A single room with twenty 18,000-character messages still cannot fit. The worker holds the cursor and issues zero oversized writes. These measurements do not establish exactly-once application delivery or exercise the Go store.

[Original data](base.jsonl) · [Patched data](head.jsonl) · [Suite changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)
