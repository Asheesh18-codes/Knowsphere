import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.ambiguity_service import classify_question
from app.answer_service import generate_answer
from app.embedding_service import load_embedding_model
from app.search_service import load_embedded_chunks, search_chunks
from app.grounding_service import review_grounding


def main():
    parser = argparse.ArgumentParser(
        description="Ask KnowSphere with an ambiguity check."
    )
    parser.add_argument("question")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if not args.question.strip():
        parser.error("The question cannot be empty.")

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    load_dotenv(Path(__file__).resolve().parent / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    client = Groq()

    print("Checking whether the question needs clarification...")
    classification = classify_question(client, args.question)
    print(f"Classification: {classification}")

    if classification == "AMBIGUOUS":
        print("\nANSWER")
        print(
            "Could you share more context about your current setup, "
            "your goal, and the problem you are trying to solve?"
        )
        return

    print("Loading chunks and embedding model...")
    chunks = load_embedded_chunks()
    model = load_embedding_model()

    print("Retrieving passages...")
    results = search_chunks(
        args.question,
        model,
        chunks,
        top_k=args.top_k,
    )

    print("Generating answer with Groq...\n")
    output = generate_answer(client, args.question, results)
    print("Reviewing answer grounding...")
    try:
        grounding_status = review_grounding(
            client,
            output["answer"],
            output["sources"],
        )
    except ValueError:
        grounding_status = "REVIEW_FAILED"

    print(f"Grounding status: {grounding_status}")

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
        print(source["text"])


if __name__ == "__main__":
    main()