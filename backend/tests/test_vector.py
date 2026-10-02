from pathlib import Path
from services.service_container import ServiceContainer


def test_vector_retrieval():
    workspace = Path.cwd()        # backend folder

    services = ServiceContainer(workspace)

    print("Count:", services.vector_store.count())

    memory = services.memory_retriever.build_memory_package(
        "Create login API"
    )

    print(memory)

    context = services.repository_context.build_prompt(
        "PlannerAgent",
        memory,
        "Create login API"
    )

    print(context)
    assert memory is not None
