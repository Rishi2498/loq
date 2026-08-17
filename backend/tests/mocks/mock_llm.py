class MockLLM:

    def planner(
        self,
        *args,
        **kwargs,
    ):

        return {

            "message": {

                "content":
"""
{
    "phases":[]
}
"""

            }

        }

    def coder(
        self,
        *args,
        **kwargs,
    ):

        return {

            "message": {

                "content":
"""
===== main.py =====
print("Hello")
"""

            }

        }

    def reviewer(
        self,
        *args,
        **kwargs,
    ):

        return {

            "message": {

                "content":
"""
{
    "issues":[]
}
"""

            }

        }

    def invoke(
        self,
        *args,
        **kwargs,
    ):

        return {

            "message": {

                "content":""

            }

        }