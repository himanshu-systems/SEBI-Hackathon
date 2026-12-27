import { alert, company, expect, kept, section, step, test } from "./base";

/* The company form: whatever is typed is kept, whatever cannot be right is said and never kept. */

test("a new draft begins empty, keeps what is typed, and is there after a reload", async ({ page, open }) => {
  await open("/studio");
  await page.getByRole("button", { name: "Start an empty form" }).click();
  await page.getByLabel("Company name").first().fill("Asha Garments Limited");
  await kept(page, (d) => d.identity.legalName, "Asha Garments Limited");
  await page.reload();
  await expect(page.getByLabel("Company name").first()).toHaveValue("Asha Garments Limited");
  await expect(page.getByText("Asha Garments Limited", { exact: false }).first()).toBeVisible();
});

test("the last thing typed is kept even when the step is left at once", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-norspin") });
  await page.getByLabel("Company name").first().fill("Norspin Exports Limited");
  await step(page, "Generate");
  await kept(page, (d) => d.identity.legalName, "Norspin Exports Limited");
});

test("a company number that cannot be right is said, and is not kept", async ({ page, open }) => {
  const own = company("demo-norspin");
  await open("/studio", { issuer: own });
  const cin = page.getByLabel("Corporate Identity Number (CIN)").first();
  await cin.fill("U1234");
  await cin.blur();
  await expect(alert(page)).toContainText("21 characters");
  await expect(cin).toHaveAttribute("aria-invalid", "true");
  await kept(page, (d) => d.identity.cin, own.identity.cin);
  await cin.fill("u40101 mp2007 plc019448");
  await cin.blur();
  await expect(alert(page)).toHaveCount(0);
  await expect(cin).toHaveValue("U40101MP2007PLC019448");
  await kept(page, (d) => d.identity.cin, "U40101MP2007PLC019448");
});

test("money is typed in the unit of the company and read back in words", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-norspin") });
  const box = page.getByLabel(/^Money you want to raise/).first();
  await expect(box).toHaveValue("5,200");
  await box.fill("6,250.5");
  await expect(page.getByText("= ₹62.505 crore").first()).toBeVisible();
  await kept(page, (d) => d.offer.components.freshIssue.amountMn, 625.05);
  await page.getByRole("group", { name: /Amounts/ }).getByRole("button", { name: "crore" }).click();
  await expect(box).toHaveValue("62.505");
  await box.fill("five");
  await box.blur();
  await expect(alert(page)).toContainText("not a number");
  await kept(page, (d) => d.offer.components.freshIssue.amountMn, 625.05);
  await box.fill("");
  await box.blur();
  await kept(page, (d) => "amountMn" in d.offer.components.freshIssue, false);
});

test("entries are added, named, removed and brought back", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian") });
  const part = await section(page, "Promoters, directors and key people");
  await part.getByRole("button", { name: "Add another director" }).click();
  await expect(part.getByRole("button", { name: "Director 7", exact: true })).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.type("Ravi Shah");                                       // the cursor is in the first box already
  await expect(part.getByRole("button", { name: "Ravi Shah", exact: true })).toBeVisible();
  await kept(page, (d) => d.people.directors[6].name, "Ravi Shah");
  await part.getByRole("button", { name: "Remove Meera Shah" }).click();
  await expect(part.getByText("Removed “Meera Shah”.")).toBeVisible();
  await kept(page, (d) => d.people.directors.map((x: any) => x.name).includes("Meera Shah"), false);
  await page.keyboard.press("Enter");                                          // and now it is on Undo
  await kept(page, (d) => d.people.directors[3].name, "Meera Shah");
  await kept(page, (d) => d.people.directors.length, 7);
});

test("“there are none” is an answer, and can be taken back", async ({ page, open }) => {
  const own = company("demo-norspin");
  delete own.people.groupCompanies;
  await open("/studio", { issuer: own });
  const part = await section(page, "Promoters, directors and key people");
  await part.getByRole("button", { name: "There are no group companies" }).click();
  await kept(page, (d) => d.people.groupCompanies, []);
  await part.getByRole("button", { name: "Change: Group companies" }).click();
  await kept(page, (d) => "groupCompanies" in d.people, false);
  await expect(part.getByRole("button", { name: "Add a group company" })).toBeVisible();
});

test("a table takes rows from Excel, says what it could not read, and gives them back", async ({ page, open }) => {
  const own = company("demo-norspin");
  delete own.capitalStructure.holders;
  await open("/studio", { issuer: own });
  const part = await section(page, "Shares and shareholders");
  await part.getByRole("button", { name: "Add a shareholder" }).click();
  const paste = (text: string) => page.evaluate((text) => {
    const data = new DataTransfer(); data.setData("text/plain", text);
    document.activeElement!.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  }, text);
  await paste("Name\tGroup\tShares\r\nAsha Rao\tPromoter\t50,00,000\r\nBinod Rao\tpromoter group\t12,50,000\r\nChitra Fund\tPublic\tabout 5 lakh\r\n");
  await expect(part.getByText("Pasted 3 rows.")).toBeVisible();
  await expect(part.getByText("“about 5 lakh” (Shares, copied row 4)", { exact: false })).toBeVisible();
  await kept(page, (d) => d.capitalStructure.holders, [
    { name: "Asha Rao", category: "promoter", shares: 5000000 }, { name: "Binod Rao", category: "promoter_group", shares: 1250000 }, { name: "Chitra Fund", category: "public" },
  ]);
  await part.locator(".fe-gone").getByRole("button", { name: "Undo" }).click();
  await kept(page, (d) => d.capitalStructure.holders, [{}]);
});

test("a column pasted over rows that are there stays in its lines", async ({ page, open }) => {
  const own = company("demo-meridian");
  await open("/studio", { issuer: own });
  const part = await section(page, "Your business"), table = part.getByRole("group", { name: "Provident fund (EPF), month by month" }).last();
  await table.locator("tbody tr").nth(0).locator("td").nth(2).locator("input").focus();
  await page.evaluate(() => {
    const data = new DataTransfer(); data.setData("text/plain", "101\n\nn.a.\n104");
    document.activeElement!.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  });
  const was = own.business.epfEsicDetails.epfMonthlyData.map((m: any) => m.employeesRegistered);
  await kept(page, (d) => d.business.epfEsicDetails.epfMonthlyData.map((m: any) => m.employeesRegistered), [101, was[1], was[2], 104, ...was.slice(4)]);
});

test("the months of a year are added at once, without any figure", async ({ page, open }) => {
  const own = company("demo-meridian");
  own.business.epfEsicDetails.epfMonthlyData = own.business.epfEsicDetails.epfMonthlyData.filter((m: any) => m.period !== "FY2025");
  await open("/studio", { issuer: own });
  const part = await section(page, "Your business");
  await part.getByRole("button", { name: "Add the 12 months of Fiscal 2025" }).click();
  await kept(page, (d) => d.business.epfEsicDetails.epfMonthlyData.filter((m: any) => m.period === "FY2025").map((m: any) => Object.keys(m).sort().join()), Array(12).fill("month,period"));
  await kept(page, (d) => d.business.epfEsicDetails.epfMonthlyData.map((m: any) => m.month).slice(11, 14), ["March 2024", "April 2024", "May 2024"]);
  await expect(part.getByRole("button", { name: /Add the 12 months of Fiscal 2025/ })).toHaveCount(0);
});

test("a field is found by a word", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-norspin") });
  await page.getByRole("searchbox", { name: "Find a field" }).fill("pledge");
  await page.getByRole("search").getByRole("button", { name: "Pledged shares of the promoters" }).click();
  await expect(page.locator(".st-found")).toContainText("Pledged shares of the promoters");
  await page.getByRole("searchbox", { name: "Find a field" }).fill("zzzz");
  await expect(page.getByText("No field is called that.")).toBeVisible();
});

test("another company replaces the draft only after a question", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian") });
  await page.getByRole("button", { name: "Open the sample company" }).click();
  await expect(page.getByText("Your draft of Meridian Precision Components Limited in this browser will be replaced.", { exact: false })).toBeVisible();
  await kept(page, (d) => d.identity.legalName, "Meridian Precision Components Limited");
  await page.getByRole("button", { name: "Replace my draft" }).click();
  await kept(page, (d) => /^Norspin/i.test(d.identity.legalName), true);
});
