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


def test_warns_on_non_factual_transition_too():
    # This documents a known limitation of the formatting heuristic.
    answer = "Here's the distinction:\n\n- A claim. [S1]"

    assert find_uncited_units(answer) == ["Here's the distinction:"]