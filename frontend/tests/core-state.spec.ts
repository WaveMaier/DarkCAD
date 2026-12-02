import { expect, test, type Page } from "@playwright/test";
import { Stack } from "./stack";

// Phase 0 of the plan: the interface connects to the gateway, gets the state of the core by push
// and tells when it has no fresh state. Gateway and core are the real programs.

const NO_CONNECTION = "Keine Verbindung zum Kern.";
const SOURCE_DETACHED = "Quelle getrennt.";
const STORAGE_MISSING = "Die Ablage fehlt.";

// Made in beforeAll, not when this file loads: Playwright also loads it in the process that only
// lists the tests, and a stack made there would leave its scratch folder behind.
let stack: Stack;
const hint = (page: Page) => page.getByRole("status");

/** Every request the page sends from now on. The open WebSocket and its frames are not among them. */
function requestsOf(page: Page): string[] {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  return requests;
}

test.describe.configure({ mode: "serial" });
test.beforeAll(async () => {
  stack = new Stack();
  await stack.start();
});
test.afterAll(() => stack.dispose());
// Every test starts without the storage folder. The core reports that, so the hint for it is the
// visible sign that a fresh state of the core has arrived: a page without a state shows another
// hint, a blank page none.
test.beforeEach(() => stack.removeStorage());

test("the state of the core arrives by push: the hint follows the storage folder", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
  expect(new URL(page.url()).hash, "the secret leaves the address bar").toBe("");
  const requests = requestsOf(page);
  stack.createStorage();
  await expect(hint(page)).toHaveCount(0);
  stack.removeStorage();
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
  // Both changes were pushed. The one thing the page asks for is the list of projects, once the
  // core has reported that it reaches its storage.
  expect(requests.filter((url) => !url.endsWith("/api/v1/query")), "no reload").toEqual([]);
  expect(requests.length, "one query for the new state, none on a timer").toBeLessThanOrEqual(1);
});

test("without an operation and without a change the interface sends no request", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
  const requests = requestsOf(page);
  await page.waitForTimeout(4_000);
  expect(requests).toEqual([]);
  await expect(hint(page), "the state stayed fresh").toHaveText(STORAGE_MISSING);
});

test("a crashed background service shows as a detached source and comes back fresh", async ({ page }) => {
  await page.goto(stack.url());
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
  const before = stack.servicePid();
  stack.killService();
  await expect(hint(page)).toHaveText(SOURCE_DETACHED);
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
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
  await expect(hint(page)).toHaveText(STORAGE_MISSING);
  await stack.stopGateway();
  await expect(hint(page)).toHaveText(NO_CONNECTION);
  // The state changes while nothing can report it: what shows after the restart is the new one.
  stack.createStorage();
  await stack.start();
  await expect(hint(page)).toHaveCount(0, { timeout: 30_000 });
});
