#!/usr/bin/env python3
"""tools/hooks/harness_guard.py の単体テスト（host.config.json 連動版）。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "harness_guard.py"


def run_hook(event: str, fmt: str, payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--event", event, "--format", fmt],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
    )


class HarnessGuardTest(unittest.TestCase):
    def make_repo(self, tmp: str, name: str = "acme-host", origin: str | None = None, config: dict | None = None) -> Path:
        repo = Path(tmp) / name
        repo.mkdir(parents=True)
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        if origin:
            subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", origin], check=True)
        if config is not None:
            (repo / "host.config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        return repo

    def test_session_start_wiki_enabled_and_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_w = self.make_repo(tmp, "wiki-host", config={"hostName": "wiki-host", "modules": {"wiki": True, "hooks": True, "designGate": False}})
            r1 = run_hook("session_start", "antigravity", {"workspacePaths": [str(repo_w)], "cwd": str(repo_w)})
            self.assertEqual(r1.returncode, 0)
            msg1 = json.loads(r1.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("wiki-host", msg1)
            self.assertIn("wiki/pages/overview.md がまだ作成されていません", msg1)
            self.assertNotIn("impeccable critique", msg1)

            (repo_w / "wiki/pages").mkdir(parents=True)
            (repo_w / "wiki/pages/overview.md").write_text("# 全体像\n目標: MVP\n", encoding="utf-8")
            (repo_w / "work").mkdir()
            (repo_w / "work/assumptions.md").write_text("- 仮前提\n", encoding="utf-8")
            r2 = run_hook("session_start", "antigravity", {"workspacePaths": [str(repo_w)], "cwd": str(repo_w)})
            msg2 = json.loads(r2.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("目標: MVP", msg2)
            self.assertIn("work/assumptions.md が残っています", msg2)

            repo_nowiki = self.make_repo(tmp, "lite-host", config={"hostName": "lite-host", "modules": {"wiki": False, "hooks": True, "designGate": False}})
            r3 = run_hook("session_start", "antigravity", {"workspacePaths": [str(repo_nowiki)], "cwd": str(repo_nowiki)})
            msg3 = json.loads(r3.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("lite-host", msg3)
            self.assertNotIn("overview.md", msg3)

    def test_passthrough_uses_ask_not_allow_in_antigravity(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.make_repo(tmp)
            r = run_hook(
                "pre_tool_use",
                "antigravity",
                {
                    "workspacePaths": [str(repo)],
                    "cwd": str(repo),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /tmp/foo"}},
                },
            )
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads(r.stdout), {"decision": "ask"})

    def test_deny_memory_writes_and_allow_evacuation(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_repo = self.make_repo(tmp, "real_repo")
            link_repo = Path(tmp) / "link_repo"
            os.symlink(real_repo, link_repo)

            for tool, args, expected in [
                ("write_file", {"Path": "~/.claude/projects/foo/memory/bar.md"}, "deny"),
                ("write_file", {"Path": "memory/notes.md"}, "deny"),
                ("write_file", {"Path": str(link_repo / "MEMORY.md")}, "deny"),
                ("write_file", {"Path": str(link_repo / "work/assumptions.md")}, "ask"),
                ("run_command", {"CommandLine": "echo hi > memory/a.md"}, "deny"),
                ("run_command", {"CommandLine": "cp MEMORY.md wiki/pages/old.md"}, "ask"),
                ("run_command", {"CommandLine": "mv wiki/pages/a.md memory/a.md"}, "deny"),
            ]:
                with self.subTest(tool=tool, args=args):
                    r = run_hook(
                        "pre_tool_use",
                        "antigravity",
                        {"workspacePaths": [str(link_repo)], "cwd": str(link_repo), "toolCall": {"name": tool, "args": args}},
                    )
                    self.assertEqual(json.loads(r.stdout)["decision"], expected)

    def test_assumptions_blocks_merge_and_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.make_repo(tmp, "acme-host", origin="https://github.com/k16yamada/acme-host.git")
            (repo / "work").mkdir()
            (repo / "work/assumptions.md").write_text("- 仮前提\n", encoding="utf-8")

            for cmd, expected in [
                ("gh pr create --draft --title t --body b", "ask"),
                ("gh pr ready 12", "deny"),
                ("gh pr ready --undo 12", "ask"),
                ("gh pr merge 12 --merge", "deny"),
                ("gh -R k16yamada/other-repo pr merge 1", "ask"),
                ("git merge feat/x", "deny"),
                ("git merge --abort", "ask"),
                ("bash -c 'gh pr merge 1'", "deny"),
                ("cat <<'EOF' > README.md\ngh pr merge 123\nEOF", "ask"),
            ]:
                with self.subTest(cmd=cmd):
                    r = run_hook(
                        "pre_tool_use",
                        "antigravity",
                        {"workspacePaths": [str(repo)], "cwd": str(repo), "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                    )
                    self.assertEqual(json.loads(r.stdout)["decision"], expected)

    def test_design_gate_controlled_by_host_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {
                "hostName": "acme-host",
                "modules": {"wiki": True, "hooks": True, "designGate": True},
                "designRepos": ["acme-design", "acme-web"],
            }
            host_repo = self.make_repo(tmp, "acme-host", origin="https://github.com/k16yamada/acme-host.git", config=cfg)
            design_repo = self.make_repo(str(host_repo), "acme-design", origin="https://github.com/k16yamada/acme-design.git")

            r_start = run_hook("session_start", "antigravity", {"workspacePaths": [str(host_repo)], "cwd": str(host_repo)})
            msg = json.loads(r_start.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("15 分", msg)
            self.assertIn("impeccable critique", msg)

            for repo_path, cmd, expected in [
                (design_repo, "gh pr ready 10", "force_ask"),
                (design_repo, "gh pr merge 10 --squash", "force_ask"),
                (design_repo, "gh pr ready 10 --undo", "ask"),
                (host_repo, "gh pr ready 10 -R k16yamada/acme-web", "force_ask"),
                (host_repo, "gh pr merge https://github.com/k16yamada/acme-design/pull/5", "force_ask"),
                (host_repo, "gh pr ready 10 -R k16yamada/acme-api", "ask"),
                (host_repo, "gh pr ready 10", "ask"),
            ]:
                with self.subTest(repo=repo_path.name, cmd=cmd):
                    r = run_hook(
                        "pre_tool_use",
                        "antigravity",
                        {"workspacePaths": [str(repo_path)], "cwd": str(repo_path), "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}},
                    )
                    self.assertEqual(json.loads(r.stdout)["decision"], expected)

    def test_claude_format_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self.make_repo(tmp)
            (repo / "work").mkdir()
            (repo / "work/assumptions.md").write_text("- 仮前提\n", encoding="utf-8")

            r_pass = run_hook("pre_tool_use", "claude", {"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "git status"}})
            self.assertEqual(r_pass.returncode, 0)
            self.assertEqual(r_pass.stdout, "")

            r_deny = run_hook("pre_tool_use", "claude", {"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "gh pr ready 5"}})
            self.assertEqual(r_deny.returncode, 2)
            self.assertIn("work/assumptions.md", r_deny.stderr)

            r_ask = run_hook("pre_tool_use", "claude", {"cwd": str(repo), "tool_name": "Bash", "tool_input": {"command": "gh issue create --title t"}})
            self.assertEqual(r_ask.returncode, 0)
            self.assertEqual(json.loads(r_ask.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")


if __name__ == "__main__":
    unittest.main()
