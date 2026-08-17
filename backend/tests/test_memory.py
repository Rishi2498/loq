from models.repository_memory import RepositoryMemory


def test_memory():

    memory = RepositoryMemory()

    memory.store(

        "calculator",

        {

            "answer": "done",

        },

    )

    result = memory.search("calculator")

    assert result is not None