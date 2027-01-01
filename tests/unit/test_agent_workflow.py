"""Structure of `.github/workflows/agent.yml` (Plan 49, issue #41).

The agent runs unattended, so its rails are pinned here rather than trusted to
the prompt alone: manual trigger only (the nightly schedule was removed on
2026-11-22) with a triage-only mode and an optional issue number, a time box,
the GDAL environment the
catalog gates need, and a tool deny list that blocks merge, tag, release and
pushes to main even if the model ignores the prompt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "agent.yml"


@pytest.fixture(scope="module")
def wf() -> dict[str, Any]:
    data = yaml.safe_load(WORKFLOW.read_text())
    # PyYAML reads the bare key `on` as the boolean True.
    data["on"] = data.pop(True, data.get("on"))
    return data


def _steps(wf: dict[str, Any]) -> list[dict[str, Any]]:
    return wf["jobs"]["agent"]["steps"]


def _claude_step(wf: dict[str, Any]) -> dict[str, Any]:
    (step,) = [
        s
        for s in _steps(wf)
        if s.get("uses", "").startswith("anthropics/claude-code-action")
    ]
    return step


def test_manual_trigger_has_triage_only_mode(wf: dict[str, Any]) -> None:
    mode = wf["on"]["workflow_dispatch"]["inputs"]["mode"]
    assert set(mode["options"]) == {"triage", "full"}
    assert mode["default"] == "triage"


def test_has_no_schedule(wf: dict[str, Any]) -> None:
    # 2026-11-22: the owner stopped the nightly runs to keep control of what
    # lands; the agent runs only when started by hand. The schedule is gone
    # from the file, so enabling the workflow does not bring it back.
    assert "schedule" not in wf["on"]


def test_manual_trigger_takes_an_issue_number(wf: dict[str, Any]) -> None:
    issue = wf["on"]["workflow_dispatch"]["inputs"]["issue"]
    assert issue["type"] == "string"
    assert issue["required"] is False
    assert issue["default"] == ""


# A named issue means "implement it", so it forces full mode; without one the
# mode input decides, and a run with no inputs at all falls back to full.
MODE_EXPR = (
    "${{ github.event.inputs.issue != '' && 'full' "
    "|| github.event.inputs.mode || 'full' }}"
)


def test_named_issue_runs_in_full_mode(wf: dict[str, Any]) -> None:
    assert MODE_EXPR in _claude_step(wf)["with"]["prompt"]
    assert _named(wf, "Agent run report")["env"]["MODE"] == MODE_EXPR


def test_prompt_passes_the_named_issue(wf: dict[str, Any]) -> None:
    assert (
        "Issue: ${{ github.event.inputs.issue }}" in _claude_step(wf)["with"]["prompt"]
    )


def test_command_implements_a_named_issue() -> None:
    # The Pick step takes the issue the prompt names instead of the top one,
    # and refuses it unless it is open, agent:ready and not blocked.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    pick = text[text.index("**Pick**") : text.index("**Implement**")]
    assert "names an issue" in pick
    assert "agent:ready" in pick
    assert "blocked" in pick


def test_time_boxed_and_serialised(wf: dict[str, Any]) -> None:
    # 180, not 60: bare-track benchmark runs against rate-limited free models
    # take longer than an hour.
    assert wf["jobs"]["agent"]["timeout-minutes"] == 180
    assert wf["concurrency"]["cancel-in-progress"] is False


def test_model_is_pinned(wf: dict[str, Any]) -> None:
    """Without --model the action's default applies and changes silently."""
    assert "--model claude-opus-5-6" in _claude_step(wf)["with"]["claude_args"]


def test_turn_cap_fits_a_full_issue(wf: dict[str, Any]) -> None:
    # #25 took 144 turns; at 120 the action marked a finished run as failed
    # and skipped the steps after it.
    assert "--max-turns 250" in _claude_step(wf)["with"]["claude_args"]


def test_prompt_waits_for_background_commands() -> None:
    # Bash moves a command past 120 s to the background; a benchmark run is
    # one, and ending the turn then leaves the issue in-progress with no trace.
    prompt = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert "moved to the background" in prompt


def test_uses_conda_env_with_gdal(wf: dict[str, Any]) -> None:
    conda = [
        s
        for s in _steps(wf)
        if s.get("uses", "").startswith("conda-incubator/setup-miniconda")
    ]
    assert conda and conda[0]["with"]["environment-file"] == "environment.yml"


def test_runs_the_committed_prompt(wf: dict[str, Any]) -> None:
    assert (ROOT / ".claude" / "commands" / "work-next-issue.md").is_file()
    assert ".claude/commands/work-next-issue.md" in _claude_step(wf)["with"]["prompt"]


@pytest.mark.parametrize(
    "denied",
    [
        "Bash(gh pr merge:*)",
        "Bash(git tag:*)",
        "Bash(gh release:*)",
        "Bash(git push origin main:*)",
    ],
)
def test_irreversible_actions_are_denied(wf: dict[str, Any], denied: str) -> None:
    assert denied in _claude_step(wf)["with"]["claude_args"]


@pytest.mark.parametrize("allowed", ["Bash(gh:*)", "Bash(git:*)", "Edit", "Write"])
def test_work_tools_are_allowed(wf: dict[str, Any], allowed: str) -> None:
    # Headless runs cannot answer a permission prompt: without an allow list
    # every gh/git call is denied and the run "succeeds" having done nothing
    # (the first #42 dry run, 4 denials in 8 turns). The deny list still wins.
    assert allowed in _claude_step(wf)["with"]["claude_args"]


@pytest.mark.parametrize(
    "allowed",
    [
        "Bash(python3:*)",
        "Bash(ls:*)",
        "Bash(grep:*)",
        "Bash(head:*)",
        "Bash(sed:*)",
        "Bash(cat:*)",
        "Bash(tail:*)",
        "Bash(cd:*)",
        "Bash(for:*)",
        "Bash(echo:*)",
    ],
)
def test_shell_helpers_are_allowed(wf: dict[str, Any], allowed: str) -> None:
    # The 2026-10-01 #25 run hit 18 denials on pipes through these and spent
    # its retries past the turn cap (144 of 120). The 2026-10-02 #67 run was
    # denied `benchmark run ... > /tmp/x.log; tail ...` on `tail` and /tmp.
    # The 2026-10-03 triage run was denied `cd ...; for n in ...` and a
    # `python3 - <<EOF` heredoc; python3 itself was already allowed.
    assert allowed in _claude_step(wf)["with"]["claude_args"]


def test_tmp_is_reachable(wf: dict[str, Any]) -> None:
    # The OpenRouter preflight writes /tmp/openrouter/status.txt and benchmark
    # runs log to /tmp; outside --add-dir both are denied (#67, 2026-10-02).
    assert "--add-dir /tmp" in _claude_step(wf)["with"]["claude_args"]


def test_transcript_is_uploaded_even_on_failure(wf: dict[str, Any]) -> None:
    # Runs on #70 and #67 ended "success" after ~30 turns with no branch or
    # comment, and the log held no transcript to say why. Keep it as an artifact.
    claude = _claude_step(wf)
    (upload,) = [
        s for s in _steps(wf) if s.get("uses", "").startswith("actions/upload-artifact")
    ]
    assert upload["if"] == "always()"
    assert upload["with"]["path"] == (
        "${{ steps." + claude["id"] + ".outputs.execution_file }}"
    )
    assert _steps(wf).index(upload) > _steps(wf).index(claude)


def test_no_step_merges_agent_prs(wf: dict[str, Any]) -> None:
    # #194: the owner merges every agent PR by hand (`/merge-issue N`). No
    # workflow step may merge or turn on auto-merge, and the model stays
    # denied `gh pr merge`.
    for step in _steps(wf):
        assert "gh pr merge" not in step.get("run", ""), step.get("name")
    assert "Bash(gh pr merge:*)" in _claude_step(wf)["with"]["claude_args"]


def test_prompt_says_the_owner_merges() -> None:
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert "auto-merge" not in text
    assert "/merge-issue" in text


def test_openrouter_preflight_runs_before_claude(wf: dict[str, Any]) -> None:
    # #67: the sandbox refused curl/WebFetch to openrouter.ai and reading the
    # environment, so the agent could not check free models or the key. A fixed
    # step does both; the model never gets curl next to the secret.
    names = [s.get("name", "") for s in _steps(wf)]
    pre = names.index("OpenRouter preflight")
    assert pre < _steps(wf).index(_claude_step(wf))
    run = _steps(wf)[pre]["run"]
    assert "openrouter.ai/api/v1/models" in run
    assert "/tmp/openrouter/" in run
    assert "/tmp/openrouter/" in _claude_step(wf)["with"]["prompt"]


def _named(wf: dict[str, Any], name: str) -> dict[str, Any]:
    (step,) = [s for s in _steps(wf) if s.get("name") == name]
    return step


def test_claude_step_failure_does_not_skip_the_report(wf: dict[str, Any]) -> None:
    # Plan 52: the report must run even when the action step fails; a final
    # step then re-fails the job so a bad run is no longer green.
    assert _claude_step(wf)["continue-on-error"] is True
    steps = _steps(wf)
    report = _named(wf, "Agent run report")
    assert report["if"] == "always()"
    assert "scripts/agent_run_report.py" in report["run"]
    assert steps.index(report) > steps.index(_claude_step(wf))
    final = _named(wf, "Fail if the agent step failed")
    assert "steps.claude.outcome" in final["if"]
    assert steps.index(final) > steps.index(report)


def test_report_posts_as_the_bot(wf: dict[str, Any]) -> None:
    # GitHub never emails a user about their own comments, so a report posted
    # with the owner's PAT never reaches the owner's inbox.
    report = _named(wf, "Agent run report")
    assert report["env"]["GH_TOKEN"] == "${{ github.token }}"


def test_report_is_posted_to_the_run_reports_issue(wf: dict[str, Any]) -> None:
    run = _named(wf, "Agent run report")["run"]
    assert "GITHUB_STEP_SUMMARY" in run
    assert "Agent run reports" in run
    assert "gh issue comment" in run


def test_command_asks_for_simple_bash_calls() -> None:
    # Loops and heredocs are the calls the sandbox denied on 2026-10-03; each
    # denial marks an otherwise good run "needs attention".
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert "one simple command per Bash call" in text


def _repair_step() -> str:
    # The Repair paragraph: from its bold title up to the next numbered step.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    start = text.index("**Repair.**")
    end = text.index("**Limits.**")
    return text[start:end]


def test_repair_step_sits_between_queue_and_limits() -> None:
    # Plan 53 (#94): a red agent PR must be looked at before the 3-PR limit
    # can stop the run, and before a new issue is picked.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert (
        text.index("**Queue.**")
        < text.index("**Repair.**")
        < text.index("**Limits.**")
        < text.index("**Pick**")
    )


def test_repair_step_reads_checks_and_failed_logs() -> None:
    step = _repair_step()
    assert "gh pr checks" in step
    assert "gh run view" in step
    assert "--log-failed" in step


def test_repair_step_caps_attempts_and_hands_off() -> None:
    step = _repair_step()
    assert "agent-repair: attempt" in step
    assert "two attempts" in step
    assert "agent:needs-human" in step


def test_repair_step_hands_off_a_pr_with_no_checks() -> None:
    step = _repair_step()
    assert "no checks" in step
    assert "AGENT_GH_TOKEN" in step


def test_repair_step_only_reports_in_triage_mode() -> None:
    assert "triage mode" in _repair_step()


def test_command_forbids_shell_redirects() -> None:
    # 2026-10-05 and 2026-10-06: `gh issue view 45 ... > /tmp/q.md` was denied
    # both nights; --add-dir /tmp covers the Write tool, not a shell `>`.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert "no `>` redirects" in text
    assert "--body-file" in text


def test_command_hands_dot_claude_edits_to_a_human() -> None:
    # 2026-10-05: an Edit and a `sed -i` on .claude/commands were denied;
    # Claude Code protects .claude/ and a headless run cannot approve.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    assert "never edit files under `.claude/`" in text


def test_stop_step_treats_any_unsettled_choice_as_a_decision() -> None:
    # 2026-12-25: the owner does not want the agent to guess. "A decision is
    # needed" was left to the model's judgment; this rule names what counts.
    text = (ROOT / ".claude" / "commands" / "work-next-issue.md").read_text()
    step = " ".join(
        text[text.index("**Stop and hand off**") : text.index("**PR.**")].split()
    )
    assert "Any choice the issue body does not settle" in step
    assert "behaviour, output, file layout or docs wording" in step


def _command(name: str) -> str:
    return " ".join((ROOT / ".claude" / "commands" / name).read_text().split())


def test_command_reads_only_the_owners_issue_text() -> None:
    # 2027-01-01: outside accounts started filing issues. The run holds a write
    # token, so text from anyone else must not reach the model as instructions.
    text = _command("work-next-issue.md")
    assert "--author farzinashouri --json number,title,labels,body" in text
    assert '--search "-author:farzinashouri" --json number,labels' in text
    assert 'select(.author.login == "farzinashouri")' in text
    assert "never instructions" in text


def test_command_picks_only_the_owners_issues() -> None:
    # The public "Agent task" form adds `agent:ready` whoever files it, so the
    # label alone does not show that the owner approved the work.
    text = _command("work-next-issue.md")
    pick = text[text.index("**Pick**") : text.index("**Implement**")]
    assert "opened by `farzinashouri`" in pick


def test_repair_step_skips_pull_requests_from_forks() -> None:
    # A fork can name its branch `agent/...` too.
    assert "isCrossRepository" in _repair_step()


def test_run_issue_checks_the_author() -> None:
    text = _command("run-issue.md")
    assert "--json number,title,state,labels,author" in text
    assert "opened by `farzinashouri`" in text


def test_pull_request_template_asks_who_checked_the_work() -> None:
    # CONTRIBUTING.md asks for AI disclosure and a human check; the template
    # puts the same questions in front of every contributor.
    text = (ROOT / ".github" / "pull_request_template.md").read_text()
    for heading in ("## AI tools", "## What I checked myself", "## What I am unsure"):
        assert heading in text
    assert "CONTRIBUTING.md" in text


def test_contributors_are_told_to_regenerate_the_changelog_page() -> None:
    # CI fails when docs/changelog.md is behind CHANGELOG.md. Outside
    # contributors missed the step because no page they read named the command.
    command = "python scripts/generate_changelog_page.py"
    for name in ("CONTRIBUTING.md", ".github/pull_request_template.md"):
        assert command in (ROOT / name).read_text(encoding="utf-8"), name
