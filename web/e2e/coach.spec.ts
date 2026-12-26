import { expect, test, type Page } from "@playwright/test";

/** Anything the browser complains about, and any request that fails. */
function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(String(e)));
  page.on("response", (r) => r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`));
  return problems;
}

test("opens on a clearing plan and says the data is invented", async ({ page }) => {
  const problems = watch(page);
  await page.goto("./");
  await expect(page.getByRole("note", { name: "Synthetic data: not GRID" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Clear/);
  await expect(page.getByRole("region", { name: "Held-out check" })).toContainText("held-out rounds");
  expect(problems).toEqual([]);
});

test("every ability, phase, side, map and opponent answers without an error", async ({ page }) => {
  test.setTimeout(120_000);
  const problems = watch(page);
  await page.goto("./");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Clear/);
  for (const group of ["Ability", "Phase", "Thrown by", "Map"]) {
    const options = page.getByRole("radiogroup", { name: group, exact: true }).getByRole("radio");
    for (let i = 0; i < (await options.count()); i++) {
      if (!(await options.nth(i).isEnabled())) continue;
      await options.nth(i).click();
      await page.waitForLoadState("networkidle");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    }
  }
  const opponent = page.getByRole("combobox", { name: "Opponent" });
  for (const value of await opponent.locator("option").evaluateAll((all) => all.map((o) => (o as HTMLOptionElement).value))) {
    await opponent.selectOption(value);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
  expect(problems).toEqual([]);
});

test("all four tabs open, and the calibration page shows the failed gate", async ({ page }) => {
  const problems = watch(page);
  await page.goto("./");
  for (const name of [/Self-scout/, /Setup habits/, /Calibration/]) {
    await page.getByRole("tab", { name }).click();
    await expect(page.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
    await page.waitForLoadState("networkidle");
  }
  await expect(page.locator("body")).toContainText(/fail/i);
  expect(problems).toEqual([]);
});

for (const width of [375, 768, 1440]) {
  test(`nothing overflows sideways at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(/Clear/);
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(extra).toBeLessThanOrEqual(0);
  });
}
