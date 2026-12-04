# Security verification

The regression engine evaluates a local declarative access policy against six fixed synthetic cases. The supported policy has a default decision and role, operation and ownership conditions. Approved evidence is data only. The regression suite cannot import or run a target application's tests.

| Regression | Before correction | After correction |
|---|---|---|
| Member reads own record | Pass | Pass |
| Member reads a different owner's record | **Fail** | Pass |
| Anonymous caller reads a record | Pass (denied) | Pass (denied) |
| Member requests administration | Pass (denied) | Pass (denied) |
| Administrator performs administration | Pass | Pass |
| Member requests an unknown operation | Pass (denied) | Pass (denied) |

The [original policy](../sentinel/samples/verification/before.json) gives members read access with any ownership. The [corrected policy](../sentinel/samples/verification/after.json) changes one condition to own. A separate deny-all test fails the two legitimate-access cases. A malformed policy yields partial coverage without a successful verification claim.

```powershell
python -m sentinel --mode verify --input sentinel/samples/verification/before.json --format text
python -m sentinel --mode verify --input sentinel/samples/verification/after.json --format text
```

A completed wire result means the verification ran. The individual checks and the CLI exit code carry the pass/fail outcome. The agent does not automatically close historical findings. Bind a verified release hash and evidence hash to a scoped ledger entry after the responsible owner validates the actual change.

For one machine-readable comparison, run `python -m sentinel --mode verify --input sentinel/samples/verification/comparison.json`. The observation identifies the two policy digests, corrected cases, new failures and remaining failures. Replacing the corrected revision with a deny-all policy produces two new failures for legitimate operations.

Integrity mode compares SHA-256 values to an explicit trusted `{relative_name: digest}` map. It records previous and current values, unchanged, changed or new status, and host-supplied expected changes. After a complete inventory it can identify approved baseline entries absent from the evidence set as `not_observed`. A partial enumeration cannot establish deletion. No restoration runs.
