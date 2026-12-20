"""Trigger rag/ingest_pdf exactly like streamlit_app.py does (SDK event send)."""
import asyncio
import inngest
from dotenv import load_dotenv

load_dotenv(override=True)

client = inngest.Inngest(app_id="rag_app", is_production=False)


async def main() -> None:
    res = await client.send(
        inngest.Event(
            name="rag/ingest_pdf",
            data={
                "pdf-path": r"D:\AI-Projects\Production Rag\sample_doc.pdf",
                "source-id": "doc",
            },
        )
    )
    print(res)


asyncio.run(main())