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
                    "Classify the user's question. Respond with exactly one word: "
                    "CLEAR or AMBIGUOUS. "

                    "Use CLEAR when the question specifies what information to look for, "
                    "including questions about examples, definitions, troubleshooting, "
                    "evaluation, or facts in the user's documents. The question can be "
                    "CLEAR even if the answer is unknown or absent from the documents. "

                    "Use AMBIGUOUS only when the user requests a specific action or "
                    "recommendation and essential context about their situation or goal "
                    "is missing, so a specific recommendation would require an assumption. "

                    "Do not classify a question as ambiguous merely because you have not "
                    "seen the documents. Do not answer the question."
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