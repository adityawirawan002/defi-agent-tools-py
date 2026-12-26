"""Lazy optional framework adapters for OpenAI Agents SDK, LangChain, CrewAI & AutoGen.

Importing `defi_agent_tools` never imports third-party frameworks. Each adapter
imports its target library only when called and raises a clear, actionable
`ImportError` if the optional framework is not installed.
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from .tools import TOOL_FUNCTIONS, TOOL_SPECS


def _select_specs(tool_names: Iterable[str] | None = None) -> list[dict[str, Any]]:
    if tool_names is None:
        return list(TOOL_SPECS)
    requested = list(tool_names)
    by_name = {spec["name"]: spec for spec in TOOL_SPECS}
    missing = [name for name in requested if name not in by_name]
    if missing:
        valid = ", ".join(sorted(by_name))
        raise ValueError(
            f"Unknown tool name(s): {', '.join(missing)}. Available tools: {valid}"
        )
    return [by_name[name] for name in requested]


def as_openai_tools(tool_names: Iterable[str] | None = None) -> list[Any]:
    """Wrap selected DeFi tools for the OpenAI Agents SDK (`openai-agents`).

    For zero-dependency raw OpenAI Chat Completions / Responses function calling,
    use `OPENAI_TOOL_SCHEMAS` and `dispatch_tool()` directly.
    """
    try:
        from agents import function_tool  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "OpenAI Agents SDK is not installed. Install it with: "
            "pip install 'defi-agent-tools[openai]' (or `pip install openai-agents`). "
            "For zero-dependency OpenAI function calling, use OPENAI_TOOL_SCHEMAS + dispatch_tool()."
        ) from exc

    specs = _select_specs(tool_names)
    return [function_tool(TOOL_FUNCTIONS[spec["name"]]) for spec in specs]


def as_langchain_tools(tool_names: Iterable[str] | None = None) -> list[Any]:
    """Wrap selected DeFi tools as LangChain `StructuredTool` instances."""
    structured_tool_cls: Any = None
    try:
        from langchain_core.tools import StructuredTool  # type: ignore[import-not-found]

        structured_tool_cls = StructuredTool
    except ImportError:
        try:
            from langchain.tools import StructuredTool  # type: ignore[import-not-found]

            structured_tool_cls = StructuredTool
        except ImportError as exc:
            raise ImportError(
                "LangChain is not installed. Install it with: "
                "pip install 'defi-agent-tools[langchain]' (or `pip install langchain-core`)."
            ) from exc

    specs = _select_specs(tool_names)
    tools: list[Any] = []
    for spec in specs:
        fn = TOOL_FUNCTIONS[spec["name"]]
        tools.append(
            structured_tool_cls.from_function(
                func=fn,
                name=spec["name"],
                description=spec["description"],
            )
        )
    return tools


def as_crewai_tools(tool_names: Iterable[str] | None = None) -> list[Any]:
    """Wrap selected DeFi tools for CrewAI (`crewai.tools`)."""
    crewai_tool_decorator: Any = None
    crewai_base_tool: Any = None
    try:
        from crewai.tools import tool as crewai_tool_decorator  # type: ignore[import-not-found]
    except ImportError:
        try:
            from crewai.tools import BaseTool as crewai_base_tool  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "CrewAI is not installed. Install it with: "
                "pip install 'defi-agent-tools[crewai]' (or `pip install crewai`)."
            ) from exc

    specs = _select_specs(tool_names)
    wrapped: list[Any] = []
    for spec in specs:
        fn = TOOL_FUNCTIONS[spec["name"]]
        if crewai_tool_decorator is not None:
            wrapped.append(crewai_tool_decorator(spec["name"])(fn))
        else:
            # Fallback when only BaseTool is exported by crewai.tools
            def _make_tool(tool_fn: Any, tool_name: str, tool_desc: str) -> Any:
                class _CrewDeFiTool(crewai_base_tool):  # type: ignore[valid-type,misc]
                    name: str = tool_name
                    description: str = tool_desc

                    def _run(self, **kwargs: Any) -> str:
                        return json.dumps(tool_fn(**kwargs))

                return _CrewDeFiTool()

            wrapped.append(_make_tool(fn, spec["name"], spec["description"]))
    return wrapped


def as_autogen_tools(tool_names: Iterable[str] | None = None) -> list[Any]:
    """Wrap selected DeFi tools for Microsoft AutoGen (`autogen_core.tools.FunctionTool`)."""
    function_tool_cls: Any = None
    try:
        from autogen_core.tools import FunctionTool  # type: ignore[import-not-found]

        function_tool_cls = FunctionTool
    except ImportError:
        try:
            from autogen.tools import FunctionTool  # type: ignore[import-not-found]

            function_tool_cls = FunctionTool
        except ImportError as exc:
            raise ImportError(
                "AutoGen is not installed. Install it with: "
                "pip install 'defi-agent-tools[autogen]' (or `pip install autogen-core`)."
            ) from exc

    specs = _select_specs(tool_names)
    tools: list[Any] = []
    for spec in specs:
        fn = TOOL_FUNCTIONS[spec["name"]]
        try:
            tools.append(
                function_tool_cls(
                    fn,
                    description=spec["description"],
                    name=spec["name"],
                )
            )
        except TypeError:
            tools.append(function_tool_cls(fn, description=spec["description"]))
    return tools
