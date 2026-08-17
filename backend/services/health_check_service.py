from __future__ import annotations

import time

import requests

from models.process_info import ProcessInfo


class HealthCheckService:

    """
    Checks if a server is alive.
    """

    # ----------------------------------------------------

    @staticmethod
    def wait_until_ready(

        process: ProcessInfo,

        url: str,

        timeout: int = 60,

    ) -> bool:

        start = time.time()

        while time.time() - start < timeout:

            if process.process.poll() is not None:

                return False

            try:

                response = requests.get(

                    url,

                    timeout=2,

                )

                if response.status_code < 500:

                    return True

            except Exception:

                pass

            time.sleep(1)

        return False

    # ----------------------------------------------------

    @staticmethod
    def check(

        url: str,

    ) -> bool:

        try:

            response = requests.get(

                url,

                timeout=5,

            )

            return response.status_code < 500

        except Exception:

            return False

    # ----------------------------------------------------

    @staticmethod
    def wait_for_shutdown(

        process: ProcessInfo,

        timeout: int = 20,

    ) -> bool:

        start = time.time()

        while time.time() - start < timeout:

            if process.process.poll() is not None:

                return True

            time.sleep(1)

        return False