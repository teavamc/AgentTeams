# Keep the delivered report and result.md consistent

[Run instructions](../README.md) · [Driver](probe.py) · [Base trace](base.jsonl) · [Patched trace](head.jsonl) · [Test changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh reports` to compare `8dbfe3b` with `1f17037`. The suite covers `plugins/tests/teamharness/mcp`.

Each case starts with a fresh project, one accepted leaf and a real file in a temporary workspace. The driver invokes `projectflow.complete_project` with Report A, records the requester message and returns a simulated Matrix receipt. Only then does it change the retry input or remove the local file. The legacy case removes the digest from the metadata before the retry.

| Retry after A | Accepted on base / patch | File on base / patch | Retry sync calls on base / patch |
|---|---|---|---|
| A with surrounding whitespace | 1 / 1 | A / A | 2 / 2 |
| B | 1 / 0 | B / A | 2 / 0 |
| Missing file, A | 1 / 1 | A / A | 2 / 2 |
| Missing file, B | 1 / 0 | B / absent | 2 / 0 |
| Legacy metadata, B | 1 / 0 | B / A | 2 / 0 |
| B ten times on the same project | 10 / 0 | B / A | 20 / 0 |

Every case sends exactly one requester message containing A across the original call and all retries. On base the receipt masks a changed file. On the patch every rejected retry preserves the metadata byte for byte. A matching retry can rebuild the file from metadata and the supplied text. Legacy records need the original file to verify explicit text.

The driver uses the real tool and filesystem with simulated shared storage and Matrix. Sync counts measure calls to the project sync boundary. Concurrent first completions and distributed storage races are outside this test.
