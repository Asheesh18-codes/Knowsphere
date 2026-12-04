from app.citation_placement import find_uncited_units


def test_finds_uncited_intro_and_list_item():
    answer = (
        "The notes describe two checks.\n\n"
        "- First claim. [S1]\n"
        "- Second claim.\n\n"
        "Final claim. [S1]"
    )

    warnings = find_uncited_units(answer)

    assert warnings == [
        "The notes describe two checks.",
        "- Second claim.",
    ]


def test_accepts_citation_on_following_line():
    answer = "- A supported claim.\n  [S1]"

    assert find_uncited_units(answer) == []


def test_accepts_grouped_and_alternate_brackets():
    answer = "A claim. 【S1, S2】"

    assert find_uncited_units(answer) == []


def test_ignores_fenced_code_contents():
    answer = (
        "An example: [S1]\n\n"
        "```sql\n"
        "SELECT * FROM documents;\n"
        "```\n"
    )

    assert find_uncited_units(answer) == []


def test_ignores_reviewed_transition_before_list():
    answer = "Here's the distinction:\n\n- A claim. [S1]"

    assert find_uncited_units(answer) == []


def test_still_warns_on_factual_colon_introduction():
    answer = (
        "Cosine similarity and Euclidean distance are two different ways "
        "to compare vectors:\n\n- A claim. [S1]"
    )

    assert find_uncited_units(answer) == [
        "Cosine similarity and Euclidean distance are two different ways "
        "to compare vectors:"
    ]


def test_uncited_introductory_factual_sentence_still_warned():
    answer = (
        "The checklist treats relevance and citation correctness as separate checks."
        "\n\n- Relevance addresses the question. [S1]"
    )
    assert len(find_uncited_units(answer)) == 1


def test_transition_pattern_without_following_list_is_not_suppressed():
    assert find_uncited_units("Here's the distinction:") == ["Here's the distinction:"]


def test_reviewed_transitions_do_not_hide_uncited_list_items():
    intros = [
        "After a document is split into chunks, the pipeline should:",
        "The metadata that should be stored alongside each embedding includes:",
        "When comparing query benchmarks, check the following:",
    ]
    for intro in intros:
        assert find_uncited_units(intro + "\n\n- Uncited item.") == [
            "- Uncited item."
        ]