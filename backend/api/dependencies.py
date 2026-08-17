from collaboration.collaboration_engine import CollaborationEngine
from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.workflow_router import WorkflowRouter
from collaboration.state_manager import StateManager



pipeline = AgentPipeline()


workflow_router = WorkflowRouter()


state_manager = StateManager()



controller = ExecutionController(
    pipeline=pipeline,
    router=workflow_router,
    state_manager=state_manager
)



engine = CollaborationEngine()



def get_engine():

    return engine



def get_controller():

    return controller