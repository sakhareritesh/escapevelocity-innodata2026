"""Sandbox — isolated execution and 4-gate validation for task packages."""

from .executor import (
    BaseExecutor,
    DockerExecutor,
    ExecutionResult,
    SubprocessExecutor,
    WorkspaceInfo,
    create_executor,
    detect_commands,
    detect_language,
)
from .validator import (
    GateResult,
    TaskValidator,
    ValidationEvent,
    ValidationResult,
    validate_all_tasks,
)

__all__ = [
    "BaseExecutor",
    "DockerExecutor",
    "ExecutionResult",
    "GateResult",
    "SubprocessExecutor",
    "TaskValidator",
    "ValidationEvent",
    "ValidationResult",
    "WorkspaceInfo",
    "create_executor",
    "detect_commands",
    "detect_language",
    "validate_all_tasks",
]
