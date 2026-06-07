"""Harbor agents for images that already contain the agent CLI.

These classes intentionally keep the normal Harbor run behavior and trajectory
parsing from the installed agents, while turning setup into a no-op. They are
loaded with ``--agent-import-path`` through the pre-build experiment wrapper.
"""

from harbor.agents.installed.claude_code import ClaudeCode
from harbor.agents.installed.codex import Codex
from harbor.agents.installed.base import CliFlag
from harbor.agents.installed.mini_swe_agent import MiniSweAgent
from harbor.environments.base import BaseEnvironment


class PrebuiltClaudeCode(ClaudeCode):
    """Claude Code agent whose CLI is already present in the image."""

    async def install(self, environment: BaseEnvironment) -> None:
        return None


class PrebuiltCodex(Codex):
    """Codex agent whose CLI is already present in the image."""

    CLI_FLAGS = [
        *Codex.CLI_FLAGS,
        CliFlag(
            "web_search",
            cli="-c",
            type="enum",
            choices=["live", "cached", "disabled"],
            default="disabled",
            format="-c web_search={value}",
        ),
    ]

    async def install(self, environment: BaseEnvironment) -> None:
        return None


class PrebuiltMiniSweAgent(MiniSweAgent):
    """Mini SWE Agent whose CLI is already present in the image."""

    async def install(self, environment: BaseEnvironment) -> None:
        return None
