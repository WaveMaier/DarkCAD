import { describe, expect, it } from "vitest";
import { AiEffort, AiKeyStatus, AiPermission, AiProvider, AiThinkingDisplay, OptimizerItemStatus, OptimizerMethod, TrainingRunMode, type OptimizerRecipe } from "../api/bscV8Adapter";
import { ageText, attachRefusal, creditText, capShare, connectionOf, createdSession, harnessStateText, keyRowState, keyTestText, signInNote, slashAction, optimizerHere, promptRefusal, selectable, sizeText, statusLine, tabOf, commitOk, recipeSteps, usdOk } from "./model";

// Sniper AI window (operator 21.11.2026): what the window shows of the owners' answers, nothing of its own.
describe("Darkma window model", () => {
  it("opens the tab the opening names, the Optimization tab only in Sniper Training (§13A.6); the AI tab otherwise", () => {
    expect([tabOf("?program=bsc&area=training&tab=opt"), tabOf("?program=bsc&area=training&module=p1"), tabOf(""), tabOf("?program=bsc&area=wallets&tab=opt"), tabOf("?program=project0&area=overview&tab=opt")])
      .toEqual(["opt", "ai", "ai", "ai", "ai"]);
    expect([optimizerHere("?program=bsc&area=training"), optimizerHere("?program=darknode&area=training"), optimizerHere("?tab=opt")]).toEqual([true, false, false]);
  });
  it("an item is clickable only when the owner's catalog says OPTIMIZABLE for the chosen mode", () => {
    const item = { status: OptimizerItemStatus.OPTIMIZABLE, selectableModes: [TrainingRunMode.REPLAY] } as never;
    expect([selectable(item, TrainingRunMode.REPLAY), selectable(item, TrainingRunMode.PAPER), selectable(item, undefined)]).toEqual([true, false, false]);
    expect(selectable({ status: OptimizerItemStatus.NO_EFFECT, selectableModes: [TrainingRunMode.REPLAY] } as never, TrainingRunMode.REPLAY)).toBe(false);
  });
  it("names the owner's cost account and settings; a value it does not send is a dash", () => {
    expect([creditText(undefined), creditText({ usedUsd: "36.60", capUsd: "100" } as never), creditText({ capUsd: "100" } as never)]).toEqual(["—", "$36.60 / $100", "— / $100"]);
    const anthropic = { provider: AiProvider.ANTHROPIC, modelId: "claude-opus-5-5", effort: AiEffort.HIGH, thinkingDisplay: AiThinkingDisplay.SUMMARY, ultracode: false, permission: AiPermission.ASK_BEFORE_WRITES } as never;
    expect(statusLine(anthropic, [], { usedUsd: "1.20", capUsd: "100" } as never, "Sniper · Training · Flap fast"))
      .toBe("claude-opus-5-5 · high · thinking summary · ultracode off · ask before writes · $1.20 / $100 · Sniper · Training · Flap fast");
    const local = { provider: AiProvider.OLLAMA, modelId: "qwen3", thinking: true, permission: AiPermission.READ_ONLY } as never;
    expect(statusLine(local, [], undefined, "Project 0 · Wallets")).toBe("ollama qwen3 · thinking on · ultracode n/a · read only · $0 · local · Project 0 · Wallets");
    expect(statusLine(undefined, [], undefined, "")).toBe("— · —");
    // AI-K04: the status line names the owner's subscription part (not billed); the window's credit stays short.
    const sub = { usedUsd: "1.20", capUsd: "10", subscriptionUsd: "1.20" } as never;
    expect([creditText(sub), creditText(sub, true), creditText({ usedUsd: "1.20", capUsd: "10" } as never, true)])
      .toEqual(["$1.20 / $10", "$1.20 / $10 (subscription $1.20, not billed)", "$1.20 / $10"]);
    expect(statusLine(anthropic, [], sub, "Sniper · Training"))
      .toBe("claude-opus-5-5 · high · thinking summary · ultracode off · ask before writes · $1.20 / $10 (subscription $1.20, not billed) · Sniper · Training");
  });
  it("operator 01.12.: /login and /logout are the sign-in commands, never a prompt; a decided sign-in names Anthropic's page", () => {
    expect(["/login", " /login\n", "/logout", "/login now", "/LOGIN", "login", ""].map(slashAction))
      .toEqual(["bsc.ai.login", "bsc.ai.login", "bsc.ai.logout", undefined, undefined, undefined, undefined]);
    expect([signInNote("COMPLETED", "outcome=APPLIED sign_in=started"), signInNote("COMPLETED", "outcome=APPLIED sign_in=waiting"),
      signInNote("COMPLETED", "outcome=APPLIED logout"), signInNote("REJECTED", "sign_in=started"), signInNote("COMPLETED", "xsign_in=startedx")])
      .toEqual(["Browser opened: authorize in Anthropic's page", "A sign-in waits: authorize in Anthropic's page", "", "", ""]);
  });
  it("AI-K13: a key row's state, its last test and the cap's share from the owner's values only", () => {
    const T = 1_793_000_000_000n, set = { status: AiKeyStatus.SET, detail: "" } as never;
    const row = (k: object) => keyRowState({ state: set, exhaustedReason: "", inUse: false, ...k } as never);
    expect([row({ enabled: false, inUse: true }), row({ exhaustedUnixMs: T + 60_000n, exhaustedReason: "credit balance too low" }), row({ state: { status: AiKeyStatus.INVALID, detail: "401 from Anthropic" } }),
      row({ inUse: true }), row({}), row({ state: undefined })])
      .toEqual([["off", "Off"], ["warn", "Used up since 2026-10-26 07:34 UTC · credit balance too low"], ["fail", "Invalid · 401 from Anthropic"], ["ok", "In use"], ["ok", "Ready"], ["fail", "—"]]);
    expect([keyTestText(undefined), keyTestText({ status: AiKeyStatus.SET, detail: "" } as never), keyTestText({ status: AiKeyStatus.SET, testedUnixMs: T, testOk: true, detail: "" } as never),
      keyTestText({ status: AiKeyStatus.SET, testedUnixMs: T, testOk: false, detail: "401" } as never), keyTestText({ status: AiKeyStatus.SET, testedUnixMs: T, testOk: false, detail: "" } as never)])
      .toEqual(["Not tested", "Not tested", "✓ accepted 2026-10-26 07:33 UTC", "✗ 401 2026-10-26 07:33 UTC", "✗ failed 2026-10-26 07:33 UTC"]);
    expect([capShare(undefined), capShare({ usedUsd: "5", capUsd: "20" } as never), capShare({ usedUsd: "30", capUsd: "20" } as never), capShare({ capUsd: "20" } as never),
      capShare({ usedUsd: "5", capUsd: "0" } as never), capShare({ usedUsd: "x", capUsd: "20" } as never)]).toEqual([undefined, 25, 100, undefined, undefined, undefined]);
  });
  it("AI-K13: Claude Code's line from the harness's state: Connected with Log out, Sign in while not signed in or not known", () => {
    expect(["SIGNED_IN", "LOGIN_EXPIRES", "NOT_SIGNED_IN", "SERVICE_NOT_RUNNING", "NOT_SUBSCRIPTION", "NOT_INSTALLED", "CHECKING", undefined].map(connectionOf))
      .toEqual([["g", "Connected", "logout"], ["a", "Login expires", "login"], ["", "Not connected", "login"], ["", "Not connected", "login"], ["r", "Not a subscription login", "login"],
        ["r", "Not installed", ""], ["a", "Checking", ""], ["", "—", ""]]);
  });
  it("operator 01.12.: the session a prompt without one opened, from the applied receipt only", () => {
    expect([createdSession("outcome=APPLIED action=bsc.ai.prompt resource=s-7 version=1 request_id=r"), createdSession("outcome=REJECTED_STALE resource=s-7"),
      createdSession("outcome=APPLIED action=bsc.ai.prompt resource=- version=1"), createdSession("outcome=APPLIED action=bsc.ai.prompt"), createdSession("xoutcome=APPLIED resource=s-7")])
      .toEqual(["s-7", undefined, undefined, undefined, undefined]);
  });
  it("AI-K04: names the harness's states; a state it does not know stays the owner's word", () => {
    expect(["SIGNED_IN", "LOGIN_EXPIRES", "NOT_SIGNED_IN", "NOT_SUBSCRIPTION", "NOT_INSTALLED", "SERVICE_NOT_RUNNING", "CHECKING", "UNKNOWN", "NEW_STATE", "", "constructor"].map(harnessStateText))
      .toEqual(["Signed in", "Login expires", "Not signed in", "Not a subscription login", "Not installed", "AI service not running", "Checking", "Unknown", "NEW_STATE", "—", "constructor"]);
  });
  it("MD v3.2 §7.9: an attachment is refused before its upload only by the owner's own bounds, with the reason", () => {
    // TEST_ONLY owner bounds and models.
    const limits = { attachmentMaxBytes: 7n * 1024n * 1024n, attachmentsPerPromptMax: 2, imagesPerSessionMax: 3, attachmentMediaTypes: ["image/png", "image/jpeg", "text/plain"] } as never;
    const reads = { modelId: "claude-opus-5-5", displayName: "Opus 5.5", imageInput: true } as never;
    const blind = { modelId: "qwen3", displayName: "", imageInput: false } as never;
    const png = { name: "shot.png", type: "image/png", size: 200_000 };
    expect(attachRefusal(png, limits, reads, 0, 0)).toBe("");
    expect(attachRefusal({ ...png, type: "image/svg+xml" }, limits, reads, 0, 0)).toBe("image/svg+xml is not admitted");
    expect(attachRefusal({ ...png, type: "" }, limits, reads, 0, 0)).toBe("Unknown type is not admitted");
    expect(attachRefusal(png, limits, blind, 0, 0)).toBe("qwen3 reads no images");
    expect(attachRefusal(png, limits, { modelId: "m" } as never, 0, 0)).toBe("Image input not reported for this model");
    expect(attachRefusal({ name: "run.log", type: "text/plain", size: 10 }, limits, blind, 0, 0)).toBe("");
    expect(attachRefusal({ ...png, size: 8 * 1024 * 1024 }, limits, reads, 0, 0)).toBe("Larger than 7.0 MB");
    expect(attachRefusal(png, limits, reads, 2, 0)).toBe("At most 2 attachments per prompt");
    expect(attachRefusal(png, limits, reads, 0, 3)).toBe("At most 3 images per session");
    // Without the owner's bounds nothing is checked here (the native check decides).
    expect(attachRefusal({ ...png, size: 1e9 }, undefined, reads, 99, 99)).toBe("");
    expect([sizeText(512), sizeText(2048), sizeText(200_000), sizeText(7n * 1024n * 1024n)]).toEqual(["512 B", "2.0 KB", "195 KB", "7.0 MB"]);
    expect([promptRefusal("äb", { promptMaxBytes: 3 } as never), promptRefusal("äbc", { promptMaxBytes: 3 } as never), promptRefusal("x".repeat(9), undefined)])
      .toEqual(["", "Text above 3 B · attach it as a text file", ""]);
  });
  it("ages on the display clock", () => {
    expect([ageText(1_000n, 30_000), ageText(0n, 600_000), ageText(0n, 7_200_000), ageText(0n, 172_800_000)]).toEqual(["now", "10m", "2h", "2d"]);
  });
});

describe("AI round (30.11.): the owner's input rules", () => {
  it("takes a memory commit of 7–64 lower-case hex and a cap in dollars with at most 2 places", () => {
    expect([commitOk("51d620b"), commitOk("51d620"), commitOk("51D620B5"), commitOk("a".repeat(64)), commitOk("a".repeat(65))]).toEqual([true, false, false, true, false]);
    expect([usdOk("25"), usdOk("25.5"), usdOk("25.55"), usdOk("25.555"), usdOk("025"), usdOk("-1"), usdOk("")]).toEqual([true, true, true, false, false, false, false]);
  });
});

describe("AI-O07: a recipe's steps", () => {
  it("names each step's method and its own budget, in order", () => {
    const r = { steps: [{ method: OptimizerMethod.GRID, budget: { case: "evaluations", value: 200n } }, { method: OptimizerMethod.TPE, budget: { case: "sharePpm", value: 500_000 } },
      { method: OptimizerMethod.RANDOM, budget: { case: undefined } }] } as unknown as OptimizerRecipe;
    expect(recipeSteps(r)).toBe("Grid 200 evals → TPE 50.0 % → Random —");
    expect(recipeSteps({ steps: [] } as unknown as OptimizerRecipe)).toBe("—");
  });
});
