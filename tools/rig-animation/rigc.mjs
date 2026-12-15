#!/usr/bin/env node
// Always use this project's pinned Bun, independent of the user's system version.
import {spawnSync} from 'node:child_process';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=dirname(fileURLToPath(import.meta.url));
const result=spawnSync(join(root,'node_modules/.bin/bun'),[join(root,'node_modules/@rig-c/core/bin/rigc.cjs'),...process.argv.slice(2)],{stdio:'inherit',env:{...process.env,PATH:join(root,'node_modules/.bin')+':'+process.env.PATH}});
if(result.error)throw result.error;
process.exit(result.status??1);
