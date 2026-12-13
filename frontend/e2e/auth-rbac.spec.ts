import path from "node:path";
import { expect, test } from "@playwright/test";

const ARTIFACT_DIR =
  "C:/Users/abdir/.gemini/antigravity/brain/4df69d3a-cfd3-4a2b-947b-03cafb26743c";
const DEMO_WS_ID = "197b235d-16e5-4f13-89a2-1e53e1995d00";

test.describe("Authentication, RBAC & Cross-Workspace Isolation", () => {
  test("Registration, workspace isolation, Viewer/Analyst/Owner RBAC, and personalized display names", async ({
    page,
  }) => {
    const uniq = Date.now();
    const regEmail = `e2e.rbac.${uniq}@cipher.local`;
    const regPass = "CipherE2ePass!2026";
    const regWsName = `E2E Auth ${uniq}`;

    await page.goto("/register");
    await expect(page.getByRole("heading", { name: /Create Account/i })).toBeVisible();
    await page.locator("#display_name").fill("E2E RBAC Owner");
    await page.locator("#email").fill(regEmail);
    await page.locator("#password").fill(regPass);
    await page.locator("#workspace_name").fill(regWsName);
    await page.getByRole("button", { name: /Register & Enter Workspace/i }).click();

    await expect(page).toHaveURL("/");
    await expect(page.getByRole("heading", { name: "Operational Overview" })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("OWNER", { exact: true })).toBeVisible();

    // Populated cross-workspace API isolation check from authenticated context
    const crossWsStatus = await page.evaluate(async (targetWsId) => {
      const res = await fetch("/api/v1/documents", {
        credentials: "include",
        headers: { "X-Workspace-Id": targetWsId },
      });
      return res.status;
    }, DEMO_WS_ID);
    expect(crossWsStatus).toBe(403);

    // Sign out and verify protected route redirects to /login
    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");
    await page.goto("/documents");
    await expect(page).toHaveURL("/login");

    // Log in as Viewer (Thorfinn) and verify RBAC restrictions
    await page.locator("#email").fill("viewer@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("VIEWER", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Thorfinn", { exact: true })).toBeVisible();

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page.getByRole("button", { name: /Select PDF Files/i })).toHaveCount(0);

    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page.getByRole("button", { name: /^Review$/i })).toHaveCount(0);
    await expect(page.getByText("Read-only").first()).toBeVisible();

    await page.getByRole("link", { name: "Evaluation", exact: true }).click();
    await expect(page.getByRole("button", { name: /Run Workspace Retrieval/i })).toHaveCount(0);
    await expect(page.getByText(/Held-Out Retrieval Accuracy/i)).toBeVisible();

    // Viewer must receive 403 on Owner/Analyst observability metrics
    const obsDenied = await page.evaluate(async (targetWsId) => {
      const res = await fetch("/api/v1/observability/metrics", {
        credentials: "include",
        headers: { "X-Workspace-Id": targetWsId },
      });
      return res.status;
    }, DEMO_WS_ID);
    expect(obsDenied).toBe(403);

    await page.getByRole("link", { name: "Workspace Settings", exact: true }).click();
    await expect(page.getByText(/Workspace Audit History/i)).toHaveCount(0);

    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");

    // Log in as Analyst (Light Yagami)
    await page.locator("#email").fill("analyst@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("ANALYST", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Light Yagami", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: /Sign Out/i }).click();
    await expect(page).toHaveURL("/login");

    // Log in as Owner (Minato) and verify Overview + Settings member names
    await page.locator("#email").fill("owner@cipher.local");
    await page.locator("#password").fill("CipherDevDemo!2026");
    await page.getByRole("button", { name: /Sign In/i }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("complementary").getByText("OWNER", { exact: true })).toBeVisible();
    await expect(page.getByRole("complementary").getByText("Minato", { exact: true })).toBeVisible();
    await expect(page.getByText("Total Documents")).toBeVisible();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-overview.png"), fullPage: false });

    await page.getByRole("link", { name: "Workspace Settings", exact: true }).click();
    await expect(page.getByText(/Workspace Audit History/i)).toBeVisible();
    await expect(page.getByRole("cell", { name: "Minato", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Light Yagami", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Thorfinn", exact: true })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-settings.png"), fullPage: false });
  });
});
