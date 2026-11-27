import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.answer_service import generate_answer
from app.embedding_service import load_embedding_model
from app.search_service import load_embedded_chunks, search_chunks


def main():
    parser = argparse.ArgumentParser(
        description="Ask a question about your KnowSphere documents."
    )
    parser.add_argument("question", help="The question to answer.")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if not args.question.strip():
        parser.error("The question cannot be empty.")

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    load_dotenv(Path(__file__).resolve().parent / ".env")
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit(
            "GROQ_API_KEY is not set in this PowerShell session."
            " Please set it or add it to a .env file."
        )

    print("Loading chunks and embedding model...")
    chunks = load_embedded_chunks()
    model = load_embedding_model()

    print("Retrieving passages...")
    results = search_chunks(args.question, model, chunks, top_k=args.top_k)

    print("Generating answer with Groq...\n")
    client = Groq()
    output = generate_answer(client, args.question, results)

    print("ANSWER")
    print(output["answer"])

    if output["citation_warning"]:
        print(f"\nCitation warning: {output['citation_warning']}")

    print("\nRETRIEVED SOURCES")
    for source in output["sources"]:
        print(
            f"\n[{source['label']}] {source['filename']} "
            f"— {source['heading']}"
        )
        print(f"Chunk ID: {source['chunk_id']}")
        print(f"Similarity: {source['score']:.4f}")
        print(source["text"])


if __name__ == "__main__":
    main()