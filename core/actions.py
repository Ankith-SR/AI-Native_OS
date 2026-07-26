"""
The action schema. This is the ENTIRE surface area the LLM is allowed to touch.

The LLM never executes shell commands directly. It only ever emits one of these
structured actions as JSON. The executor validates and runs them. If the LLM
asks for something outside this list, it gets rejected before anything happens.

This file is the safety boundary of the whole system. Expand it carefully.
"""

import shlex
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator

# Characters that only have meaning to a shell (chaining, piping, substitution,
# redirection). We never invoke a shell (see core/executor.py), so these should
# never appear in a command at all -- their presence means someone is trying to
# get a shell to interpret them, or relying on shell semantics we don't provide.
SHELL_METACHARACTERS = (";", "&", "|", "`", "$", ">", "<", "\n", "\r")


class ActionType(str, Enum):
    CREATE_FOLDER = "create_folder"
    CREATE_FILE = "create_file"
    LIST_DIR = "list_dir"
    MOVE = "move"
    DELETE = "delete"
    READ_FILE = "read_file"
    RUN_COMMAND = "run_command"
    OPEN_APP = "open_app"
    REMEMBER = "remember"
    RECALL = "recall"
    NONE = "none"  # LLM says "no action needed, just answer in chat"
    CLARIFY = "clarify"  # LLM says "the intent is ambiguous, ask the user instead of guessing"


# Commands the model is allowed to ask for via RUN_COMMAND.
# Anything not in this list is rejected by the executor, no matter what the LLM says.
#
# NOTE: deliberately limited to real, standalone executables. mkdir/ls/cat/pwd
# were removed -- they're redundant with the dedicated CREATE_FOLDER/LIST_DIR/
# READ_FILE action types (which are sandboxed via _resolve_safe), and on
# Windows they're cmd.exe *builtins*, not real .exe files, so they silently
# fail now that we run with shell=False (see core/executor.py).
ALLOWED_COMMANDS = {
    "git", "python3", "python", "pip", "pip3",
    "node", "npm", "npx",
    "venv",
}


class Action(BaseModel):
    type: ActionType
    path: Optional[str] = Field(None, description="Relative path inside the sandbox root")
    destination: Optional[str] = Field(None, description="For move actions")
    content: Optional[str] = Field(None, description="File content to write")
    command: Optional[str] = Field(None, description="Full command line for run_command")
    app_name: Optional[str] = Field(None, description="Application to open")
    key: Optional[str] = Field(None, description="Memory key, for remember/recall")
    value: Optional[str] = Field(None, description="Memory value, for remember")
    question: Optional[str] = Field(None, description="For clarify: the question to ask the user instead of guessing")
    reasoning: str = Field(..., description="One sentence: why this action satisfies the user's intent")

    @model_validator(mode="after")
    def require_question_for_clarify(self):
        if self.type == ActionType.CLARIFY and not self.question:
            raise ValueError("clarify steps must include a non-empty 'question'")
        return self

    @field_validator("command")
    @classmethod
    def validate_command_is_allowlisted(cls, v):
        if v is None:
            return v

        # Defense in depth: reject shell metacharacters outright, even though
        # the executor no longer runs commands through a shell. This catches
        # the attempt explicitly (clear error) rather than silently turning it
        # into a literal (harmless but confusing) argument.
        for ch in SHELL_METACHARACTERS:
            if ch in v:
                raise ValueError(
                    f"Command contains shell metacharacter {ch!r}, which is not allowed. "
                    f"Commands are executed directly (no shell), so chaining, piping, "
                    f"redirection, and substitution are not supported."
                )

        try:
            tokens = shlex.split(v)
        except ValueError as e:
            raise ValueError(f"Could not parse command: {e}")

        if not tokens:
            raise ValueError("Empty command")

        first_word = tokens[0]
        if first_word not in ALLOWED_COMMANDS:
            raise ValueError(
                f"Command '{first_word}' is not in the allowlist. "
                f"Allowed: {sorted(ALLOWED_COMMANDS)}"
            )
        return v


class Plan(BaseModel):
    """The LLM's full response: a short list of steps, not a single action.
    Keeping this capped small (max 5) on purpose for v0 — multi-step chains
    are exactly where 'intent -> execution' goes wrong if unbounded."""
    steps: list[Action] = Field(..., max_length=5)
    summary: str = Field(..., description="One sentence summary of the overall plan, shown to the user before execution")

    @model_validator(mode="after")
    def clarify_must_be_alone(self):
        has_clarify = any(s.type == ActionType.CLARIFY for s in self.steps)
        if has_clarify and len(self.steps) > 1:
            raise ValueError(
                "A clarify step cannot be combined with other steps in the same plan -- "
                "if the intent is ambiguous, ask a single clarifying question and stop there."
            )
        return self