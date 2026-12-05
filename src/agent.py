
import argparse
import json
import time

from langchain_ollama import ChatOllama

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    ToolMessage
)

from langgraph.graph import StateGraph, START, END

from src.config import (
    OLLAMA_MODEL,
    OLLAMA_BASE_URL,
    OUTPUT_DIR
)

from src.state import AgentState
from src.prompts import INVESTIGATION_PROMPT

from src.tools import (
    INVESTIGATION_TOOLS,
    get_jira_issue
)


MAX_ROUNDS = 7
MAX_TOOL_CALLS = 12
MAX_CONTEXT_CHARS = 32000

tool_map = {
    tool.name: tool
    for tool in INVESTIGATION_TOOLS
}


def build_agent():

    llm = ChatOllama(
        model=OLLAMA_MODEL,
        base_url=OLLAMA_BASE_URL,
        temperature=0,
        num_ctx=12288,
        num_predict=1024,
        reasoning=False,
        client_kwargs={"timeout": 180}
    )

    model = llm.bind_tools(INVESTIGATION_TOOLS)

    # NODE 1: Model-driven investigation

    def agent_node(state: AgentState):

        if state["rounds"] >= MAX_ROUNDS:
            return {"stop_reason": "model_round_limit"}

        if state["tool_calls"] >= MAX_TOOL_CALLS:
            return {"stop_reason": "tool_call_limit"}

        context_chars = sum(
            len(str(message.content))
            for message in state["messages"]
        )

        if context_chars >= MAX_CONTEXT_CHARS:
            return {"stop_reason": "context_budget"}

        started = time.perf_counter()

        print(
            f"\n[{state['requirement_id']}] "
            f"Model round {state['rounds'] + 1}",
            flush=True
        )

        try:
            response = model.invoke(state["messages"])

        except Exception as exc:

            return {
                "errors": state["errors"] + [
                    f"Model error: {exc}"
                ],
                "stop_reason": "model_error"
            }

        elapsed = time.perf_counter() - started

        usage = dict(state["usage"])

        response_usage = response.usage_metadata or {}

        for key in [
            "input_tokens",
            "output_tokens",
            "total_tokens"
        ]:
            usage[key] += response_usage.get(key, 0)

        event = {
            "type": "model_call",
            "round": state["rounds"] + 1,
            "duration_seconds": round(elapsed, 3),
            "usage": response_usage,
            "selected_tools": response.tool_calls
        }

        print(
            f"Selected tools: "
            f"{len(response.tool_calls)}",
            flush=True
        )

        print(
            f"Model time: {elapsed:.2f}s",
            flush=True
        )

        return {
            "messages": state["messages"] + [response],
            "rounds": state["rounds"] + 1,
            "usage": usage,
            "trace": state["trace"] + [event],
            "stop_reason": (
                "" if response.tool_calls
                else "model_finished"
            )
        }

    # NODE 2: Execute model-selected tools

    def tool_node(state: AgentState):

        response = state["messages"][-1]

        messages = list(state["messages"])
        evidence = dict(state["evidence"])
        trace = list(state["trace"])
        errors = list(state["errors"])

        count = state["tool_calls"]

        for call in response.tool_calls:

            name = call["name"]
            args = call["args"]

            started = time.perf_counter()

            print(
                f"Executing: {name} {args}",
                flush=True
            )

            cached = False

            try:

                if count >= MAX_TOOL_CALLS:
                    raise RuntimeError(
                        "Tool call budget exceeded"
                    )

                if name not in tool_map:
                    raise ValueError(
                        f"Unknown tool: {name}"
                    )

                count += 1

                # Avoid repeatedly retrieving
                # the same inspected ticket.
                identifier = str(
                    args.get("identifier", "")
                ).upper()

                previous = next(
                    (
                        item for item in evidence.values()
                        if identifier in {
                            item.get("source_id"),
                            item.get("jira_key")
                        }
                    ),
                    None
                )

                if (
                    name == "inspect_jira_record"
                    and previous is not None
                ):
                    result = previous
                    cached = True

                else:
                    raw = tool_map[name].invoke(args)
                    result = json.loads(raw)

                if "error" in result:
                    errors.append(
                        f"{name}: {result['error']}"
                    )

                elif name == "inspect_jira_record":

                    evidence[result["source_id"]] = result

            except Exception as exc:

                result = {"error": str(exc)}

                errors.append(
                    f"{name}: {exc}"
                )

            elapsed = time.perf_counter() - started

            trace.append({
                "type": "tool_call",
                "tool_call_id": call["id"],
                "tool": name,
                "arguments": args,
                "duration_seconds": round(elapsed, 3),
                "cached": cached,
                "result": result
            })

            messages.append(
                ToolMessage(
                    content=json.dumps(
                        result,
                        ensure_ascii=False
                    ),
                    tool_call_id=call["id"],
                    name=name
                )
            )

        return {
            "messages": messages,
            "evidence": evidence,
            "trace": trace,
            "errors": errors,
            "tool_calls": count
        }

    # Conditional routing

    def route_after_agent(state: AgentState):

        if state["stop_reason"]:
            return END

        response = state["messages"][-1]

        if getattr(response, "tool_calls", []):
            return "tools"

        return END

    # Build the LangGraph state machine

    graph = StateGraph(AgentState)

    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)

    graph.add_edge(START, "agent")

    graph.add_conditional_edges(
        "agent",
        route_after_agent,
        {
            "tools": "tools",
            END: END
        }
    )

    graph.add_edge("tools", "agent")

    return graph.compile()


def investigate(requirement_id, manifest):

    started = time.perf_counter()

    agent = build_agent()

    initial_state = {
        "requirement_id": requirement_id,

        "messages": [
            SystemMessage(
                content=INVESTIGATION_PROMPT
            ),
            HumanMessage(
                content=(
                    "Release manifest retrieved from Jira:\n"
                    + manifest["description"]
                    + "\n\nInvestigate requirement "
                    + requirement_id
                    + " using the Jira tools. "
                    "Begin by inspecting the requirement."
                )
            )
        ],

        "evidence": {},
        "trace": [],
        "errors": [],
        "rounds": 0,
        "tool_calls": 0,

        "usage": {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0
        },

        "stop_reason": ""
    }

    result = agent.invoke(
        initial_state,
        config={"recursion_limit": 40}
    )

    return {
        "requirement_id": requirement_id,
        "evidence": result["evidence"],
        "trace": result["trace"],
        "errors": result["errors"],
        "rounds": result["rounds"],
        "tool_calls": result["tool_calls"],
        "usage": result["usage"],
        "stop_reason": result["stop_reason"],
        "execution_seconds": round(
            time.perf_counter() - started, 3
        )
    }


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--requirement",
        required=True
    )

    args = parser.parse_args()

    manifest = json.loads(
        get_jira_issue.invoke({
            "identifier": "MANIFEST"
        })
    )

    if "error" in manifest:
        raise RuntimeError(manifest["error"])

    result = investigate(
        args.requirement,
        manifest
    )

    result["manifest_bootstrap"] = {
        "tool": "get_jira_issue",
        "identifier": "MANIFEST",
        "result": manifest
    }

    path = OUTPUT_DIR / (
        f"investigation_{args.requirement}.json"
    )

    path.write_text(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 50)
    print("INVESTIGATION FINISHED")
    print("=" * 50)

    print("Requirement:", args.requirement)
    print("Model rounds:", result["rounds"])
    print("Tool calls:", result["tool_calls"])

    print(
        "Records inspected:",
        list(result["evidence"].keys())
    )

    print("Errors:", result["errors"])
    print("Stop reason:", result["stop_reason"])
    print("Token usage:", result["usage"])
    print("Execution seconds:", result["execution_seconds"])
    print("Saved trace:", path)
