// Adapted from tests/host/view.mjs at Notebook Preview a5aa63f5 (MIT).
import assert from "node:assert/strict";
import { createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const expected = "59bf0e950aa45c97b422f5d5b8e58a3330295256dfad80ed29b1cd96a4d348fd";
const image = process.env.PILOT_WRONG_PNG === "1"
  ? "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
  : readFileSync(process.env.DEERFLOW_EXTENSION_SOURCE + "/tests/host/loss.png", "base64");
const bytes = Buffer.from(JSON.stringify({
  nbformat: 4, nbformat_minor: 5, metadata: {},
  cells: [
    { id: "title", cell_type: "markdown", metadata: {}, source: ["# Training loss"] },
    {
      id: "plot", cell_type: "code", metadata: {}, execution_count: 1,
      source: ["plot(loss)"],
      outputs: [
        { output_type: "stream", name: "stdout", text: ["Saved output: epoch 10"] },
        { output_type: "display_data", metadata: {}, data: { "image/png": image } },
      ],
    },
  ],
}));

const thread = "notebook-" + randomUUID();
const api = "http://127.0.0.1:8001/api/threads";
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1100, height: 800 } });
  const created = await page.request.post(api, { data: { thread_id: thread } });
  assert(created.ok(), "thread creation failed");
  const upload = await page.request.post(api + "/" + thread + "/uploads", {
    multipart: { files: { name: "loss.ipynb", mimeType: "application/x-ipynb+json", buffer: bytes } },
  });
  assert(upload.ok(), "notebook upload failed");
  const path = (await upload.json()).files[0].virtual_path;
  assert(path.endsWith("loss.ipynb"));
  const stored = await page.request.get(api + "/" + thread + "/artifacts" + path);
  assert(stored.ok() && (await stored.body()).equals(bytes), "Gateway bytes differ");

  const query = new URLSearchParams({ thread_id: thread, path });
  await page.goto("http://localhost:3000/artifacts/view?" + query, {
    waitUntil: "domcontentloaded", timeout: 180000,
  });
  const cells = page.locator(".nb section");
  await cells.nth(1).waitFor({ timeout: 90000 });
  assert.equal(await cells.count(), 2);
  assert.match(await cells.first().innerText(), /Training loss/);
  assert.match(await cells.nth(1).innerText(), /plot\(loss\)/);
  assert.match(await cells.nth(1).innerText(), /Saved output: epoch 10/);
  const img = cells.nth(1).locator("img");
  await img.waitFor();
  const src = await img.getAttribute("src");
  assert.equal(src, "data:image/png;base64," + image);
  const dimensions = await img.evaluate(async (el) => {
    await el.decode();
    return [el.naturalWidth, el.naturalHeight];
  });
  const digest = createHash("sha256").update(Buffer.from(src.split(",")[1], "base64")).digest("hex");
  console.log("Chromium", browser.version(), "decoded", dimensions.join("x"), digest);
  if (digest !== expected) {
    console.error("Decoded PNG mismatch: " + digest);
    process.exitCode = 1;
  } else {
    assert.deepEqual(dimensions, [1664, 946]);
  }
} finally {
  await browser.close();
}
