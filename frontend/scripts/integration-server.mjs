import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const python=path.join(root,'backend','.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
const child=spawn(python,[path.join(root,'frontend/scripts/integration_server.py')],{cwd:path.join(root,'backend'),stdio:'inherit',env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}});
process.on('SIGTERM',()=>child.kill());process.on('SIGINT',()=>child.kill());child.on('exit',code=>process.exit(code??1));
