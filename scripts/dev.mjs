import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const rootDir = resolve('.');
const backendDir = join(rootDir, 'backend');
const isWin = process.platform === 'win32';

const venvPython = isWin
  ? join(backendDir, '.venv', 'Scripts', 'python.exe')
  : join(backendDir, '.venv', 'bin', 'python');

const pythonBin = existsSync(venvPython) ? venvPython : 'python';

console.log('Starting Dellivery NDR Rescue Backend (http://127.0.0.1:8000)...');
const backend = spawn(pythonBin, ['-m', 'uvicorn', 'app.main:app', '--reload', '--host', '127.0.0.1', '--port', '8000'], {
  cwd: backendDir,
  stdio: 'inherit',
});

console.log('Starting Dellivery NDR Rescue Frontend (http://localhost:5173)...');
const npmCmd = isWin ? 'npm.cmd' : 'npm';
const frontend = spawn(npmCmd, ['--prefix', 'frontend', 'run', 'dev'], {
  cwd: rootDir,
  stdio: 'inherit',
  shell: isWin,
});

function shutdown() {
  backend.kill();
  frontend.kill();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

backend.on('exit', (code) => {
  if (code !== null && code !== 0) {
    console.error(`Backend exited with code ${code}`);
    frontend.kill();
    process.exit(code);
  }
});

frontend.on('exit', (code) => {
  if (code !== null && code !== 0) {
    console.error(`Frontend exited with code ${code}`);
    backend.kill();
    process.exit(code);
  }
});
