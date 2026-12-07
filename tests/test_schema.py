import unittest

from pubskill_lib import schema


class SchemaTests(unittest.TestCase):
    def test_new_document_shape(self):
        document = schema.new_document("abc", "fixture")
        self.assertEqual(document["schema_version"], 1)
        self.assertEqual(document["tool"], "pubskill-lib")
        self.assertEqual(document["source_pin"], "abc")
        self.assertEqual(document["target"]["path"], "fixture")
        self.assertEqual(document["findings"], [])
        schema.validate_document(document)

    def test_validate_accepts_valid_finding(self):
        document = schema.new_document("abc", "fixture")
        document["findings"].append(
            {
                "id": "F001",
                "surface": "docs",
                "claim": "README links to missing file",
                "evidence": "README.md:4",
                "class": "defect",
                "owner": "repository",
                "verified": False,
            }
        )
        schema.validate_document(document)

    def test_validate_rejects_unknown_class(self):
        document = schema.new_document("abc", "fixture")
        document["findings"].append(
            {
                "id": "F001",
                "surface": "docs",
                "claim": "x",
                "evidence": "y",
                "class": "bogus",
                "owner": "repository",
                "verified": False,
            }
        )
        with self.assertRaises(ValueError):
            schema.validate_document(document)

    def test_validate_rejects_unknown_surface(self):
        document = schema.new_document("abc", "fixture")
        document["findings"].append(
            {
                "id": "F001",
                "surface": "kitchen",
                "claim": "x",
                "evidence": "y",
                "class": "defect",
                "owner": "repository",
                "verified": False,
            }
        )
        with self.assertRaises(ValueError):
            schema.validate_document(document)

    def test_validate_defaults_missing_verified_to_false(self):
        document = schema.new_document("abc", "fixture")
        document["findings"].append(
            {
                "id": "F001",
                "surface": "docs",
                "claim": "x",
                "evidence": "y",
                "class": "defect",
                "owner": "repository",
            }
        )
        schema.validate_document(document)
        self.assertIs(document["findings"][0].get("verified", False), False)

    def test_validate_rejects_non_boolean_verified(self):
        document = schema.new_document("abc", "fixture")
        document["findings"].append(
            {
                "id": "F001",
                "surface": "docs",
                "claim": "x",
                "evidence": "y",
                "class": "defect",
                "owner": "repository",
                "verified": "yes",
            }
        )
        with self.assertRaises(ValueError):
            schema.validate_document(document)

    def test_script_inspections_known_zero_unknown_and_legacy(self):
        document = schema.new_document("abc", "fixture")
        for field, source in (("python_scripts", "pyproject.toml"), ("package_scripts", "package.json")):
            self.assertNotIn(field, schema.validate_document(document))
            for manifest, status, entries in (
                ("absent", "not_applicable", None),
                ("unreadable", "unresolved", None),
                ("invalid", "unresolved", None),
                ("parsed", "unresolved", None),
                ("parsed", "inspected", {}),
            ):
                with self.subTest(field=field, manifest=manifest, status=status):
                    record = dict(source=source, manifest=manifest, status=status, entries=entries)
                    if status == "unresolved":
                        record["reason"] = "declarations unavailable"
                    document[field] = record
                    self.assertIs(schema.validate_document(document)[field], record)

    def test_python_scripts_preserves_individual_outcomes(self):
        entries = {
            "good": dict(target="demo:main", status="function_declared", source="src/demo.py"),
            "broken": dict(target="demo:gone", status="attribute_absent", source="src/demo.py"),
            "missing": dict(target="gone:main", status="module_source_absent"),
            "alias": dict(target="demo:alias", status="unresolved", reason="imported name"),
            "": dict(target=None, status="invalid_target"),
        }
        document = schema.new_document("abc", "fixture")
        document["python_scripts"] = dict(source="pyproject.toml", manifest="parsed", status="inspected", entries=entries)
        self.assertEqual(schema.validate_document(document)["python_scripts"]["entries"], entries)

    def test_python_scripts_rejects_impossible_coverage(self):
        document = schema.new_document("abc", "fixture")
        parsed = dict(source="pyproject.toml", manifest="parsed", status="inspected")
        for record in (
            None,
            parsed,
            dict(parsed, entries=None),
            dict(parsed, entries=[], source="other.toml"),
            dict(parsed, entries={}, manifest="absent"),
            dict(parsed, entries={}, manifest="invalid"),
            dict(parsed, entries=None, manifest="invalid", status="unresolved"),
            dict(parsed, entries={}, status="unresolved", reason="dynamic metadata"),
        ):
            with self.subTest(record=record), self.assertRaises(ValueError):
                document["python_scripts"] = record
                schema.validate_document(document)

    def test_python_scripts_rejects_unsubstantiated_entry(self):
        document = schema.new_document("abc", "fixture")
        entry = dict(target="demo:main", status="function_declared")
        for bad in (
            entry,
            dict(entry, status="verified"),
            dict(entry, source="src/demo.py", target=None),
            dict(entry, source="/outside/demo.py"),
            dict(entry, source="../demo.py"),
            dict(entry, source="C:/outside/demo.py"),
            dict(entry, source="src/demo.txt"),
            dict(status="invalid_target"),
        ):
            with self.subTest(entry=bad), self.assertRaises(ValueError):
                document["python_scripts"] = dict(
                    source="pyproject.toml", manifest="parsed", status="inspected", entries={"demo": bad}
                )
                schema.validate_document(document)

    def test_package_scripts_links_a_declaration_to_its_finding(self):
        document = schema.new_document("abc", "fixture")
        finding = dict(id="F002", surface="deps", claim="missing local file", evidence="package.json [scripts]",
                       owner="repository", verified=False)
        finding["class"] = "defect"
        document["findings"] = [dict(finding, id="F001", surface="docs"), finding]
        entries = {
            "build": {"status": "declared", "finding_ids": ["F002"]},
            "deploy": {"status": "unresolved", "finding_ids": []},
            "broken": {"status": "invalid_command", "finding_ids": []},
        }
        record = dict(source="package.json", manifest="parsed", status="inspected", entries=entries)
        document["package_scripts"] = record
        report = schema.validate_document(document)
        by_id = {item["id"]: item for item in report["findings"]}
        build_ids = report["package_scripts"]["entries"]["build"]["finding_ids"]
        self.assertEqual([by_id[key] for key in build_ids], [finding])
        for bad in (
            dict(record, source="pyproject.toml"),
            dict(record, manifest="unreadable", status="unresolved", reason="read failed"),
            dict(record, entries={"build": "declared"}),
            dict(record, entries={"build": {"status": "declared"}}),
            dict(record, entries={"build": dict(entries["build"], status="function_declared")}),
            dict(record, entries={"build": dict(entries["build"], command="raw command")}),
        ):
            with self.subTest(record=bad), self.assertRaises(ValueError):
                document["package_scripts"] = bad
                schema.validate_document(document)
        document["package_scripts"] = record
        for ids in (None, "F002", [None], [["F002"]], ["F003"], ["F002", "F002"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                entries["build"]["finding_ids"] = ids
                schema.validate_document(document)
        entries["build"]["finding_ids"] = ["F002"]
        document["findings"].append(finding)
        with self.assertRaises(ValueError):
            schema.validate_document(document)


if __name__ == "__main__":
    unittest.main()
