'use strict';

const SUITES = [
  './test_annotations_render.js',
  './test_index_handlers.js',
  './test_index_i18n.js',
  './test_admin_dashboard.js',
];

(async () => {
  let failed = 0;
  let checks = 0;
  for (const name of SUITES) {
    let suite;
    try {
      suite = await require(name)();
    } catch (err) {
      console.log(`  CRASH ${name}\n    ${err && err.stack ? err.stack.split('\n').slice(0, 3).join('\n    ') : err}`);
      failed++;
      continue;
    }
    checks += suite.passed + suite.failures.length;
    if (!suite.report()) failed++;
  }
  console.log(`\n${checks} verificari in ${SUITES.length} suite, ${failed} suite cu erori`);
  process.exit(failed ? 1 : 0);
})();
