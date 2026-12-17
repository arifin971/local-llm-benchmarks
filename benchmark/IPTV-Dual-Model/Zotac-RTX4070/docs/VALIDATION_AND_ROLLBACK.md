# Validation, package integrity and rollback

## Corrected package verifier

The v6.3 verifier checked the manifest rows it was given but did not reject
files that were absent from the manifest. The v6.3 package contained 189
files and 188 manifest rows, yet `PACKAGE OK` was still printed. v6.4 fixes
that:

* every sealed file must appear in `PACKAGE_SHA256.csv`;
* unlisted files fail;
* duplicate paths fail;
* absolute, drive-letter, `..` and other unsafe paths fail;
* product-manifest count must be 66 and model-manifest count must be 3;
* mutable `data\` runtime state (databases, logs, port files) is outside the
  seal and is ignored.

The package verifier now prints, for the sealed tree:

```
PACKAGE OK files=<count> product=66 models=3
```

## Regression suites

| Suite | Result |
|---|---|
| Parser / policy / core | 12/12 |
| v6.3 defect cases | 28/28 |
| Zero-byte captures must be `STREAM_DOWN` | 2/2 |
| Frame-count prompt, one and four frames | 8/8 |
| Private 60-case replay | 60/60 (`PASS=60 FAIL=0 SKIP=0`) |

The 60-case replay reads private recordings and is shipped but skipped unless
`IPTV_REPLAY` points at the corpus. The other suites generate their own
fixtures and need no private data.

## What was corrected in v6.4

1. **Package verifier** — rejects unlisted, duplicate and unsafe paths; counts
   are enforced.
2. **Missing suites** — `test_replay_tuning.py` and `test_zero_byte.py` are
   present. Zero-byte captures assert `STREAM_DOWN` instead of being skipped.
3. **Prompt bug** — the system prompt no longer hard-codes four frames. A
   one-frame request states one frame and forbids temporal motion/freeze
   claims.
4. **`FROZEN` parsing** — `FROZEN` is a declared class and is no longer
   coerced to `UNKNOWN`.
5. **Monitor** — the package uses the settings-driven Lane A monitor
   `BE781ED134F3446692F7AF51354687E34BFFC37D9277FFAA73CC38933EACE487`,
   a superset of v6.3 `81BBD870...`. The Lane A file, the v6.3 ZIP and the
   production tree were not overwritten.

## Monitor provenance

| Tree | SHA-256 | Status |
|---|---|---|
| v6.4 package / Lane A | `BE781ED134F3446692F7AF51354687E34BFFC37D9277FFAA73CC38933EACE487` | release candidate |
| v6.3 package | `81BBD870D2B45A320F21756520350F76359CF76CBCE2388B170BE6F042E6BB4A` | prior release / reference |
| Production `src\monitor.py` | `BE781ED1...` | not modified by this work |
| v6.2 rollback ZIP | `5453abd039329c79745684659a3021b9ea1e9b272975d372947869d1f606440a` | rollback baseline |
| v6.3 release ZIP | `9946a4dd15a3eeda0fb3b8f1fce12e01ad5076bb1338846ccfd4d7dcc413be2f` | sealed prior release |

## Package ZIP

The v6.4 package ZIP is sealed after all documentation and evidence are
finalized. Its SHA-256 is:

```
5dd3e452fa45e080eaaeeb276338f5a2993a369f7d37a837b2f169b9393414ab
```

The sidecar is `IPTV_Monitor_Vision_2B_v64_20261217.zip.sha256`. The package
manifest covers 66 product files; the package manifest covers every sealed
file and excludes only itself and mutable `data\` state.

## No deployment

No production deployment, no model switch and no Qwen4 restart occurred. The
production Qwen4 server on `127.0.0.1:8080` stayed loaded with model id
`qwen4-35b-a3b-gsq-rco-iq3_xxs`. A production change requires an explicit
`DEPLOY WINNER` instruction; this release does not contain one.

## Destination qualification

If the 8 GiB gate fails on the destination, do not deploy all three models.
Qualify the portable pair alone, on the destination host, with the
`Vision_Tests.bat` suites and a local health check. The pair-only qualification
on this host is not a substitute for the destination test, and this benchmark
does not claim three-model qualification.
