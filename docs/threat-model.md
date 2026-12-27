# Trust and abuse boundaries

Use this project in an isolated synthetic demo. Anyone with demo access can obtain the reader key and generate synthetic scores. This is intentional. Bind to loopback for local development. Protect the writer credential and the database. Never place a writer or signing secret in a browser bundle. A reviewer label is a simulation of separation of duties. A real release requires authenticated human identities, separate service roles and independent authorization.

| Risk | Implemented control | Residual limitation |
|---|---|---|
| Arbitrary model upload | Registration resolves an existing local signed training record. Numeric JSON only. HMAC-SHA256 authenticates the manifest, then SHA-256 validates artifact bytes before parsing. | The training and serving processes share the signing secret. A compromised host can sign a replacement. Keys are generated locally, with no external key custody. |
| Audit editing | PostgreSQL blocks updates, deletes and truncation on immutable tables. Transaction-scoped advisory locks serialize the hash chain. | A database owner can disable triggers or rewrite a chain. An external checkpoint would be needed to detect a rewritten history or lost suffix. |
| Input misuse | Closed typed fields, rejected extra columns, normalized unknown strings, batch maximum of 100 and proxy request limits. | There is no guarantee that a number was invented. Only submit synthetic values. Writer labels and reasons must also be synthetic. |
| Double submissions | Per-key transaction lock, payload digest and saved batch response. Changed payloads return 409. | Keys have one shared demo namespace and no expiration. |
| Model change | Offline and paired gates, distinct trainer and release labels, signed manifest, active-version uniqueness, separate rehearsal schema. | A release is not an authorization to use a model outside the synthetic environment. No online learning. |

Before hosting, isolate the database, use TLS, limit request rates and storage, protect operational endpoints, rotate keys, budget monitoring retention, back up the credential and artifact volume with the database, and rehearse restore. The demo has no general identity system, managed secret store, tenant isolation or production SLA.
