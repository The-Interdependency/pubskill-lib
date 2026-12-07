"""False-positive and seeded no-op controls through the public inspector."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pubskill_lib.audit import audit_path


class WorkflowInspectionTests(unittest.TestCase):
    def findings(self, name, steps, filename="ci.yml", headers=""):
        with TemporaryDirectory() as workspace:
            root = Path(workspace)
            workflow = root / ".github" / "workflows" / filename
            workflow.parent.mkdir(parents=True)
            workflow.write_text(
                f"name: {name}\non: [push]\n{headers}jobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
                + "".join(f"      {line}\n" for line in steps.splitlines())
            )
            return [f["class"] for f in audit_path(root, metadata=True)["findings"] if f["surface"] == "ci"]

    def test_only_literal_noops_are_a_defect(self):
        steps = '- uses: actions/checkout@v4\n- name: Check code\n  run: echo "pytest"\n- run: true'
        self.assertEqual(["defect"], self.findings("unit tests", steps))
        self.assertEqual(["defect"], self.findings("checks", steps, "integration-tests.yml"))

    def test_latest_and_comment_do_not_claim_tests(self):
        steps = "- run: |\n    # tests are run elsewhere\n    git ls-files\n    echo OK"
        self.assertEqual([], self.findings("hygiene", steps))
        self.assertEqual([], self.findings("drift # tests", steps))

    def test_real_script_with_diagnostic_echo_is_not_noop(self):
        steps = "- run: echo starting\n- run: python tools/check_drift.py"
        self.assertEqual([], self.findings("tests", steps))

    def test_quoted_root_shell_defaults_cannot_certify_a_literal_noop(self):
        headers = '"defaults":\n  run:\n    shell: python {0}\n'
        self.assertEqual(["hmmm"], self.findings("tests", "- run: echo placeholder", headers=headers))

    def test_delegation_dynamic_shell_and_unrecognized_shapes_stay_unresolved(self):
        for step in ("- uses: example/tests@main", "- run: echo $(python checker.py)",
                     "- run: |\n    if git diff --quiet; then exit 1; fi",
                     "- run: echo message > result.txt", "- uses: ./test-action"):
            with self.subTest(step=step):
                self.assertEqual(["hmmm"], self.findings("tests", "- run: echo starting\n" + step))
