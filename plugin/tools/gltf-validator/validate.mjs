// SPDX-License-Identifier: GPL-2.0-or-later
// Runs the Khronos glTF validator on each file given and prints its JSON report, one line per file.
//
//   node plugin/tools/gltf-validator/validate.mjs FILE.glb...
//
// Setup (once): npm ci --prefix plugin/tools/gltf-validator
// Exit 0 when every file was validated (whatever the verdict: read `issues.numErrors` in the report),
// 1 when a file could not be read or the validator failed. plugin/tools/validate_package.py decides pass or fail.
import { readFile } from 'node:fs/promises';
import validator from 'gltf-validator';

const files = process.argv.slice(2);
if (files.length === 0) {
  console.error('usage: node validate.mjs FILE.glb...');
  process.exit(2);
}

for (const file of files) {
  try {
    const bytes = await readFile(file);
    // maxIssues 0: report every issue, never a truncated list. writeTimestamp false: reports compare equal.
    const report = await validator.validateBytes(new Uint8Array(bytes), {
      uri: file,
      maxIssues: 0,
      writeTimestamp: false,
    });
    console.log(JSON.stringify(report));
  } catch (error) {
    console.error(`${file}: ${error}`);
    process.exitCode = 1;
  }
}
