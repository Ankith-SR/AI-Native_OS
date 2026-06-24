"""
The action schema. This is the ENTIRE surface area the LLM is allowed to touch.

The LLM never executes shell commands directly. It only ever emits one of these
structured actions as JSON. The executor validates and runs them. If the LLM
asks for something outside this list, it gets rejected before anything happens.

This file is the safety boundary of the whole system. Expand it carefully.
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator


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


# Commands the model is allowed to ask for via RUN_COMMAND.
# Anything not in this list is rejected by the executor, no matter what the LLM says.
ALLOWED_COMMANDS = {
    "git", "python3", "python", "pip", "pip3",
    "node", "npm", "npx",
    "mkdir", "ls", "cat", "pwd",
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
    reasoning: str = Field(..., description="One sentence: why this action satisfies the user's intent")

    @field_validator("command")
    @classmethod
    def validate_command_is_allowlisted(cls, v):
        if v is None:
            return v
        first_word = v.strip().split()[0] if v.strip() else ""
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