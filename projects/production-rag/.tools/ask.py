"""Ask a question through the rag/query_pdf workflow and print the run output."""
import asyncio
import json
import time
import urllib.request

import inngest
from dotenv import load_dotenv

load_dotenv(override=True)


async def send(question: str, top_k: int = 5) -> str:
    client = inngest.Inngest(app_id="rag_app", is_production=False)
    res = await client.send(
        inngest.Event(
            name="rag/query_pdf",
            data={"question": question, "top_k": top_k},
        )
    )
    return res[0]


def run_output(event_id: str, timeout: int = 300) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:8288/v1/events/{event_id}/runs", timeout=10
            ) as resp:
                runs = json.load(resp).get("data", [])
        except Exception as exc:  # pragma: no cover
            print(f"poll error: {exc}")
            continue
        if not runs:
            continue
        run = runs[0]
        status = run.get("status")
        output = run.get("output")
        if output is not None:
            return {"status": status, "output": output, "run_id": run.get("run_id")}
        if status in ("Failed", "Cancelled", "Completed") and run.get("ended_at"):
            return {"status": status, "output": output, "run_id": run.get("run_id")}
    return {"status": "timeout", "output": None}


async def main() -> None:
    question = input("question: ").strip() or "What code activates the Global Widgets API?"
    top_k = int(input("top_k [5]: ").strip() or "5")
    event_id = await send(question, top_k)
    print(f"event: {event_id}")
    result = run_output(event_id)
    print(json.dumps(result, indent=2, default=str))


asyncio.run(main())