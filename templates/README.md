# Org skill templates

Org-only skills ship here as templates, never as installed skills. A template
is not usable until `python -m pubskill_lib.fill` writes a consumer copy from it.

Use `visitor-intro` to generate a visitor guide that starts from the landing
repository's README and uses your own organization overview and project map.
The three inputs are `org_name`, `org_overview`, and `repo_map`. Both document
references may be URLs or paths relative to the landing repository. The
template's [example config](visitor-intro/example.config.json) shows the format.

`visitor-intro` is a byte-identical export of the portable template approved in
[the source record](../SOURCE.md#visitor-intro-template). The organization-specific
upstream skill remains in canon. `example-skill/` is synthetic.

## Layout

```text
templates/
  TEMPLATES.lock.json        template_sha256 and example_output_sha256 per template
  leak-denylist.json         org-specific terms no template may contain
  <name>/
    template.json            field schema
    example.config.json      obviously fake values (ExampleOrg)
    files/**/*.tmpl          template files; output drops the .tmpl suffix
```

Template files end in `.tmpl` so no loader mistakes them for a `SKILL.md`.

`load_template` (and so `--verify` and every fill) also checks the rendered
path tree before anything is written. It rejects a file named exactly `.tmpl`
(empty output name), any file that would render to the reserved provenance file
`FILLED_FROM.json` or under a `FILLED_FROM.json/` directory, and any rendered
file whose path is also a parent directory of another rendered file (for
example `docs.tmpl` next to `docs/README.md.tmpl`). A `template.json` that is
not valid UTF-8 JSON, or is not a JSON object, is reported against its template.

## Field schema

`template.json` declares `schema: "pubskill-lib.template"`, `version: 1`,
`name` (the directory name), and `fields`. Each field has a `description` and
`required: true|false`. An optional field must declare a non-empty, single-line
`default` without placeholder syntax. That default is written, reviewed text, not
a guess. A required field has no default. When several templates declare the same
field, their `required` and `default` must agree; `all` and `--verify` reject a
conflict.

## Placeholders

The only placeholder form is `{{pubskill:field_name}}`, where `field_name` is
lowercase `[a-z][a-z0-9_]*`. Any other text starting with `{{pubskill` is a
malformed placeholder and an error. There is no escape syntax, so a template
cannot contain that literal text. The generator also fails on:

- a placeholder whose field is not declared
- a declared field that no template file uses
- a config key that no selected template declares
- a missing or empty required field, or any field that is empty, not a string,
  multi-line, or contains placeholder syntax

All problems are listed together. Messages name fields and paths, never values.

## Generator

```bash
python -m pubskill_lib.fill NAME|all --config FILE --out DIR [--check] [--force] [--templates DIR]
python -m pubskill_lib.fill --verify [--templates DIR]
```

Exit codes: `0` ok, `1` drift (`--check`) or failed `--verify`, `2` refusal or
usage error. Output goes to `DIR/NAME/` along with `FILLED_FROM.json`, which
records the template name and `template_sha256`. A byte-identical canonical
export also records its upstream repository, commit and path. Changed external
templates retain their own content digest. Identical existing output is a
no-op. Different existing output is refused unless `--force` is passed. Every
target is checked before anything is written, including under `--force`.
Symlinked or non-directory targets and paths that escape `--out` are always
refused. `--force` only waives the content-difference refusal.

The wheel includes the locked public catalog as package data. A source checkout
uses this same `templates/` tree. Either installation can verify and fill from
any working directory. Pass `--templates DIR` to use a separately managed catalog.

## CI integrity (`--verify`)

`--verify` runs in CI and in `tests/test_fill.py`. It checks that:

1. every template directory is valid and listed in `TEMPLATES.lock.json`;
   every directory under `templates/` is treated as a template, so one that
   lacks `template.json` (or is a symlink) fails instead of being skipped
2. `template_sha256` matches the template's bytes (template.json, example config, files)
3. rendering `example.config.json` matches `example_output_sha256`
4. the leak gate passes

After an intentional template change, run `--verify` and copy the computed
hashes it prints into the lock file in the same commit.

## General skills published as templates

`vm-mcp`, `skill-build`, `skill-usage` and `domain-claims` are general skills whose
organization names are generator fields. Their source files and both hashes are
recorded in [`docs/derived-copies.json`](../docs/derived-copies.json). Each
template's `example.config.json` shows the fields it needs.

```bash
python -m pubskill_lib.fill skill-build --config my-org.toml --out .agents/skills
```

## Leak gate

`leak-denylist.json` lists org-specific terms. The gate scans every file in a
template directory, including `template.json` and the example config.
Matching is case-insensitive.

- `token`: the term must not be preceded or followed by a letter or digit. This
  is used for short names, so `skill-lib` does not match `pubskill-lib`, and
  `a0` does not match inside a hex digest such as `3a0f`.
- `substring`: the term matches anywhere. This is used only where it is distinctive,
  such as `interdependency`, `hovel`, `ucns`, and `edcm`.

Left out on purpose because they would cause false positives: org repos with common
names (`stack`, `faces`, `.github`) and upstream forks (`openbao`, `infisical`,
`termux-*`). A template can still name those tools generically. hmmm: the list
is a first pass from the org's repository names and known handles. Extend it
when a template is reviewed.
