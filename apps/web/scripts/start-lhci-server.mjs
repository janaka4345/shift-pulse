import { cpSync, existsSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const webDir = path.resolve(import.meta.dirname, '..');
const standaloneServer = path.join(webDir, '.next', 'standalone', 'server.js');

if (existsSync(standaloneServer)) {
  const standaloneDir = path.join(webDir, '.next', 'standalone');
  const targetStatic = path.join(standaloneDir, '.next', 'static');
  const sourceStatic = path.join(webDir, '.next', 'static');
  if (existsSync(sourceStatic)) {
    mkdirSync(path.dirname(targetStatic), { recursive: true });
    cpSync(sourceStatic, targetStatic, { recursive: true, force: true });
  }

  const sourcePublic = path.join(webDir, 'public');
  const targetPublic = path.join(standaloneDir, 'public');
  if (existsSync(sourcePublic)) {
    cpSync(sourcePublic, targetPublic, { recursive: true, force: true });
  }

  const child = spawn(process.execPath, [standaloneServer], {
    cwd: standaloneDir,
    env: { ...process.env, PORT: '3000', HOSTNAME: '127.0.0.1' },
    stdio: 'inherit',
  });
  child.on('exit', (code) => process.exit(code ?? 0));
} else {
  const child = spawn('pnpm', ['run', 'start'], {
    cwd: webDir,
    env: { ...process.env, PORT: '3000', HOSTNAME: '127.0.0.1' },
    stdio: 'inherit',
    shell: process.platform === 'win32',
  });
  child.on('exit', (code) => process.exit(code ?? 0));
}
