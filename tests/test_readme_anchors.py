"""Exercise README anchor findings through the public inspector."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pubskill_lib.audit import audit_path


class ReadmeAnchorTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.readme = self.root / "README.md"

    def findings(self):
        return [(f["class"], f["evidence"]) for f in audit_path(self.root)["findings"]
                if f["surface"] == "docs"]

    def test_files_fragments_duplicates_and_local_encoded_paths(self):
        self.readme.write_text(
            "# Home\n[home](#home)\n[nested](guide%20one.md#caf%C3%A9-1)\n"
            "[collision](guide%20one.md#caf%C3%A9-1-1)\n[missing](#gone)\n"
            "[wrong](guide%20one.md#typo)\n[absent](absent.md#also-absent)\n"
            "[encoded traversal](%2e%2e/outside%2emd#scope)\n"
        )
        (self.root / "guide one.md").write_text("# Café!\n## Café!\n### Café-1 ###\n")
        self.assertEqual(self.findings(), [("defect", f"README.md:{i}") for i in range(5, 9)])

    def test_code_and_comments_do_not_create_links_or_headings(self):
        self.readme.write_text(
            "# Start\n````md\n# Fenced\n```\n[bad](missing.md)\n````\n"
            "    [another](missing.md)\nInline `[demo](example.md)`\n"
            "<!--\n# Comment\n[comment](missing.md)\n-->\n"
            "[a](#fenced) [b](#comment) [c](#start)\n"
        )
        self.assertEqual(self.findings(), [("defect", "README.md:13")] * 2)

    def test_multiline_code_and_raw_html_do_not_create_literal_links(self):
        self.readme.write_text(
            "Inline `usage\n[example](missing.md)`\n\n"
            "<pre>\n[example](absent.md)\n</pre>\n\n[real](missing.md)\n"
        )
        self.assertEqual(self.findings(), [("defect", "README.md:8")])

    def test_unsupported_heading_syntax_and_non_markdown_are_unresolved(self):
        self.readme.write_text(
            "[rich](rich.md#article) [setext](setext.md#heading) "
            "[explicit](custom.md#custom) [log](report.txt#heading)\n"
        )
        (self.root / "rich.md").write_text("## The *article*\n")
        (self.root / "setext.md").write_text("Heading\n=======\n")
        (self.root / "custom.md").write_text('<a id="custom"></a>\n')
        (self.root / "report.txt").write_text("Heading\n")
        self.assertEqual(self.findings(), [("hmmm", "README.md:1")] * 4)

    def test_same_heading_is_clean_then_deleted_heading_fails(self):
        self.readme.write_text("[how](guide.md#next-step)\n")
        guide = self.root / "guide.md"
        guide.write_text("## Next Step!\n")
        self.assertEqual(self.findings(), [])
        guide.write_text("## Previous Step!\n")
        self.assertEqual(self.findings(), [("defect", "README.md:1")])
