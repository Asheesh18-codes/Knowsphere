const form = document.querySelector("#ask-form");
const questionInput = document.querySelector("#question");
const submitButton = document.querySelector("#submit-button");
const status = document.querySelector("#status");

const answerSection = document.querySelector("#answer-section");
const answerElement = document.querySelector("#answer");
const warningElement = document.querySelector("#citation-warning");

const sourcesSection = document.querySelector("#sources-section");
const sourcesElement = document.querySelector("#sources");

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const question = questionInput.value.trim();

  if (!question) {
    status.textContent = "Please enter a question.";
    return;
  }

  submitButton.disabled = true;
  status.textContent = "Searching documents and generating an answer...";

  answerSection.hidden = true;
  sourcesSection.hidden = true;
  warningElement.hidden = true;
  answerElement.textContent = "";
  sourcesElement.replaceChildren();

  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        question,
        top_k: 5,
      }),
    });

    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}.`);
    }

    const data = await response.json();

    answerElement.textContent = data.answer;
    answerSection.hidden = false;

    if (data.citation_warning) {
      warningElement.textContent = data.citation_warning;
      warningElement.hidden = false;
    }

    for (const source of data.sources) {
      const article = document.createElement("article");
      article.className = "source";

      const heading = document.createElement("h3");
      heading.textContent = `[${source.label}] ${source.filename} — ${source.heading}`;

      const passage = document.createElement("div");
      passage.className = "source-text";
      passage.textContent = source.text;

      article.append(heading, passage);
      sourcesElement.append(article);
    }

    if (data.sources.length > 0) {
      sourcesSection.hidden = false;
    }

    status.textContent = "Answer ready.";
  } catch (error) {
    console.error(error);
    status.textContent =
      "Could not generate an answer. Check that the backend is running and try again.";
  } finally {
    submitButton.disabled = false;
  }
});