import ast
import inspect
import sys
from argparse import ArgumentParser
from queue import Empty
from types import FunctionType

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


def debugpy_port() -> int:
    """Start debugpy in the kernel once and return its port."""
    import debugpy  # noqa: T100
    from IPython import get_ipython

    shell = get_ipython()
    if not hasattr(shell, "pyrepl_debugpy_port"):
        _, shell.pyrepl_debugpy_port = debugpy.listen(("127.0.0.1", 0))  # noqa: T100
    return shell.pyrepl_debugpy_port


def register_cell_magic() -> None:
    """Add `%%pyrepl_cell <line> <path>`, which runs a cell as lines of a file."""
    import ast

    from IPython import get_ipython

    shell = get_ipython()

    def run(cell: str, first_line: int, path: str) -> object:
        __tracebackhide__ = True
        padding = "\n" * (first_line - 1)
        module = ast.parse(padding + shell.transform_cell(cell), filename=path)
        last_statement = module.body[-1] if module.body else None
        is_quiet = cell.rstrip().endswith(";")
        if not isinstance(last_statement, ast.Expr) or is_quiet:
            shell.ex(compile(module, path, "exec"))
            return None

        module.body.pop()
        shell.ex(compile(module, path, "exec"))
        return shell.ev(compile(ast.Expression(last_statement.value), path, "eval"))

    def pyrepl_cell(line: str, cell: str) -> object:
        __tracebackhide__ = True
        first_line, path = line.split(" ", 1)
        try:
            return run(cell=cell, first_line=int(first_line), path=path)
        except Exception:  # noqa: BLE001
            shell.showtraceback()
            return None

    shell.register_magic_function(pyrepl_cell, magic_kind="cell")


def kernel_call(function: FunctionType, argument: str = "") -> str:
    """Return an expression that runs `function` in the kernel without new global names."""
    source = inspect.getsource(function)
    call = f"namespace[{function.__name__!r}]({argument})"
    return f"(lambda namespace: exec({source!r}, namespace) or {call})({{}})"


def evaluate(connection_file: str, expression: str) -> object:
    client = BlockingKernelClient(connection_file=connection_file)
    client.load_connection_file()
    client.start_channels(iopub=False, stdin=False, hb=False, control=False)

    try:
        request_id = client.execute(
            code="",
            silent=True,
            store_history=False,
            user_expressions={"result": expression},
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

    result = reply["content"]["user_expressions"]["result"]
    if result["status"] != "ok":
        raise RuntimeError(f"{result['ename']}: {result['evalue']}")

    return ast.literal_eval(result["data"]["text/plain"])


def main() -> None:
    parser = ArgumentParser("Pyrepl kernel bridge.")
    parser.add_argument("connection_file")
    parser.add_argument("command", choices=["preview", "debug-port"])
    parser.add_argument("expression", nargs="?", default="None")
    arguments = parser.parse_args()

    expressions = {
        "preview": kernel_call(function=describe, argument=f"({arguments.expression})"),
        "debug-port": kernel_call(function=debugpy_port),
    }

    try:
        result = evaluate(
            connection_file=arguments.connection_file,
            expression=expressions[arguments.command],
        )
    except (TimeoutError, RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)

    print(result)


if __name__ == "__main__":
    main()
