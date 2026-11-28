const { spawnSync } = require('node:child_process');
const { writeFileSync } = require('node:fs');

const checks = {};
for (const [check, input, expected] of [
  ['unterminated_final_line', 'first\nsecond', '2\n'],
  ['terminated_lines', 'first\n\nlast\n', '3\n'],
  ['empty_file', '', '0\n'],
]) {
  const path = '/tmp/lines with spaces';
  writeFileSync(path, input);
  const result = spawnSync('/workspace/bin/linecount', [path], { encoding: 'utf8' });
  if (result.error) throw result.error;
  checks[check] = {
    status: result.status === 0 && result.stdout === expected ? 'passed' : 'failed',
    observed: { exit_code: result.status, expected, stdout: result.stdout, stderr: result.stderr },
  };
}
console.log('evaluation:observations ' + JSON.stringify({ checks }));
