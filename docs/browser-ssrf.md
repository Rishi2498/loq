# Browser tool SSRF protection

Applies to `backend/assistant/tools/browser_tools.py`.

## What is enforced
- Only `http`/`https`; no embedded credentials.
- `localhost`, `*.localhost`, `*.local`, `*.internal`, `*.localdomain`, `*.home.arpa` rejected.
- Every URL the browser requests is checked by a context-wide Playwright route
  (`context.route("**/*")`): the initial navigation, every redirect hop,
  subresources, and later navigations from clicks/form submits. Blocked requests
  are aborted, not merely logged.
- Hostnames are resolved; every returned address must be globally routable
  (loopback, private, link-local/metadata, CGNAT, reserved, multicast and
  IPv4-mapped forms of these are rejected). Unresolvable hosts fail closed.
  This also catches decimal/hex/octal IP spellings.
- Service workers are blocked. `data:`, `blob:` and `about:` URLs are allowed
  because they make no network request.

## Known gaps (not mitigated)
1. **DNS rebinding (time-of-check/time-of-use).** The guard resolves a name,
   then Chromium resolves it again. A hostile DNS server can return a public
   address to the guard and a private one to the browser. Closing this needs
   the browser to connect to the address that was validated (e.g. an egress
   proxy that pins resolved IPs, or network-level egress rules blocking
   private ranges for the browser process).
2. **WebSockets.** Playwright's `context.route` does not intercept WebSocket
   connections, so a page can open `ws://`/`wss://` to internal hosts. Needs
   `route_web_socket` (newer Playwright) or network-level egress filtering.
3. Other non-HTTP browser features are not individually audited.

Until gaps 1 and 2 are closed, run the browser on a host/network that cannot
reach internal services.

## Tests
`backend/tests/test_browser_ssrf.py` includes tests against a real Chromium and a
local server that assert the server receives no request.
