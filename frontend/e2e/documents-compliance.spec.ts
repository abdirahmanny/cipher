import path from "node:path";
import { expect, test } from "@playwright/test";

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const ARTIFACT_DIR =
  "C:/Users/abdir/.gemini/antigravity/brain/4df69d3a-cfd3-4a2b-947b-03cafb26743c";

test.describe("Document Ingestion, Viewer & Compliance Workflows", () => {
  test("Owner uploads PDFs, observes indexing, inspects PDF.js viewer, and reviews compliance finding", async ({
    page,
  }) => {
    const uniq = Date.now();
    await page.goto("/register");
    await page.locator("#display_name").fill("E2E Docs Owner");
    await page.locator("#email").fill(`e2e.docs.${uniq}@cipher.local`);
    await page.locator("#password").fill("CipherE2ePass!2026");
    await page.locator("#workspace_name").fill(`E2E Docs ${uniq}`);
    await page.getByRole("button", { name: /Register & Enter Workspace/i }).click();
    await expect(page).toHaveURL("/");

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page).toHaveURL("/documents");

    const coaPath = path.join(REPO_ROOT, "sample_documents", "01_digital_coa_novabiologics.pdf");
    const expiredPath = path.join(REPO_ROOT, "sample_documents", "08_expired_vendor_certificate.pdf");

    await page.locator('input[type="file"]').setInputFiles([coaPath, expiredPath]);
    await expect(page.getByText("01_digital_coa_novabiologics.pdf").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("08_expired_vendor_certificate.pdf").first()).toBeVisible({ timeout: 30_000 });

    await expect
      .poll(
        async () => {
          const text = await page.locator("table").innerText();
          const processedCount = (text.match(/(?:PROCESSED|NEEDS_REVIEW)/g) || []).length;
          const indexedCount = (text.match(/INDEXED/g) || []).length;
          return processedCount >= 2 && indexedCount >= 2;
        },
        { timeout: 60_000, intervals: [1500] }
      )
      .toBeTruthy();

    // Isolated workspace must not show seeded cipher-demo documents
    await expect(page.locator("table")).not.toContainText("15_adversarial_injection_notice.pdf");
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-documents.png"), fullPage: false });

    await page
      .locator("tr", { hasText: "01_digital_coa_novabiologics.pdf" })
      .getByTitle("Inspect Document")
      .click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/);
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/Page 1 of/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-document-viewer.png"), fullPage: false });

    await page.getByRole("button", { name: /Metadata/i }).click();
    await expect(page.getByText(/doc_identifier|COA/i).first()).toBeVisible();

    await page.getByRole("link", { name: "Compliance", exact: true }).click();
    await expect(page).toHaveURL("/compliance");
    await expect(page.getByText(/NOT legally authoritative regulatory determinations/i)).toBeVisible();
    await page.getByRole("button", { name: /^Review$/i }).first().click();
    await expect(page.getByRole("heading", { name: /Review Finding:/i })).toBeVisible();
    await page.getByLabel("Review status decision").selectOption("APPROVED");
    await page.getByPlaceholder(/Document QA review rationale/i).fill("Verified expired certificate in E2E.");
    await page.getByRole("button", { name: /Save Review Decision/i }).click();
    await expect(page.getByText("Verified expired certificate in E2E.")).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, "e2e-compliance.png"), fullPage: false });
  });
});
