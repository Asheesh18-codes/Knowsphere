import { test, expect, type Page } from "@playwright/test";

const workspaceId = "44444444-4444-4444-8444-444444444444";
const conversationId = "11111111-1111-4111-8111-111111111111";

async function setWorkspace(page: Page) {
  await page.addInitScript(
    ({ id }) => {
      sessionStorage.setItem("knowsphere-workspace-id", id);
    },
    { id: workspaceId },
  );
}

test("creates a conversation, follows up, and reopens its history", async ({
  page,
}) => {
  let questions: string[] = [];

  await setWorkspace(page);

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api/, "");

    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, json: body });

    if (path === "/auth/me") {
      return json({
        id: "user-1",
        email: "test@example.com",
        csrf_token: "test-csrf",
      });
    }

    if (path === "/workspaces") {
      return json({
        workspaces: [{ id: workspaceId, name: "Test workspace" }],
      });
    }

    if (path === "/conversations" && request.method() === "GET") {
      return json({
        conversations:
          questions.length > 0
            ? [{ id: conversationId, title: questions[0] }]
            : [],
      });
    }

    if (path === "/conversations" && request.method() === "POST") {
      expect(request.headers()["x-workspace-id"]).toBe(workspaceId);
      expect(request.headers()["x-csrf-token"]).toBe("test-csrf");

      return json(
        { id: conversationId, title: "New conversation" },
        201,
      );
    }

    if (
      path === `/conversations/${conversationId}/ask` &&
      request.method() === "POST"
    ) {
      expect(request.headers()["x-workspace-id"]).toBe(workspaceId);
      expect(request.headers()["x-csrf-token"]).toBe("test-csrf");

      const body = request.postDataJSON() as { question: string };
      questions.push(body.question);

      return json({ answer: "Saved", sources: [] });
    }

    if (
      path === `/conversations/${conversationId}` &&
      request.method() === "GET"
    ) {
      const messages = questions.flatMap((question, index) => [
        {
          id: `user-${index}`,
          role: "user",
          content: question,
          sources: null,
          citation_warning: null,
          status: null,
        },
        {
          id: `assistant-${index}`,
          role: "assistant",
          content: `Answer ${index + 1} [S1]`,
          sources: [
            {
              label: "S1",
              filename: "notes.txt",
              document_id: "22222222-2222-4222-8222-222222222222",
              chunk_id: "chunk-1",
              text: "A cited passage.",
            },
          ],
          citation_warning: null,
          status: "answered",
        },
      ]);

      return json({
        id: conversationId,
        title: questions[0] ?? "New conversation",
        draft_question: null,
        messages,
      });
    }

    return json({ detail: `Unexpected request: ${path}` }, 500);
  });

  await page.goto("/chat");

  await expect(
    page.getByRole("heading", { name: "Ask KnowSphere" }),
  ).toBeVisible();

  const composer = page.getByLabel("Ask a question");

  await composer.fill("What are indexes?");
  await page.getByRole("button", { name: "Ask →" }).click();

  await expect(page.getByText("Answer 1", { exact: false })).toBeVisible();

  await composer.fill("How do they help?");
  await page.getByRole("button", { name: "Ask →" }).click();

  await expect(page.getByText("Answer 2", { exact: false })).toBeVisible();

  await page.getByRole("button", { name: "+ New conversation" }).click();

  await expect(
    page.getByRole("heading", { name: "What are you curious about?" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "What are indexes?" }).click();

  await expect(page.getByText("How do they help?")).toBeVisible();
  await expect(page.getByText("Answer 2", { exact: false })).toBeVisible();

  const citation = page.getByRole("link", { name: "S1" }).first();

  await expect(citation).toHaveAttribute("href", /\/reader\?/);
  await expect(citation).toHaveAttribute(
    "href",
    /documentId=22222222-2222-4222-8222-222222222222/,
  );

  await page.getByText("Sources (1)").first().click();

  await expect(
    page.getByRole("link", { name: "Open passage →" }).first(),
  ).toHaveAttribute("href", /chunk=chunk-1/);
});

test("preserves a failed question and restores its saved draft", async ({
  page,
}) => {
  let draft = "";
  let created = false;

  await setWorkspace(page);

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");

    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, json: body });

    if (path === "/auth/me") {
      return json({
        id: "user-1",
        email: "test@example.com",
        csrf_token: "test-csrf",
      });
    }

    if (path === "/workspaces") {
      return json({
        workspaces: [{ id: workspaceId, name: "Test workspace" }],
      });
    }

    if (path === "/conversations" && request.method() === "GET") {
      return json({
        conversations: created
          ? [{ id: conversationId, title: "New conversation" }]
          : [],
      });
    }

    if (path === "/conversations" && request.method() === "POST") {
      created = true;
      return json(
        { id: conversationId, title: "New conversation" },
        201,
      );
    }

    if (
      path === `/conversations/${conversationId}/ask` &&
      request.method() === "POST"
    ) {
      const body = request.postDataJSON() as { question: string };
      draft = body.question;

      return json({ detail: "The answer service is unavailable." }, 502);
    }

    if (
      path === `/conversations/${conversationId}` &&
      request.method() === "GET"
    ) {
      return json({
        id: conversationId,
        title: "New conversation",
        draft_question: draft,
        messages: [],
      });
    }

    return json({ detail: `Unexpected request: ${path}` }, 500);
  });

  await page.goto("/chat");

  const composer = page.getByLabel("Ask a question");

  await composer.fill("My question should be preserved");
  await page.getByRole("button", { name: "Ask →" }).click();

  await expect(
    page.getByText("The answer service is unavailable."),
  ).toBeVisible();

  await expect(composer).toHaveValue("My question should be preserved");

  await page.getByRole("button", { name: "+ New conversation" }).click();
  await expect(composer).toHaveValue("");

  await page.getByRole("button", { name: "New conversation", exact: true }).click();

  await expect(composer).toHaveValue("My question should be preserved");
});