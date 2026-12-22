"""Internal stdio runtime; clients always launch the public module instead."""


def serve_stdio(incoming, outgoing, *, handle, decode, encode, rpc_error, protocol, max_line):
    while line := incoming.readline(max_line + 1):
        try:
            if len(line) > max_line:
                while line and not line.endswith(b"\n"):
                    line = incoming.readline(max_line + 1)
                raise ValueError("Frame too large")
            message = decode(line.decode("utf-8"))
        except (ValueError, RecursionError):
            response = rpc_error(None, -32700, "Parse error")
        else:
            response = handle(message, protocol)
            if response and message.get("method") == "initialize" and "result" in response:
                protocol = response["result"]["protocolVersion"]
        if response is not None:
            outgoing.write(encode(response) + "\n")
            outgoing.flush()
