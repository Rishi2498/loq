from __future__ import annotations

from screeninfo import get_monitors


class MonitorManager:

    def monitors(self):

        return [

            {

                "x": m.x,

                "y": m.y,

                "width": m.width,

                "height": m.height,

                "primary": m.is_primary,

            }

            for m in get_monitors()

        ]

    # ----------------------------------------------------

    def primary(self):

        for monitor in get_monitors():

            if monitor.is_primary:

                return {

                    "width": monitor.width,

                    "height": monitor.height,

                }

        return None