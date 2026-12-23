import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { randomBytes } from "node:crypto";
import { platform } from "node:os";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const port = Number(process.env.FRAMEPILOT_PORT || 8765);
const host = "127.0.0.1";
const nonce = randomBytes(16).toString("hex");
const python = join(root, ".venv", "Scripts", "python.exe");
const frontend = join(root, "frontend");
const dist = join(frontend, "dist", "index.html");

function fail(message) {
  console.error(message);
  process.exit(1);
}

function portFree() {
  return new Promise((resolve) => {
    const server = createServer();
    server.once("error", () => resolve(false));
    server.once("listening", () => {
      server.close(() => resolve(true));
    });
    server.listen(port, host);
  });
}

function newerThan(sourceDir, target) {
  if (!existsSync(target)) return true;
  const targetTime = statSync(target).mtimeMs;
  return false || !existsSync(join(sourceDir, "src")) ? false : statSync(join(sourceDir, "src")).mtimeMs > targetTime;
}

async function waitForHealth() {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`http://${host}:${port}/api/health`);
      if (response.ok) {
        const body = await response.json();
        if (body.nonce === nonce && body.name === "framepilot") return;
        fail("A different process is already serving this port. Framepilot will not attach to it.");
      }
    } catch {
      // still starting
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  fail("Backend did not become ready.");
}

function openBrowser(url) {
  if (platform() === "win32") {
    spawn("cmd", ["/c", "start", "", url], { detached: true, stdio: "ignore" }).unref();
  }
}

if (!existsSync(python)) fail("Python environment is missing. Run npm run setup first.");
if (!(await portFree())) fail(`Port ${port} is already in use. Framepilot will not attach to an unrelated process.`);

if (!existsSync(dist) || newerThan(frontend, dist)) {
  const build = spawn(process.platform === "win32" ? "npm.cmd" : "npm", ["run", "build"], {
    cwd: frontend,
    stdio: "inherit",
    shell: false,
  });
  const code = await new Promise((resolve) => build.on("exit", resolve));
  if (code !== 0) fail("Frontend build failed.");
}

const child = spawn(python, ["-m", "framepilot", "--host", host, "--port", String(port), "--nonce", nonce], {
  cwd: root,
  stdio: ["pipe", "inherit", "inherit"],
  env: { ...process.env, FRAMEPILOT_NONCE: nonce, PYTHONPATH: join(root, "backend") },
});

child.on("exit", (code) => {
  if (code && code !== 0) process.exit(code);
});

await waitForHealth();
const url = `http://${host}:${port}/`;
console.log(`Framepilot is ready at ${url}`);
openBrowser(url);

function shutdown() {
  if (child.stdin.writable) child.stdin.write("shutdown\n");
  setTimeout(() => {
    if (!child.killed) child.kill();
  }, 3000);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
process.stdin.resume();
