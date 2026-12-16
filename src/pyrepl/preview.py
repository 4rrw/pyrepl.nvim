import ast
import inspect
import sys
from argparse import ArgumentParser
from queue import Empty

from jupyter_client.blocking.client import BlockingKernelClient

REPLY_TIMEOUT_SECONDS = 5.0


def describe(value: object) -> str:
    """Return JSON with summary rows and a shortened repr of the value."""
    import json
    import reprlib
    from collections.abc import Sized

    value_type = type(value)
    package = value_type.__module__.split(".")[0]
    is_local_type = package in ("builtins", "__main__")
    type_name = (
        value_type.__qualname__
        if is_local_type
        else f"{package}.{value_type.__qualname__}"
    )
    summary = [["Type", type_name]]

    shape = getattr(value, "shape", None)
    dtype = getattr(value, "dtype", None)
    if shape is not None:
        summary.append(["Shape", str(shape)])
    if dtype is not None:
        summary.append(["Dtype", str(dtype)])
    if shape is None and isinstance(value, Sized):
        summary.append(["Length", str(len(value))])

    shortener = reprlib.Repr()
    shortener.maxlevel = 3
    shortener.maxlist = shortener.maxtuple = shortener.maxdict = 50
    shortener.maxset = shortener.maxfrozenset = shortener.maxdeque = 50
    shortener.maxstring = 2000
    shortener.maxlong = 200
    shortener.maxother = 20000

    return json.dumps({"summary": summary, "content": shortener.repr(value)})


def build_preview_expression(expression: str) -> str:
    """Wrap the expression so the kernel runs `describe` without new global names."""
    describe_source = inspect.getsource(describe)
    call_describe = f"namespace['describe'](({expression}))"
    return f"(lambda namespace: exec({describe_source!r}, namespace) or {call_describe})({{}})"


def request_preview(connection_file: str, expression: str) -> str:
    client = BlockingKernelClient(connection_file=connection_file)
    client.load_connection_file()
    client.start_channels(iopub=False, stdin=False, hb=False, control=False)

    try:
        user_expressions = {"preview": build_preview_expression(expression=expression)}
        request_id = client.execute(
            code="",
            silent=True,
            store_history=False,
            user_expressions=user_expressions,
        )
        while True:
            reply = client.get_shell_msg(timeout=REPLY_TIMEOUT_SECONDS)
            if reply["parent_header"].get("msg_id") == request_id:
                break
    except Empty:
        raise TimeoutError(
            f"kernel did not answer in {REPLY_TIMEOUT_SECONDS:g} s, it may be busy"
        ) from None
    finally:
        client.stop_channels()

    result = reply["content"]["user_expressions"]["preview"]
    if result["status"] != "ok":
        raise RuntimeError(f"{result['ename']}: {result['evalue']}")

    quoted_text = result["data"]["text/plain"]
    return ast.literal_eval(quoted_text)


def main() -> None:
    parser = ArgumentParser("Pyrepl variable preview.")
    parser.add_argument("connection_file")
    parser.add_argument("expression")
    arguments = parser.parse_args()

    try:
        preview = request_preview(
            connection_file=arguments.connection_file,
            expression=arguments.expression,
        )
    except (TimeoutError, RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)

    print(preview)


if __name__ == "__main__":
    main()
