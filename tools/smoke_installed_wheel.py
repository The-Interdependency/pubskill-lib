"""Run the four documented commands from an isolated consumer directory."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def smoke(work: Path, source_pin: str) -> None:
    # Console scripts and the fill module must resolve from the same wheel install.
    scripts = Path(sys.executable).parent
    env = dict(os.environ, PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)

    def run(*args):
        return subprocess.check_output(args, cwd=work, env=env, text=True)

    repo = work / "fixture"
    repo.mkdir()
    (repo / "README.md").write_text("[Guide](absent.md)\n", encoding="utf-8")
    (repo / "rule.py").write_text("def fits(used, limit):\n    return used <= limit\n", encoding="utf-8")
    (repo / "commands.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    (repo / "package.json").write_text('{"scripts": ["build"]}\n', encoding="utf-8")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "0.1"\n'
        '[project.scripts]\nworks = "commands:main"\nbroken = "commands:missing"\n',
        encoding="utf-8",
    )
    run("git", "-C", repo, "init", "-q")
    run("git", "-C", repo, "add", ".")
    run("git", "-C", repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.org",
        "commit", "-qm", "Seed the boundary and a broken link")
    revision = run("git", "-C", repo, "rev-parse", "HEAD").strip()

    run(scripts / "pubskill-inspect", repo, "--out", "findings.json")
    report = json.loads((work / "findings.json").read_text(encoding="utf-8"))
    graphs = report["function_graphs"]
    fits, = (fn for fn in graphs["functions"] if fn["file"] == "rule.py")
    assert fits["line"] == 1
    assert {edge["from"] for edge in graphs["consumes"] if edge["to"] == fits["id"]} >= {
        fits["id"] + "#param:used", fits["id"] + "#param:limit"
    }
    assert any(edge["from"] == fits["id"] and edge["to"] == fits["id"] + "#return"
               for edge in graphs["emits"])
    assert "python_scripts" not in report and "package_scripts" not in report

    run(scripts / "pubskill-inspect", repo, "--metadata", "--out", "metadata.json")
    audit = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
    assert audit["source_pin"] == source_pin and audit["target"]["commit"] == revision
    assert any(f["class"] == "defect" and f["evidence"] == "README.md:1" and "absent.md" in f["claim"]
               for f in audit["findings"]), "inspector missed the seeded broken link"
    check = audit["python_scripts"]
    assert check["manifest"] == "parsed" and check["status"] == "inspected", check
    assert check["entries"]["works"]["status"] == "function_declared", check
    assert check["entries"]["broken"]["status"] == "attribute_absent", check
    package_scripts = audit["package_scripts"]
    assert package_scripts["manifest"] == "parsed" and package_scripts["status"] == "unresolved", package_scripts
    assert package_scripts["entries"] is None, package_scripts

    exam = json.loads(run(scripts / "pubskill-examine", "--repo", repo, "--json"))
    assert Path(exam["root"]) == repo and "rule.py" in exam["ratios_missing"], exam

    result = json.loads(run(scripts / "pubskill-locate", "rule.py", "--repo", repo,
                            "--repo-id", "fixture/smoke", "--line", "2", "--column", "17"))
    location = result["location"]
    assert location["revision"] == revision and location["operator"]["spelling"] == "<=", location
    assert location["owner"] == "python:fixture/smoke:rule.py::function:fits", location

    fill = (sys.executable, "-I", "-m", "pubskill_lib.fill")
    run(*fill, "--verify")
    config = {"org_name": "Orchard", "org_overview": "docs/overview.md", "repo_map": "docs/repos.md"}
    (work / "config.json").write_text(json.dumps(config), encoding="utf-8")
    run(*fill, "visitor-intro", "--config", "config.json", "--out", "skills")
    rendered = (work / "skills/visitor-intro/SKILL.md").read_text(encoding="utf-8")
    assert all(value in rendered for value in config.values())
    receipt = json.loads((work / "skills/visitor-intro/FILLED_FROM.json").read_text(encoding="utf-8"))
    assert receipt["source"]["repository"] == "The-Interdependency/skill-lib"
    assert receipt["source"]["path"] == "exports/visitor-intro"
    assert "{{pubskill:" not in rendered


if __name__ == "__main__":
    manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    pin = manifest["skill_lib_commit"]
    assert re.fullmatch("[0-9a-f]{40}", pin), pin
    with tempfile.TemporaryDirectory() as directory:
        smoke(Path(directory).resolve(), pin)
    print("Installed-wheel smoke passed: inspect, examine, locate, fill")
