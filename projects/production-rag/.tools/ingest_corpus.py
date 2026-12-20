"""Send rag/ingest_pdf events for every PDF under data/corpus (like the UI does)."""
import asyncio
from pathlib import Path

import inngest
from dotenv import load_dotenv

load_dotenv(override=True)

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"


async def main() -> None:
    client = inngest.Inngest(app_id="rag_app", is_production=False)
    ids = []
    for pdf in sorted(CORPUS.glob("*.pdf")):
        res = await client.send(
            inngest.Event(
                name="rag/ingest_pdf",
                data={"pdf-path": str(pdf.resolve()), "source-id": pdf.name},
            )
        )
        ids.extend(res)
        print(f"sent {pdf.name} -> {res}")
    print("event ids:", ids)


asyncio.run(main())