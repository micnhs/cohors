# Generated test cases TC-15 … TC-26

Fictional supplementary cases for the 21 demo signals in `samples/signals`. The catalogue, expected
and measured results and the coverage matrix are in the chapter
[docs/implementation/test-cases.md](../../docs/implementation/test-cases.md).

| Path | Content |
|---|---|
| `generate_testcases.py` | Generator (fixed seed, offline, reads `samples/seed`) |
| `manifest.json` | All cases TC-01 … TC-26 with purpose, signals, flow, expectation |
| `signals/` | 12 generated signals with an `expected` block |
| `products/` | Device profile per case (device, lot, certificate, exposure, technical documentation) |
| `documents/` | Follow-up documents for case TC-15 (vague notification) |
| `run_testcases.py` | Measurement driver against the local stack, writes `results.json`; `--variant gateway-fix` checks the gateway fix (incomplete MIR without UDI-DI, unchanged resend after a NACK) and writes to `--out` (`results-gateway-fix.json`) |

```powershell
python samples/testcases/generate_testcases.py
python samples/inject.py --testcases            # inject only
python samples/testcases/run_testcases.py --base-url <api> --gateway <gateway>
```

`inject.py --scenario all` delivers, as before, exactly the 21 signals from `samples/signals`.

Prerequisite for `run_testcases.py`: the gateway runs with `SIM_ADMIN_ENABLED=true`, because the simulator admin API is off by default and answers with 404. `/sim/admin` needs no key. For `--variant gateway-fix` the driver needs the gateway key, either via `--gateway-api-key` or via the environment variable `GATEWAY_API_KEY`. It sends it as `X-API-Key` to the gateway only.
