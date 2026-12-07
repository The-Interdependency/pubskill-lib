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
        return [(f["class"], f["evidence"]) for f in audit_path(self.root, metadata=True)["findings"]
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

    def test_positive_witness_in_mixed_markdown_and_ambiguous_absence(self):
        anchors = ["real-heading", "yaml-comment", "fenced", "pre", "inside-div",
                   "after-close", "indented", "rich", "absent"]
        self.readme.write_text("".join(f"[select](guide.md#{name})\n" for name in anchors))
        (self.root / "guide.md").write_text(
            "---\n# YAML comment\ndescription: sample\n---\n\n"
            "```md\n# Fenced\n```\n\n<pre>\n# Pre\n</pre>\n\n"
            "<div>\n# Inside div\n</div>\n# After close\n\n"
            "    # Indented\n\n## **Rich**\n## Real heading\n"
        )
        self.assertEqual(self.findings(), [("hmmm", f"README.md:{i}") for i in range(2, 10)])

    def test_block_html_ignores_literal_links_until_blank_line(self):
        self.readme.write_text(
            "<div>\n[literal](absent.md)\n</div>\n[still literal](gone.md)\n\n[real](broken.md)\n"
        )
        self.assertEqual(self.findings(), [("defect", "README.md:6")])

    def test_indented_list_heading_is_unresolved_but_plain_absence_is_definite(self):
        self.readme.write_text("[detail](#details)\n\n1. Parent\n\n    ## Details\n")
        self.assertEqual(self.findings(), [("hmmm", "README.md:1")])
        self.readme.write_text("[detail](#details)\n\n## Different heading\n")
        self.assertEqual(self.findings(), [("defect", "README.md:1")])

    def test_initial_thematic_break_and_inline_html_preserve_real_links(self):
        for content, line in (
            ("---\n\nTitle\n\n[Missing](gone.md)\n", 5),
            ("<span>Note</span> [Missing](gone.md)\n", 1),
            ("<span>Note</span>\n[Missing](gone.md)\n", 2),
            ("Paragraph\n<span>\n[Missing](gone.md)\n", 3),
            ("<span>\n[literal](absent.md)\n</span>\n\n[Missing](gone.md)\n", 5),
        ):
            with self.subTest(content=content):
                self.readme.write_text(content)
                self.assertEqual(self.findings(), [("defect", f"README.md:{line}")])

    def test_same_heading_is_clean_then_deleted_heading_fails(self):
        self.readme.write_text("[how](guide.md#next-step)\n")
        guide = self.root / "guide.md"
        guide.write_text("## Next Step!\n")
        self.assertEqual(self.findings(), [])
        guide.write_text("## Previous Step!\n")
        self.assertEqual(self.findings(), [("defect", "README.md:1")])
