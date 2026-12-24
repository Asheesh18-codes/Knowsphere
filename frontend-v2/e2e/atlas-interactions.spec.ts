import { test, expect, type Page } from "@playwright/test";

const workspaceId = "44444444-4444-4444-8444-444444444444";

const source = {
  document_id: "11111111-1111-4111-8111-111111111111",
  filename: "notes.md",
  chunk_id: "22222222-2222-4222-8222-222222222222",
  source_chunk_id: "reader-chunk-1",
  heading: "Indexes",
  page_number: null,
  text: "A knowledge base may use a vector index.",
};

async function openAtlas(page: Page) {
  await page.emulateMedia({ reducedMotion: "reduce" });

  await page.addInitScript((id) => {
    sessionStorage.setItem("knowsphere-workspace-id", id);
  }, workspaceId);

  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api/, "");

    if (path === "/auth/me") {
      return route.fulfill({
        json: {
          id: "user-1",
          email: "test@example.com",
          csrf_token: "test-csrf",
        },
      });
    }

    if (path === "/workspaces") {
      return route.fulfill({
        json: {
          workspaces: [{ id: workspaceId, name: "Test workspace" }],
        },
      });
    }

    if (path === "/graph") {
      expect(route.request().headers()["x-workspace-id"]).toBe(workspaceId);

      return route.fulfill({
        json: {
          nodes: [
            {
              id: "n1",
              name: "knowledge base",
              type: "concept",
              sources: [source],
            },
            {
              id: "n2",
              name: "vector index",
              type: "technology",
              sources: [source],
            },
            {
              id: "n3",
              name: "relational index",
              type: "technology",
              sources: [source],
            },
            {
              id: "n4",
              name: "unrelated topic",
              type: "concept",
              sources: [source],
            },
          ],
          edges: [
            {
              id: "e1",
              source: "n1",
              target: "n2",
              type: "USES",
              sources: [source],
            },
            {
              id: "e2",
              source: "n1",
              target: "n3",
              type: "USES",
              sources: [source],
            },
          ],
        },
      });
    }

    return route.fulfill({
      status: 404,
      json: { detail: `Unexpected request: ${path}` },
    });
  });

  await page.goto("/graph");

  await expect(
    page.getByRole("button", { name: "Select knowledge base" }),
  ).toBeVisible();
}

async function centerOf(
  locator: ReturnType<Page["locator"]>,
): Promise<{ x: number; y: number }> {
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();

  return {
    x: box!.x + box!.width / 2,
    y: box!.y + box!.height / 2,
  };
}

test("dragging a node moves its connection without selecting it", async ({
  page,
}) => {
  await openAtlas(page);

  const node = page.getByRole("button", {
    name: "Select knowledge base",
  });

  const circle = node.locator("circle");

  const connection = page.getByRole("button", {
    name: "Select connection USES between knowledge base and vector index",
  });

  const line = connection.locator("line").first();

  const originalCx = Number(await circle.getAttribute("cx"));
  const originalCy = Number(await circle.getAttribute("cy"));
  const originalLineX = Number(await line.getAttribute("x1"));
  const originalLineY = Number(await line.getAttribute("y1"));

  const start = await centerOf(circle);

  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(start.x + 70, start.y + 45, { steps: 8 });
  await page.mouse.up();

  await expect
    .poll(async () => Number(await circle.getAttribute("cx")))
    .not.toBe(originalCx);

  await expect
    .poll(async () => Number(await circle.getAttribute("cy")))
    .not.toBe(originalCy);

  await expect
    .poll(async () => Number(await line.getAttribute("x1")))
    .not.toBe(originalLineX);

  await expect
    .poll(async () => Number(await line.getAttribute("y1")))
    .not.toBe(originalLineY);

  // Dragging must not also open the details panel.
  await expect(
    page.getByRole("complementary", { name: "Selected graph details" }),
  ).toHaveCount(0);

  // A normal click after dragging should still select the node.
  await circle.click();

  await expect(
    page.getByRole("complementary", { name: "Selected graph details" }),
  ).toBeVisible();
});

test("dragging empty canvas space pans the graph", async ({ page }) => {
  await openAtlas(page);

  const canvas = page.getByLabel("Interactive knowledge graph");
  const circle = page
    .getByRole("button", { name: "Select knowledge base" })
    .locator("circle");

  const canvasBox = await canvas.boundingBox();
  expect(canvasBox).not.toBeNull();

  const before = await centerOf(circle);

  // Find a visible point whose actual hit target is the SVG background.
  const start = await canvas.evaluate((element) => {
    const rect = element.getBoundingClientRect();

    for (let y = rect.top + 30; y < rect.bottom - 30; y += 35) {
      for (let x = rect.left + 30; x < rect.right - 30; x += 35) {
        if (document.elementFromPoint(x, y) === element) {
          return { x, y };
        }
      }
    }

    return null;
  });

  expect(start, "Could not find empty graph background").not.toBeNull();

  const startX = start!.x;
  const startY = start!.y;

  await page.mouse.move(startX, startY);
  await page.mouse.down();
  await page.mouse.move(startX + 65, startY + 35, { steps: 8 });
  await page.mouse.up();

  await expect
    .poll(async () => (await centerOf(circle)).x)
    .toBeGreaterThan(before.x + 10);

  await expect
    .poll(async () => (await centerOf(circle)).y)
    .toBeGreaterThan(before.y + 10);
});

test("Local view centers a node and hides unrelated nodes", async ({
  page,
}) => {
  await openAtlas(page);

  const node = page.getByRole("button", {
    name: "Select knowledge base",
  });

  await node.locator("circle").click();

  await page.getByRole("button", { name: "Local" }).click();

  await expect(
    page.getByRole("button", { name: "Select vector index" }),
  ).toBeVisible();

  await expect(
    page.getByRole("button", { name: "Select relational index" }),
  ).toBeVisible();

  await expect(
    page.getByRole("button", { name: "Select unrelated topic" }),
  ).toHaveCount(0);

  const canvas = page.getByLabel("Interactive knowledge graph");
  const canvasBox = await canvas.boundingBox();
  expect(canvasBox).not.toBeNull();

  await expect
    .poll(async () => {
      const nodeCenter = await centerOf(node.locator("circle"));
      const canvasCenterX = canvasBox!.x + canvasBox!.width / 2;
      const canvasCenterY = canvasBox!.y + canvasBox!.height / 2;

      return Math.hypot(
        nodeCenter.x - canvasCenterX,
        nodeCenter.y - canvasCenterY,
      );
    })
    .toBeLessThan(5);

  await page.getByRole("button", { name: "Global" }).click();

  await expect(
    page.getByRole("button", { name: "Select unrelated topic" }),
  ).toBeVisible();
});