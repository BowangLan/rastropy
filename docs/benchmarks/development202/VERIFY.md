Run the standalone standard-library replay from the checkout with its locked uv runtime:

```sh
uv run --offline --locked --no-sync python -B -S docs/benchmarks/development202/verify.py \
  --packet docs/benchmarks/development202 \
  --outer-manifest-sha256 ac31e461beb024032654bfa657075a1cb1012e3bb3e4fa32da4b9ab3fe533576 \
  --output /fresh/path/development202-audit.json
```

The output file must be new. Keep verify.py, common.py, whole_cases.py and
measurements.py together. The verifier needs only those files and the packet;
it reads no original scientific environment or /tmp input. Its trusted archived
source helpers use standard-library code. verification.json records Root's
execution of this copied command, including both whole cases and every saved
42-call payload/statistic. The finite recorded equality is not an all-domain,
full-hidden-state theorem. Tool SHA-256 identities:

- verify.py: `f0edf87a2389f281c89e53ba1eb06cd34db299077d160099c9b206dca02b303f`
- common.py: `c432457577a33ebc9c95532ef91a69126c10aaa950a6866c812c50ab1b5e92ea`
- whole_cases.py: `4d224f408c99afb3ea020c785eacf5dce2fb164366cbb5c8075c21623be045b2`
- measurements.py: `5b9cfb03f6c931ca7e54031fedb0c9387e64bcd90daa6c5d16733bcff233f600`
