from __future__ import annotations

import threading
from typing import Optional

from collaboration.agent_pipeline import AgentPipeline
from collaboration.collaboration_engine import CollaborationEngine
from collaboration.execution_controller import ExecutionController
from collaboration.state_manager import StateManager
from collaboration.workflow_router import WorkflowRouter

_lock = threading.RLock()

_pipeline: Optional[AgentPipeline] = None
_workflow_router: Optional[WorkflowRouter] = None
_state_manager: Optional[StateManager] = None
_controller: Optional[ExecutionController] = None
_engine: Optional[CollaborationEngine] = None

# Optional monkeypatch overrides (kept None by default so getattr() during
# monkeypatch setup never triggers eager service initialization).
pipeline: Optional[AgentPipeline] = None
workflow_router: Optional[WorkflowRouter] = None
state_manager: Optional[StateManager] = None
controller: Optional[ExecutionController] = None
engine: Optional[CollaborationEngine] = None


def get_pipeline() -> AgentPipeline:
    override = globals().get("pipeline")
    if override is not None:
        return override
    global _pipeline
    with _lock:
        if _pipeline is None:
            _pipeline = AgentPipeline()
        return _pipeline


def get_workflow_router() -> WorkflowRouter:
    override = globals().get("workflow_router")
    if override is not None:
        return override
    global _workflow_router
    with _lock:
        if _workflow_router is None:
            _workflow_router = WorkflowRouter()
        return _workflow_router


def get_state_manager() -> StateManager:
    override = globals().get("state_manager")
    if override is not None:
        return override
    global _state_manager
    with _lock:
        if _state_manager is None:
            _state_manager = StateManager()
        return _state_manager


def get_controller() -> ExecutionController:
    override = globals().get("controller")
    if override is not None:
        return override
    global _controller
    with _lock:
        if _controller is None:
            _controller = ExecutionController(
                pipeline=get_pipeline(),
                router=get_workflow_router(),
                state_manager=get_state_manager(),
            )
        return _controller


def get_engine() -> CollaborationEngine:
    override = globals().get("engine")
    if override is not None:
        return override
    global _engine
    with _lock:
        if _engine is None:
            _engine = CollaborationEngine()
        return _engine


def reset_dependencies() -> None:
    """Clear lazily created singletons (primarily for isolated tests)."""
    global _pipeline, _workflow_router, _state_manager, _controller, _engine
    global pipeline, workflow_router, state_manager, controller, engine
    with _lock:
        _pipeline = None
        _workflow_router = None
        _state_manager = None
        _controller = None
        _engine = None
        pipeline = None
        workflow_router = None
        state_manager = None
        controller = None
        engine = None