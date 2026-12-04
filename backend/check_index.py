from app.index_consistency import check_index_consistency


def print_items(title: str, items: list) -> None:
    print(f"\n{title}")

    if not items:
        print("  None")
        return

    for item in items:
        print(f"  - {item}")


def main() -> int:
    try:
        report = check_index_consistency()
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Unable to check index: {error}")
        return 2

    print("INDEX CONSISTENCY REPORT")
    print(f"Status: {'HEALTHY' if report['healthy'] else 'ISSUES FOUND'}")
    print(f"Documents: {report['document_count']}")
    print(f"Indexed chunks: {report['chunk_count']}")

    print_items(
        "Documents without indexed chunks:",
        report["documents_without_chunks"],
    )
    print_items(
        "Indexed filenames with no matching document:",
        report["missing_documents"],
    )
    print_items(
        "Duplicate chunk IDs:",
        report["duplicate_chunk_ids"],
    )
    print_items(
        "Invalid chunk metadata:",
        report["invalid_chunks"],
    )

    return 0 if report["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())