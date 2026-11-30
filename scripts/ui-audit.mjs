import fs from 'node:fs';
import path from 'node:path';

const WEB_SRC = path.resolve(process.cwd(), 'apps/web/src');

const EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u;
const GRADIENT_RE = /linear-gradient|radial-gradient/i;
const SPARKLES_RE = /\bSparkles\b/;
const FORBIDDEN_IMPORT_RE = /from\s+['"](?:lucide-react|recharts)['"]/;
const BORDER_RADIUS_RE = /border-radius\s*:\s*(\d+)px/g;
const BOX_SHADOW_RE = /box-shadow\s*:\s*([^;]+)/g;
// Exclamation marks in quoted strings or JSX text (excluding !=, !==, !important, !expr, and test files)
const EXCLAMATION_STRING_RE = /(['"`])(?:(?=(\\?))\2.)*?!\1/g;

function walk(dir) {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === 'test' || entry.name === '__snapshots__' || entry.name === 'fixtures') {
        continue;
      }
      files.push(...walk(full));
    } else if (/\.(ts|tsx|css)$/.test(entry.name)) {
      files.push(full);
    }
  }
  return files;
}

const violations = [];

for (const file of walk(WEB_SRC)) {
  const rel = path.relative(process.cwd(), file);
  const content = fs.readFileSync(file, 'utf-8');
  const lines = content.split('\n');

  lines.forEach((line, idx) => {
    const ln = idx + 1;
    if (EMOJI_RE.test(line)) {
      violations.push(`${rel}:${ln}: forbidden emoji character`);
    }
    if (SPARKLES_RE.test(line)) {
      violations.push(`${rel}:${ln}: forbidden Sparkles reference`);
    }
    if (GRADIENT_RE.test(line)) {
      violations.push(`${rel}:${ln}: forbidden gradient`);
    }
    if (FORBIDDEN_IMPORT_RE.test(line)) {
      violations.push(`${rel}:${ln}: forbidden legacy UI import`);
    }

    let m;
    while ((m = BORDER_RADIUS_RE.exec(line)) !== null) {
      if (Number(m[1]) > 4) {
        violations.push(`${rel}:${ln}: border-radius ${m[1]}px > 4px`);
      }
    }
    BORDER_RADIUS_RE.lastIndex = 0;

    while ((m = BOX_SHADOW_RE.exec(line)) !== null) {
      const val = m[1].trim();
      if (val !== 'none') {
        const pxMatches = [...val.matchAll(/(\d+(?:\.\d+)?)px/g)].map((x) => Number(x[1]));
        const blur = pxMatches[2] ?? 0;
        if (blur > 2) {
          violations.push(`${rel}:${ln}: box-shadow blur ${blur}px > 2px`);
        }
      }
    }
    BOX_SHADOW_RE.lastIndex = 0;

    if (file.endsWith('.tsx') || file.endsWith('.ts')) {
      const stripped = line.replace(/\/\/.*$/, '');
      if (EXCLAMATION_STRING_RE.test(stripped)) {
        violations.push(`${rel}:${ln}: exclamation mark in string literal`);
      }
      EXCLAMATION_STRING_RE.lastIndex = 0;
    }
  });
}

if (violations.length > 0) {
  console.error('UI audit failed:\n' + violations.join('\n'));
  process.exit(1);
}

console.log('UI audit passed (0 violations).');
