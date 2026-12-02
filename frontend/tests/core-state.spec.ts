import { expect, test, type Page } from "@playwright/test";
import { Stack } from "./stack";

// Phase 0 of the plan: the interface connects to the gateway, gets the state of the core by push
// and tells when it has no fresh state. Gateway and core are the real programs.

const NO_CONNECTION = "Keine Verbindung zum Kern.";
const SOURCE_DETACHED = "Quelle getrennt.";

const stack = new Stack();
const hint = (page: Page) => page.getByRole("status");

test.describe.configure({ mode: "serial" });
test.beforeAll(() => stack.start());
test.afterAll(() => stack.dispose());

test("the state of the core arrives by push and the hint goes away", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveCount(0);
  expect(new URL(page.url()).hash, "the secret leaves the address bar").toBe("");
});

test("without an operation and without a change the interface sends no request", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveCount(0);
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.waitForTimeout(4_000);
  expect(requests).toEqual([]);
});

test("a crashed background service shows as a detached source and comes back fresh", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveCount(0);
  const before = stack.servicePid();
  stack.killService();
  await expect(hint(page)).toHaveText(SOURCE_DETACHED);
  await expect(hint(page)).toHaveCount(0);
  expect(stack.servicePid(), "the gateway started a new service").not.toBe(before);
});

test("a window without the app secret gets no session", async ({ page }) => {
  const refused = await page.request.get(new URL("/api/v1/session", stack.url(false)).href);
  expect(refused.status()).toBe(401);
  expect(refused.headers()["set-cookie"]).toBeUndefined();
  await page.goto(stack.url(false));
  await expect(hint(page)).toHaveText(NO_CONNECTION);
  await page.waitForTimeout(3_000);
  await expect(hint(page)).toHaveText(NO_CONNECTION);
});

test("after a restart of the gateway the interface connects again and shows the current state", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveCount(0);
  await stack.stopGateway();
  await expect(hint(page)).toHaveText(NO_CONNECTION);
  await stack.start();
  await expect(hint(page)).toHaveCount(0, { timeout: 30_000 });
});
