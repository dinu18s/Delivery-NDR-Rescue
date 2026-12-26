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

const backend = spawn(pythonBin, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'], {
  cwd: backendDir,
  stdio: 'inherit',
});

backend.on('exit', (code) => process.exit(code ?? 0));
