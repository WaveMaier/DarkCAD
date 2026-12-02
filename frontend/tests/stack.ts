import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";

// The real stack of a test: the gateway program, which serves the built interface and starts the
// core's background service as its child. Nothing here is a stand-in.

const frontend = path.resolve(import.meta.dirname, "..");
const exe = process.platform === "win32" ? ".exe" : "";
const GATEWAY = path.resolve(frontend, `../gateway/target/debug/darkcad-gateway${exe}`);
const SERVICE = path.resolve(
  frontend,
  process.platform === "win32" ? "../core/.venv/Scripts/darkcad.exe" : "../core/.venv/bin/darkcad",
);
const ADDRESS_LINE = /^DARKCAD_GATEWAY_ADDR=(.+)$/;
const SECRET = "e2e-app-secret";

export class Stack {
  private gateway: ChildProcess | null = null;
  private port = 0;
  private readonly scratch = mkdtempSync(path.join(tmpdir(), "darkcad-e2e-"));
  /** The practice storage folder of this run. It does not exist until a test creates it. */
  private readonly storage = path.join(this.scratch, "11_DarkCAD");

  /** Address of the interface, with or without the app secret in the fragment. */
  url(withSecret = true): string {
    return `http://127.0.0.1:${this.port}/${withSecret ? `#secret=${SECRET}` : ""}`;
  }

  /** Starts the gateway. The first start picks a free port, a restart keeps it. */
  async start(): Promise<void> {
    const gateway = spawn(GATEWAY, [], {
      stdio: ["ignore", "pipe", "inherit"],
      env: {
        ...process.env,
        DARKCAD_GATEWAY_SERVICE_PROGRAM: SERVICE,
        DARKCAD_GATEWAY_SERVICE_ARGS: "dienst",
        DARKCAD_GATEWAY_APP_SECRET: SECRET,
        DARKCAD_GATEWAY_PORT: String(this.port),
        DARKCAD_GATEWAY_STATIC_DIR: path.join(frontend, "dist"),
        DARKCAD_GATEWAY_HEARTBEAT_INTERVAL_MS: "1000",
        DARKCAD_GATEWAY_SERVICE_RESTART_BACKOFF_MS: "300",
        DARKCAD_APP_DATA: path.join(this.scratch, "appdata"),
        DARKCAD_ABLAGE: this.storage,
      },
    });
    this.gateway = gateway;
    const address = await new Promise<string>((resolve, reject) => {
      const lines = createInterface({ input: gateway.stdout! });
      lines.once("line", (line) => {
        const found = ADDRESS_LINE.exec(line)?.[1];
        if (found) resolve(found);
        else reject(new Error(`the gateway did not announce its address: ${line}`));
      });
      gateway.once("exit", (code) => reject(new Error(`the gateway ended with code ${code} before it listened`)));
    });
    this.port = Number(address.split(":").pop());
  }

  /** Process id of the background service, the one child of the gateway. */
  servicePid(): number {
    const parent = this.gateway!.pid!;
    const listed =
      process.platform === "win32"
        ? execFileSync("powershell", ["-NoProfile", "-Command", `(Get-CimInstance Win32_Process -Filter "ParentProcessId=${parent}").ProcessId`])
        : execFileSync("pgrep", ["-P", String(parent)]);
    const pids = listed.toString().split(/\s+/).filter(Boolean).map(Number);
    if (pids.length !== 1) throw new Error(`expected one child of the gateway, found ${pids.length}`);
    return pids[0]!;
  }

  /** Ends the background service the hard way, as a crash would. */
  killService(): void {
    const pid = this.servicePid();
    if (process.platform === "win32") execFileSync("taskkill", ["/PID", String(pid), "/T", "/F"]);
    else process.kill(pid, "SIGKILL");
  }

  /** Creates the storage folder on disk. No program of the stack is told: the core has to notice. */
  createStorage(): void {
    mkdirSync(this.storage);
  }

  /** Removes the storage folder from disk, as silently. Nothing happens when it is not there. */
  removeStorage(): void {
    rmSync(this.storage, { recursive: true, force: true });
  }

  /** Ends the gateway and waits until it is gone. */
  async stopGateway(): Promise<void> {
    const gateway = this.gateway;
    if (!gateway || gateway.exitCode !== null) return;
    const gone = new Promise<void>((resolve) => gateway.once("exit", () => resolve()));
    gateway.kill();
    await gone;
    this.gateway = null;
  }

  async dispose(): Promise<void> {
    await this.stopGateway();
    rmSync(this.scratch, { recursive: true, force: true });
  }
}
