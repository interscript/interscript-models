# interscript-ml contract — Specification (v1)

Normative. Key words MUST / MUST NOT / SHALL / SHOULD / MAY are to be
interpreted as described in RFC 2119. This file is the canonical text;
the [crystals' documentation site](https://www.secryst.org/spec.html)
renders the same content for users.

## Conformance

An implementation conforms to interscript-ml v1 when it:

- **C1** — MUST resolve model ids against a `models.yaml` index of
  `version: 1`, honoring `SECRYST_INDEX`.
- **C2** — MUST verify the whole-artifact sha256 before installation
  and re-verify every cache hit; a mismatch MUST fail loudly.
- **C3** — MUST verify every `.onnx` member against the manifest
  sha256 map on load; members not covered by the manifest MUST NOT
  load.
- **C4** — MUST implement the byte tokenizer exactly (§4); id
  sequences MUST NOT be treated as raw bytes.
- **C5** — MUST produce byte-identical outputs to the reference
  crystal on the shared golden sets.
- **C6** — SHOULD install artifacts atomically (temp file + rename).

## §1 The models.yaml index

    version: 1
    models:
      <id>:
        filename: string          # artifact file name
        url: string               # single-file channel (http(s):// or file://)
        sha256: string            # whole-artifact digest
        size: int
        precision: fp32 | fp16    # default fp32
        task: string
        parts:                    # OPTIONAL: split artifacts
          - url: string
            sha256: string        # per-part digest, verified as it lands
            size: int

The `parts` mechanism exists for artifacts exceeding GitHub's 2 GiB
per-asset cap: parts stream into one file in index order, each verified
on arrival; the assembled file is then checked against the entry-level
`sha256` exactly as a single-file model — the cache contract is
identical.

## §2 Resolution algorithm

1. Resolve `<id>` in `models.models`. Unknown ids MUST raise an error
   enumerating known ids.
2. If a cached copy exists at `<cache>/models/<id>/<filename>` whose
   whole-file sha256 matches, use it — cache hits are re-verified,
   never trusted blindly.
3. Otherwise download (single URL, or parts in order) to a temporary
   file in the target directory, verifying digests as data lands.
4. Verify the assembled artifact against the index sha256.
5. Atomically rename into place, then load.

## §3 IMF v1 model zips

A zip containing at minimum `metadata.yaml`, `encoder.onnx`, and
`decoder.onnx`. Zips MUST NOT rely on zip-level integrity; integrity
is the manifest's job.

    format: imf-v1
    tokenizer: bytes
    id: <model id>
    task: string
    decoder: plain | kv        # kv iff decoder-kv.onnx is present
    precision: fp32
    opset: 14
    sha256:                     # every .onnx member MUST be covered
      encoder.onnx: <hex>
      decoder.onnx: <hex>

Graph I/O dtype: every ONNX graph's inputs and outputs MUST be fp32.
Weight tensors MAY pack to any precision, but the runtime contract is
fp32 edges — fp16 graph I/O is nonconforming (interscript-ts #111:
fp16 edges surface as 0-byte feeds through the Node >= 24 N-API
binding; the repack tool is normalize_fp16_io.py). A conforming
runtime MUST reject fp16-IO artifacts with a named artifact-contract
error, not silently misfeed.

A conforming loader MUST reject: any other `format`, any `tokenizer`
other than `bytes`, missing required members, uncovered or mismatched
member digests, and any artifact whose graph inputs or outputs are not
fp32.

## §4 Byte tokenizer

| concept | rule |
|---|---|
| encoding a string | UTF-8 bytes `b` → ids `b + 3`, then one trailing `eos` |
| decoding ids | stop at `eos`; skip `pad`/`unk`; `(id − 3) mod 256` per byte; reassemble as UTF-8 |
| special ids | `pad = 0`, `eos = 1`, `unk = 2` |

Warning — the classic silent-garbage bug: ids are offset by 3 and carry
a trailing EOS. Feeding `text.bytes` directly, or forgetting the EOS,
produces plausible-but-wrong outputs that pass shape checks. Interop
tests MUST cover both encode and decode round-trips, including
multi-byte scripts.

## §5 Environment

| variable | meaning | default |
|---|---|---|
| `SECRYST_INDEX` | index URL or local path | `models.yaml` on this repo's main |
| `SECRYST_CACHE` | artifact cache directory | `~/.cache/secryst` |

## §6 Map-level model config keys

A map funcall whose argument names a model config — the `rababa`
funcall's `config:` kwarg — resolves its `<key>` in two steps:

1. A runtime-registered legacy config (`"200"`, the Rababa CBHG export)
   keeps its legacy meaning and artifact channel.
2. Otherwise, if `<key>` is shaped like an IMF model id — dash-separated,
   characters `[A-Za-z0-9._-]` — it resolves as a model id against the
   §1/§2 index on the verified channel (C1/C2): a re-verified cache hit,
   or a sha256-verified download into the cache. A bare URL is never a
   config key: `:` and `/` fail the shape gate.
3. Otherwise the runtime MUST raise its named unknown-config error
   without resolving the index.

The artifact kind selects the runtime: `metadata.yaml` `kind: plane`
runs the plane K-pass model (vocalize from scratch); any other artifact
runs the IMF v1 byte-level greedy decode (§4, single-row greedy — the
same run as the `infer <model-id>` channel).

Precision is carried by the model id (`-fp16`, `int8static`, …; the
index `precision:` field is informational): selecting a precision is
selecting the id.

## Conformance kits

- Golden parity kit (deterministic decode-loop fixture + reference
  goldens): [secryst-py/parity](https://github.com/secryst/secryst-py/tree/main/parity).
- Export gate (parity written into released artifacts): this repo's
  release pipeline (`src/imf/`, WO03).
