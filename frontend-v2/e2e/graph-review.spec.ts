import { test, expect } from "@playwright/test";

test("extracts, retries, reviews evidence and approves a candidate", async ({ page }) => {
  const workspace = "44444444-4444-4444-8444-444444444444";
  const document = "11111111-1111-4111-8111-111111111111";
  const chunk = "22222222-2222-4222-8222-222222222222";
  let extractionAttempts = 0;
  let hasCandidate = false;
  let approved = false;

  await page.addInitScript((id) => {
    sessionStorage.setItem("knowsphere-workspace-id", id);
  }, workspace);

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api/, "");
    const json = (body: unknown, status = 200) =>
      route.fulfill({ status, json: body });

    if (path === "/auth/me") {
      return json({
        id: "user",
        email: "test@example.com",
        csrf_token: "csrf",
      });
    }

    if (path === "/workspaces") {
      return json({
        workspaces: [{ id: workspace, name: "Test workspace" }],
      });
    }

    if (path === "/documents") {
      return json({
        documents: [{
          filename: "notes.txt",
          file_type: "text",
          status: "ready",
          created_at: null,
          size_bytes: 50,
        }],
      });
    }

    if (path === "/graph/review/documents/notes.txt") {
      expect(request.headers()["x-workspace-id"]).toBe(workspace);

      return json({
        document_id: document,
        filename: "notes.txt",
        passages: [{
          id: chunk,
          order: 1,
          heading: "Indexes",
          page_number: null,
        }],
      });
    }

    if (path === `/graph/review/documents/${document}/candidates`) {
      const candidates = hasCandidate && !approved ? [{
        id: "candidate-1",
        chunk_id: chunk,
        heading: "Indexes",
        page_number: null,
        stale: false,
        passage: "PostgreSQL uses indexes.",
        relationship: {
          source_name: "PostgreSQL",
          relation_type: "USES",
          target_name: "indexes",
          evidence: "PostgreSQL uses indexes",
        },
      }] : [];

      return json({ candidates });
    }

    if (path === "/graph/review/extract") {
      expect(request.headers()["x-csrf-token"]).toBe("csrf");
      extractionAttempts += 1;

      if (extractionAttempts === 1) {
        return json(
          { detail: "Extraction is rate limited. Retry this passage later." },
          429,
        );
      }

      hasCandidate = true;
      return json({ extracted: 1, new_candidates: 1 });
    }

    if (path === "/graph/review/candidates/candidate-1/decision") {
      expect(request.postDataJSON()).toEqual({ decision: "approved" });
      approved = true;
      return json({ status: "approved" });
    }

    return json({ detail: `Unexpected request ${path}` }, 500);
  });

  await page.goto("/library");
  await page.getByRole("button", { name: "Build Atlas" }).click();
  await expect(
    page.getByRole("heading", { name: "Review connections" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Extract", exact: true }).click();
  await expect(page.getByRole("dialog").getByRole("alert"))
    .toContainText("Retry the failed passage");

  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("PostgreSQL", { exact: false }).first()).toBeVisible();

  await page.getByRole("button", { name: "Close graph review" }).click();
  await page.getByRole("button", { name: "Build Atlas" }).click();
  await expect(page.getByText("PostgreSQL", { exact: false }).first()).toBeVisible();

  await page.getByText("Read full passage").click();
  await expect(page.getByText("PostgreSQL uses indexes.", { exact: true }))
    .toBeVisible();

  await page.getByRole("button", { name: "Add to Atlas" }).click();
  await expect(page.getByRole("dialog").getByRole("status"))
    .toContainText("added to your atlas");
  await expect(page.getByText("No candidates awaiting review.")).toBeVisible();
});
