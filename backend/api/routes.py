from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from pathlib import Path
from datetime import datetime, UTC

import json
import time
import traceback


from api.dependencies import (
    get_controller,
    get_engine
)


from collaboration.execution_controller import ExecutionController
from collaboration.collaboration_engine import CollaborationEngine

from models.agent_state import AgentState


router = APIRouter(
    prefix="/api",
    tags=["LoqAI"]
)



# ----------------------------
# Generate Project
# ----------------------------


@router.post("/generate")
def generate(
    data: dict,
    controller: ExecutionController = Depends(get_controller)
):


    start = time.perf_counter()


    workspace = (
        Path("workspace")
        /
        datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )
    )


    workspace.mkdir(
        parents=True,
        exist_ok=True
    )



    state = AgentState(

        user_request=data.get(
            "prompt",
            ""
        ),

        workspace=str(workspace),

        metadata={
            "workspace":str(workspace),
            "created":
                datetime.now(
                    UTC
                ).isoformat()
        }
    )



    try:


        result = controller.execute(
            state
        )


        return {


            "success":True,


            "status":
                result.status,


            "workspace":
                str(workspace),


            "generated_files":
                result.generated_files,


            "fixed_files":
                result.fixed_files,


            "execution_time":
                round(
                    time.perf_counter()-start,
                    2
                )

        }


    except Exception as e:


        traceback.print_exc()


        return {


            "success":False,


            "error":
                str(e)

        }




# ----------------------------
# Streaming generation
# ----------------------------


@router.post(
    "/generate-stream"
)
def generate_stream(
    data:dict,
    controller:ExecutionController = Depends(get_controller)
):


    workspace = (

        Path("workspace")
        /
        datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

    )


    workspace.mkdir(
        parents=True,
        exist_ok=True
    )



    state = AgentState(

        user_request=data.get(
            "prompt",
            ""
        ),

        workspace=str(workspace),

        metadata={
            "workspace":
                str(workspace)
        }

    )



    def stream():

        try:


            final_state = controller.execute(
                state
            )



            for event in controller.stream_events():


                yield (

                    "data:"
                    +
                    json.dumps(event)
                    +
                    "\n\n"

                )



            yield (

                "data:"
                +
                json.dumps(

                    {

                    "event":
                        "completed",

                    "success":
                        final_state.execution_success,

                    "workspace":
                        str(workspace),

                    "files":
                        final_state.generated_files

                    }

                )

                +
                "\n\n"

            )



        except Exception as e:


            yield (

                "data:"
                +
                json.dumps(
                    {
                    "event":
                        "error",

                    "message":
                        str(e)
                    }
                )

                +
                "\n\n"

            )



    return StreamingResponse(

        stream(),

        media_type=
        "text/event-stream"

    )




# ----------------------------
# Metrics
# ----------------------------


@router.get("/metrics")
def metrics(
    engine:CollaborationEngine = Depends(get_engine)
):

    return {

        "metrics":
            engine.get_metrics()

    }



# ----------------------------
# Events
# ----------------------------


@router.get("/events")
def events(
    engine:CollaborationEngine = Depends(get_engine)
):

    return {

        "events":
            engine.get_events()

    }




# ----------------------------
# Status
# ----------------------------


@router.get("/status")
def status(
    engine:CollaborationEngine = Depends(get_engine)
):


    return engine.summary()




# ----------------------------
# Review
# ----------------------------


@router.post("/review")
def review():

    return {

        "success":True,

        "message":
        "Reviewer ready"

    }



# ----------------------------
# Fix
# ----------------------------


@router.post("/fix")
def fix():

    return {

        "success":True,

        "message":
        "Fixer ready"

    }



# ----------------------------
# Run
# ----------------------------


@router.post("/run")
def run():

    return {

        "success":True,

        "message":
        "Executor ready"

    }