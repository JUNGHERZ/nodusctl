#!/usr/bin/env node
// nodusctl – starter of the npm package. nodusctl itself is the Python program next to this folder; this file finds a
// Python 3.9 or later and runs it with the same arguments, stdin, stdout and exit code. NODUS_PYTHON picks the Python.
'use strict';

const { spawn, spawnSync } = require('node:child_process');
const os = require('node:os');
const path = require('node:path');

const CLIENT = path.join(__dirname, '..', 'nodusctl');

function fail(code, message, hint) {
  process.stdout.write(JSON.stringify({ ok: false, command: 'nodusctl', error: { code, message, hint } }) + '\n');
  process.exit(1);
}

function pythonVersion(cmd, pre) {
  const r = spawnSync(cmd, [...pre, '-c', 'import sys; print(*sys.version_info[:2])'], {
    encoding: 'utf8',
    windowsHide: true,
  });
  if (r.error || r.status !== 0) return null;
  const [major, minor] = r.stdout.trim().split(/\s+/).map(Number);
  return Number.isInteger(major) && Number.isInteger(minor) ? [major, minor] : null;
}

function findPython() {
  const own = process.env.NODUS_PYTHON;
  const candidates = own
    ? [[own, []]]
    : [['python3', []], ['python', []], ...(process.platform === 'win32' ? [['py', ['-3']]] : [])];
  const tried = [];
  for (const [cmd, pre] of candidates) {
    const v = pythonVersion(cmd, pre);
    tried.push([cmd, ...pre].join(' ') + (v ? ` (${v.join('.')})` : ''));
    if (v && (v[0] > 3 || (v[0] === 3 && v[1] >= 9))) return [cmd, pre];
  }
  fail(
    'PYTHON_MISSING',
    `nodusctl needs Python 3.9 or later; tried: ${tried.join(', ')}`,
    'macOS: xcode-select --install or brew install python · Debian/Ubuntu: sudo apt install python3 · ' +
      'NODUS_PYTHON=/path/to/python3 picks one',
  );
}

const [cmd, pre] = findPython();
const child = spawn(cmd, [...pre, CLIENT, ...process.argv.slice(2)], { stdio: 'inherit', windowsHide: true });

// Ctrl-C reaches Python from the terminal by itself; a supervisor's SIGTERM or SIGHUP (an MCP client that stops
// `nodusctl mcp`, say) only reaches this process and is passed on
process.on('SIGINT', () => {});
for (const signal of ['SIGTERM', 'SIGHUP']) process.on(signal, () => child.kill(signal));

child.on('error', (e) => fail('PYTHON_FAILED', `Could not start ${cmd}: ${e.message}`, 'NODUS_PYTHON picks the Python'));
child.on('exit', (code, signal) => process.exit(signal ? 128 + (os.constants.signals[signal] || 0) : (code ?? 1)));
