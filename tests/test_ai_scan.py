"""The AI inventory check used by action.yml."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import ai_scan
from engine.facts import load_knowledge

CATALOGUE = load_knowledge()["ai_packages"]


def repo(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests>=2\nOpenAI==1.2  # chat\n-r other.txt\nlangchain_community\n", encoding="utf-8")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text(json.dumps({"dependencies": {"react": "1", "@ai-sdk/openai": "1"}}), encoding="utf-8")
    (tmp_path / "go.mod").write_text("module x\n\nrequire (\n\tgithub.com/openai/openai-go v1.0.0\n)\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["anthropic>=2"]\n', encoding="utf-8")
    (tmp_path / "pom.xml").write_text("<dependency><groupId>dev.langchain4j</groupId><artifactId>langchain4j</artifactId></dependency>", encoding="utf-8")
    (tmp_path / "node_modules" / "z").mkdir(parents=True)
    (tmp_path / "node_modules" / "z" / "package.json").write_text(json.dumps({"dependencies": {"cohere-ai": "1"}}), encoding="utf-8")
    return tmp_path


def test_finds_ai_packages_in_every_kind_of_manifest(tmp_path):
    found = {(d["ecosystem"], d["package"]) for d in ai_scan.scan(repo(tmp_path), {}, CATALOGUE)[0]}
    assert found == {("pypi", "OpenAI"), ("pypi", "langchain_community"), ("npm", "@ai-sdk/openai"), ("golang", "github.com/openai/openai-go"),
                     ("pypi", "anthropic"), ("maven", "dev.langchain4j/langchain4j")}       # node_modules is skipped


def test_recorded_packages_pass_and_unrecorded_fail(tmp_path, capsys):
    root = repo(tmp_path)
    inventory = {"openai": "SYS-001", "langchain-community": "SYS-001", "@ai-sdk/openai": "SYS-002", "github.com/openai/openai-go": "SYS-003",
                 "anthropic": "SYS-004", "mistralai": "SYS-005, retired"}
    undeclared, declared, unused = ai_scan.scan(root, inventory, CATALOGUE)
    assert [u["package"] for u in undeclared] == ["dev.langchain4j/langchain4j"] and len(declared) == 5 and unused == ["mistralai"]
    assert undeclared[0]["file"] == "pom.xml"
    (root / ".github").mkdir()
    (root / ".github" / "ai-inventory.yml").write_text("openai: SYS-001\n", encoding="utf-8")
    assert ai_scan.main([str(root)]) == 1 and ai_scan.main([str(root), "--warn-only"]) == 0
    assert "used but not recorded" in capsys.readouterr().out


def test_this_repository_records_its_own_ai_package():
    root = Path(__file__).resolve().parent.parent
    assert ai_scan.main([str(root)]) == 0
