const form = document.querySelector("#ask-form");
const questionInput = document.querySelector("#question");
const submitButton = document.querySelector("#submit-button");
const status = document.querySelector("#status");

const answerSection = document.querySelector("#answer-section");
const answerElement = document.querySelector("#answer");
const warningElement = document.querySelector("#citation-warning");

const sourcesSection = document.querySelector("#sources-section");
const sourcesElement = document.querySelector("#sources");

const scopeDocuments = document.querySelector("#scope-documents");
const scopeStatus = document.querySelector("#scope-status");
const scopeDocumentList = document.querySelector("#scope-document-list");

const selectedDocuments = new Set();
let availableDocumentNames = null;

function updateScopeVisibility() {
  const mode = document.querySelector(
    'input[name="search-scope"]:checked'
  ).value;

  scopeDocuments.hidden = mode !== "selected";
}

document.querySelectorAll('input[name="search-scope"]').forEach((radio) => {
  radio.addEventListener("change", updateScopeVisibility);
});

function renderScopeDocuments(documents) {
  availableDocumentNames = new Set(
    documents.map((document) => document.filename)
  );

  scopeDocumentList.replaceChildren();

  // Keep missing selections visible so the scope never changes silently.
  const names = new Set([
    ...availableDocumentNames,
    ...selectedDocuments,
  ]);

  if (names.size === 0) {
    scopeStatus.textContent = "No documents are available.";
    return;
  }

  scopeStatus.textContent =
    "Choose one or more documents. Missing documents must be unchecked.";

  for (const name of [...names].sort()) {
    const label = document.createElement("label");
    label.className = "scope-option";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = name;
    checkbox.checked = selectedDocuments.has(name);

    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        selectedDocuments.add(name);
      } else {
        selectedDocuments.delete(name);

        // Remove a missing document from the displayed list once unchecked.
        if (!availableDocumentNames.has(name)) {
          label.remove();
        }
      }
    });

    const text = document.createElement("span");
    text.textContent = availableDocumentNames.has(name)
      ? name
      : `${name} (no longer available)`;

    label.append(checkbox, text);
    scopeDocumentList.append(label);
  }
}

function renderAnswerWithCitations(answer, sources) {
  answerElement.replaceChildren();

  // Only make labels clickable when the API returned a matching source.
  const sourceLabels = new Set(sources.map((source) => source.label));

  // Matches [S1] as well as grouped citations such as [S1, S3].
  const citationPattern = /\[\s*(S\d+(?:\s*,\s*S\d+)*)\s*\]/g;
  let lastIndex = 0;

  for (const match of answer.matchAll(citationPattern)) {
    // Preserve the ordinary answer text before the citation.
    answerElement.append(document.createTextNode(
      answer.slice(lastIndex, match.index)
    ));

    const labels = match[1].split(",").map((label) => label.trim());

    answerElement.append(document.createTextNode("["));

    labels.forEach((label, index) => {
      if (index > 0) {
        answerElement.append(document.createTextNode(", "));
      }

      if (sourceLabels.has(label)) {
        const link = document.createElement("a");
        link.href = `#source-${label}`;
        link.textContent = label;
        link.className = "citation-link";
        link.setAttribute("aria-label", `Go to source ${label}`);
        answerElement.append(link);
      } else {
        // Leave unknown labels as text so they don't link to a missing source.
        answerElement.append(document.createTextNode(label));
      }
    });

    answerElement.append(document.createTextNode("]"));
    lastIndex = match.index + match[0].length;
  }

  // Preserve any remaining text after the last citation.
  answerElement.append(document.createTextNode(answer.slice(lastIndex)));
}


form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const question = questionInput.value.trim();

  if (!question) {
    status.textContent = "Please enter a question.";
    return;
  }
  const mode = document.querySelector(
    'input[name="search-scope"]:checked'
  ).value;

  const requestBody = {
    question,
    top_k: 5,
  };

  if (mode === "selected") {
    if (availableDocumentNames === null) {
      status.textContent =
        "The document list is unavailable. Refresh and try again.";
      return;
    }

    const filenames = [...selectedDocuments];

    if (filenames.length === 0) {
      status.textContent = "Choose at least one document.";
      return;
    }

    const missing = filenames.filter(
      (name) => !availableDocumentNames.has(name)
    );

    if (missing.length > 0) {
      status.textContent =
        `Uncheck unavailable documents: ${missing.join(", ")}`;
      return;
    }

    requestBody.document_filenames = filenames;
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
      body: JSON.stringify(requestBody),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      const detail = errorData.detail;

      if (detail && typeof detail === "object" && detail.message) {
        const filenames = Array.isArray(detail.filenames)
          ? ` ${detail.filenames.join(", ")}`
          : "";

        throw new Error(detail.message + filenames);
      }

      throw new Error(`Request failed with status ${response.status}.`);
    }

    const data = await response.json();

    renderAnswerWithCitations(data.answer, data.sources);
    answerSection.hidden = false;

    if (data.citation_warning) {
      warningElement.textContent = data.citation_warning;
      warningElement.hidden = false;
    }

    for (const source of data.sources) {
      const article = document.createElement("article");
      article.className = "source";
      article.id = `source-${source.label}`;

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
    status.textContent = `Could not generate an answer: ${error.message}`;
  } finally {
    submitButton.disabled = false;
  }
});

async function loadDocuments() {
  const list = document.querySelector("#documents-list");
  const status = document.querySelector("#documents-status");

  list.replaceChildren();
  status.textContent = "Loading documents...";

  try {
    const response = await fetch("/documents");

    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}.`);
    }

    const data = await response.json();
    renderScopeDocuments(data.documents);

    if (data.documents.length === 0) {
      status.textContent = "No Markdown documents found.";
      return;
    }

    for (const document of data.documents) {
      const item = window.document.createElement("li");

      const filename = window.document.createElement("span");
      filename.textContent = document.filename;

      const button = window.document.createElement("button");
      button.type = "button";
      button.textContent = "Delete";
      button.className = "delete-button";
      button.setAttribute("aria-label", `Delete ${document.filename}`);

      button.addEventListener("click", async () => {
        const confirmed = window.confirm(
          `Delete ${document.filename} from the active knowledge base and search index?`
        );

        if (!confirmed) {
          return;
        }

        button.disabled = true;
        status.textContent = `Deleting ${document.filename}...`;

        try {
          const response = await fetch(
            `/documents/${encodeURIComponent(document.filename)}`,
            { method: "DELETE" }
          );

          const result = await response.json();

          if (!response.ok) {
            throw new Error(result.detail || "Deletion failed.");
          }
          
          if (selectedPreviewFilename === document.filename) {
            closeDocumentPreview();
          }
          
          await loadDocuments();
          await loadIndexHealth();
          status.textContent =
            `Deleted ${result.filename}; removed ${result.chunks_removed} chunks.`;
          } catch (error) {
            status.textContent = `Deletion failed: ${error.message}`;
            button.disabled = false;
          }
        });

        const viewButton = window.document.createElement("button");
        viewButton.type = "button";
        viewButton.textContent = "View";
        viewButton.setAttribute("aria-label", `View ${document.filename}`);

        viewButton.addEventListener("click", () => {
          showDocumentPreview(document.filename);
        });

        const actions = window.document.createElement("span");
        actions.append(viewButton, button);

        item.append(filename, actions);
        list.append(item);
      }

    status.textContent = `${data.documents.length} documents found.`;
  } catch (error) {
    availableDocumentNames = null;
    scopeStatus.textContent =
      "Could not load documents. Refresh the page and try again.";
    console.error(error);
    status.textContent = "Could not load the document list.";
  }
}

loadDocuments();

const uploadForm = document.querySelector("#upload-form");
const fileInput = document.querySelector("#document-file");
const uploadButton = document.querySelector("#upload-button");
const uploadStatus = document.querySelector("#upload-status");

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const file = fileInput.files[0];

  if (!file) {
    uploadStatus.textContent = "Choose a Markdown file first.";
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  uploadButton.disabled = true;
  uploadStatus.textContent = "Uploading and indexing the document...";

  try {
    const response = await fetch("/documents/upload", {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Upload failed.");
    }

    uploadStatus.textContent =
      `${data.filename} is ready. Added ${data.chunks_added} chunks.`;

    uploadForm.reset();
    await loadDocuments();
    await loadIndexHealth();
  } catch (error) {
    uploadStatus.textContent = `Upload failed: ${error.message}`;
  } finally {
    uploadButton.disabled = false;
  }
});

const indexHealthStatus = document.querySelector("#index-health-status");
const indexHealthCounts = document.querySelector("#index-health-counts");
const indexHealthIssues = document.querySelector("#index-health-issues");
const refreshIndexHealthButton = document.querySelector(
  "#refresh-index-health"
);

function addHealthIssueList(title, items) {
  if (items.length === 0) {
    return;
  }

  const heading = document.createElement("h3");
  heading.textContent = title;

  const list = document.createElement("ul");

  for (const item of items) {
    const entry = document.createElement("li");

    if (typeof item === "object" && item !== null) {
      entry.textContent = `Chunk ${item.position}: ${item.problem}`;
    } else {
      entry.textContent = item;
    }

    list.append(entry);
  }

  indexHealthIssues.append(heading, list);
}

async function loadIndexHealth() {
  refreshIndexHealthButton.disabled = true;
  indexHealthStatus.textContent = "Checking index health...";
  indexHealthCounts.textContent = "";
  indexHealthIssues.replaceChildren();

  try {
    const response = await fetch("/index/health", {
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error(`Health check failed: ${response.status}`);
    }

    const report = await response.json();

    indexHealthStatus.textContent = report.healthy
      ? "Healthy: no checked issues found."
      : "Issues found. Review the details below.";

    indexHealthCounts.textContent =
      `${report.document_count} documents; ` +
      `${report.chunk_count} indexed chunks.`;

    addHealthIssueList(
      "Documents without indexed chunks",
      report.documents_without_chunks
    );

    addHealthIssueList(
      "Indexed filenames without a document",
      report.missing_documents
    );

    addHealthIssueList(
      "Duplicate chunk IDs",
      report.duplicate_chunk_ids
    );

    addHealthIssueList(
      "Invalid chunk metadata",
      report.invalid_chunks
    );
  } catch (error) {
    console.error(error);
    indexHealthStatus.textContent =
      "Could not check index health. Check the server and index, then retry.";
  } finally {
    refreshIndexHealthButton.disabled = false;
  }
}

refreshIndexHealthButton.addEventListener("click", loadIndexHealth);

loadIndexHealth();

const preview = document.querySelector("#document-preview");
const previewTitle = document.querySelector("#preview-title");
const previewFilename = document.querySelector("#preview-filename");
const previewCount = document.querySelector("#preview-count");
const previewHeadings = document.querySelector("#preview-headings");
const previewContent = document.querySelector("#preview-content");
const previewStatus = document.querySelector("#preview-status");
const closePreviewButton = document.querySelector("#close-preview");

let previewRequestNumber = 0;
let selectedPreviewFilename = null;

async function showDocumentPreview(filename) {
  const requestNumber = ++previewRequestNumber;

  selectedPreviewFilename = filename;
  preview.hidden = true;
  previewStatus.textContent = `Loading ${filename}...`;

  try {
    const response = await fetch(
      `/documents/${encodeURIComponent(filename)}`,
      { cache: "no-store" }
    );

    if (!response.ok) {
      throw new Error(`Request failed: ${response.status}`);
    }

    const data = await response.json();

    // Ignore an older request if the user selected another document.
    if (requestNumber !== previewRequestNumber) {
      return;
    }

    previewTitle.textContent = data.title;
    previewFilename.textContent = data.filename;
    previewCount.textContent = `${data.chunk_count} indexed chunks`;
    previewContent.textContent = data.content;

    previewHeadings.replaceChildren();

    if (data.indexed_headings.length === 0) {
      const item = document.createElement("li");
      item.textContent = "No indexed headings found.";
      previewHeadings.append(item);
    } else {
      for (const heading of data.indexed_headings) {
        const item = document.createElement("li");
        item.textContent = heading || "(Untitled section)";
        previewHeadings.append(item);
      }
    }

    preview.hidden = false;
    previewStatus.textContent = "";
  } catch (error) {
    if (requestNumber !== previewRequestNumber) {
      return;
    }

    console.error(error);
    selectedPreviewFilename = null;
    previewStatus.textContent =
      "Could not load this document. It may have been removed, or the index may be unavailable.";
  }
}

function closeDocumentPreview() {
  // Invalidate any request that is still loading.
  previewRequestNumber += 1;
  selectedPreviewFilename = null;
  preview.hidden = true;
  previewStatus.textContent = "";
}

closePreviewButton.addEventListener("click", closeDocumentPreview);
