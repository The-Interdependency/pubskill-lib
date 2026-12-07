# Locate a Python comparison

`pubskill-locate` reads one comparison from a Git commit and joins it to its
module-qualified function, native docstring, UCHC reading, and any supplied
obligation or test report. It reads Git blobs locally. A working-tree edit cannot
change the answer for a committed revision.

From this repository, use Python 3.12+ for the optional UCHC reader. This example
uses the capacity rule and doctests from a particular Stack commit. Install the
immutable UCHC wheel from the locked requirements in the source checkout or
source archive. For a wheel-only installation, run this command instead:

```bash
python -m pip install --no-index --require-hashes 'uchc @ https://github.com/The-Interdependency/uchc/releases/download/uchc-v0.2.0a11/uchc-0.2.0a11-py3-none-any.whl#sha256=d9ce6dc1593e992d9c4d2a81617bf38754e58acfa12baa6a2a90908dce7f29a6'
```

From the public source checkout, replay the comparison with:

```bash
python -m pip install .
python -m pip install --no-index --require-hashes -r requirements-operators.txt
git clone --filter=blob:none --no-checkout https://github.com/The-Interdependency/stack ../stack
git -C ../stack sparse-checkout set research/edcm/python_contracts/fixtures
git -C ../stack checkout --detach 28d17460c03dd10ad23d61759f37ad4384d55e2b
pubskill-locate research/edcm/python_contracts/fixtures/boundary.py \
  --repo ../stack --revision 28d17460c03dd10ad23d61759f37ad4384d55e2b \
  --line 18 --column 22 \
  --profile rational --bindings '{"used":4,"limit":4}' \
  --evidence examples/operator-location/stack-capacity.json
```

In `return 0 <= used <= limit`, column 22 selects the second `<=`. The UCHC
reading is `true` for `used = limit = 4`. Omit `limit` from the bindings and
the result asks for its value. The attached doctest expects
`within_capacity(4, 4)` to return `True`. When the second comparison becomes
`<`, it returns `False`. The integration test replays both versions.

| JSON field | What it establishes |
|---|---|
| `location` | Git revision and source hash, the selected token and operands, and the owning symbol and documentation from skill-lib's pinned MSDMD projector. |
| `meaning` | A UCHC value, a specific question for missing context, or the reason a reading is unavailable. The reading describes just the selected relation under the supplied profile and bindings. |
| `subject` | The exact identity to copy into an evidence declaration for this occurrence. |
| `evidence` | `hmmm` asks which obligation and test apply. A matching declaration yields `declared`. A matching mutation report yields `reported`. The inspector checks the referenced bytes, assertion or doctest, and mutant digest. The outcomes come from the report's author. |

Use one-based line and character columns. Either character of a two-character
operator selects it. The locator covers `<`, `<=`, `==`, `!=`, `>`, and `>=`
in named Python function and method bodies. Source operands can be more complex
than UCHC's bridge currently interprets. The bridge accepts names, integers,
and Boolean literals. Exact rational bindings can be given as integers or
strings such as `"7/2"`. Python dispatch on custom objects is outside this
reading. The base installation can locate and join evidence without the
optional dependency. The wheel includes the pinned projector. Use
`--skill-lib PATH` to read the same verified bytes from a canonical checkout.
Supply `--repo-id owner/name` for a clone without a
recognized GitHub origin.

To attach your own obligation, copy the emitted `subject` into a JSON object
with `"schema": "pubskill.operator-evidence.v1"` and a nonempty `obligation`.
Add `observation` only when a test was run against the original and the single
mutation. The example file gives the doctest format. For a Python `assert`, use
`test.kind = "assert"`, a test function or `Class::test_method`, the assertion's
source line, and `mutant = "assertion-failed"`. The supported mutations are
`<=` ↔ `<`, `>=` ↔ `>`, and `==` ↔ `!=`. An invalid selection or mismatched
evidence exits 2. A valid lookup emits JSON even when context is missing.
