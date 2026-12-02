import { writeFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { Stack } from "./stack";

// Phase 5 of the plan: the pages of the interface against the real gateway and the real core.
// One walk through what the user does: a project, a rule, a file, its preview, a new revision.

let stack: Stack;
test.describe.configure({ mode: "serial" });
test.beforeAll(async () => {
  stack = new Stack();
  stack.createStorage();
  await stack.start();
});
test.afterAll(() => stack.dispose());

const DXF = "0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n11\n30\n21\n10\n0\nTEXT\n10\n1\n20\n1\n0\nENDSEC\n0\nEOF\n";

test("a project is created, gets a rule and a file, shows the file and gets a new revision", async ({ page }, testInfo) => {
  // Every browser works on a project of its own in the same storage.
  const name = `Winkel ${testInfo.project.name}`;
  const folder = `Winkel-${testInfo.project.name}`;
  await page.goto(stack.url());
  await page.getByRole("button", { name: "Neues Projekt" }).click();
  const create = page.getByRole("button", { name: "Anlegen" });
  await expect(create).toBeDisabled();
  await page.getByRole("radio", { name: "Blech" }).click();
  await page.getByLabel("Projektname").fill(name);
  await expect(page.getByText(new RegExp(`Projects/Blech/\\d+_${folder}/Rev1.0/`))).toBeVisible();
  await create.click();

  // The drawer of the new revision opens by itself.
  const drawer = page.getByRole("dialog");
  await expect(drawer.getByRole("heading", { level: 2 }).first()).toHaveText(new RegExp(`^\\d+_${folder}_Rev1\\.0$`));
  await expect(drawer.getByRole("button", { name: "CAD Lock" })).toBeDisabled();
  await expect(drawer.getByRole("button", { name: "CAD Lock" })).toHaveAttribute("title", /Erst prüfen lassen/);

  await drawer.getByLabel("Neue Regel").fill("Blechdicke 0,3 mm.");
  await drawer.getByRole("button", { name: "Hinzufügen" }).click();
  await expect(drawer.getByText("Blechdicke 0,3 mm.")).toBeVisible();

  const file = path.join(testInfo.outputDir, "Ansicht.dxf");
  testInfo.outputPath("");
  writeFileSync(file, DXF);
  await drawer.locator('input[type="file"]').setInputFiles(file);
  await expect(drawer.getByRole("button", { name: /Ansicht\.dxf/ })).toBeVisible();
  await expect(drawer.getByText("Datei in Inputs gelegt: Ansicht.dxf")).toBeVisible();

  // The preview draws the line and counts what it does not know.
  await drawer.getByRole("button", { name: /Ansicht\.dxf/ }).click();
  const preview = page.getByRole("dialog").last();
  await expect(preview.locator("svg.dc-dxf path")).toHaveCount(1);
  await expect(preview.getByText("1 Elemente ohne Vorschau")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(1);

  await drawer.getByRole("button", { name: "Neue Revision" }).click();
  await expect(drawer.getByRole("heading", { level: 2 }).first()).toHaveText(new RegExp(`_${folder}_Rev2\\.0$`));
  await expect(drawer.getByRole("button", { name: /Ansicht\.dxf/ })).toBeVisible();
  await page.keyboard.press("Escape");

  // The tree shows the project with both revisions, without a reload.
  const row = page.getByRole("row", { name: new RegExp(`\\d+_${folder} `) });
  await row.click();
  await expect(page.getByRole("row", { name: new RegExp(`_${folder}_Rev1\\.0`) })).toBeVisible();
  await expect(page.getByRole("row", { name: new RegExp(`_${folder}_Rev2\\.0`) })).toBeVisible();
});

test("rules for all projects are changed on their page, and the settings show the door", async ({ page }) => {
  await page.goto(stack.url());
  await page.getByRole("button", { name: "Regeln" }).click();
  await page.getByRole("button", { name: /^Housing/ }).click();
  const rule = `Wand mindestens ${test.info().project.name} mm.`;
  await page.getByLabel("Neue Regel").fill(rule);
  await page.getByLabel("Neue Regel").press("Enter");
  await expect(page.getByText(rule)).toBeVisible();
  await page.getByRole("button", { name: /^Others/ }).click();
  await expect(page.getByText("Keine Regeln – offenes Design.")).toBeVisible();

  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("row", { name: /DarkCAD-MCP/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Robust MCP Bridge/ })).toContainText("Aus");
  await expect(page.getByRole("row", { name: /Claude Code/ })).toBeVisible();
});

test("the button ✦ AI opens the AI window, which asks for a project and names the state of Claude Code", async ({ page, context }) => {
  await page.goto(stack.url());
  const [ai] = await Promise.all([context.waitForEvent("page"), page.getByRole("button", { name: "DarkCAD AI" }).click()]);
  await expect(ai.getByText("Open a project first")).toBeVisible();
  // No fixed version of Claude Code is entered in this repository: nothing can start, and the window says so.
  await expect(ai.getByText("Claude Code not installed").first()).toBeVisible();
});
