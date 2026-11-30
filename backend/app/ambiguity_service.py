from urllib import response

from app.answer_service import ANSWER_MODEL


def classify_question(client, question: str) -> str:
    """Classify whether a question needs context before a specific answer."""
    if not question.strip():
        raise ValueError("Question cannot be empty.")

    response = client.chat.completions.create(
        model=ANSWER_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Classify the user's question. Respond with exactly one "
                    "word: CLEAR or AMBIGUOUS. "
                    "Use AMBIGUOUS when the user asks what action to take "
                    "or for a specific recommendation but omits essential "
                    "context needed to choose that action. "
                    "Use CLEAR for a self-contained factual question, even if "
                    "you do not know its answer. "
                    "Do not answer the question."
                ),
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        temperature=0,
        max_completion_tokens=500,
    )

    content = response.choices[0].message.content
    classification = (content or "").strip().upper()

    if classification not in {"CLEAR", "AMBIGUOUS"}:
        raise ValueError(
            "The ambiguity check returned an unexpected response. "
            "No answer was generated."
        )

    return classification