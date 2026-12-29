import { pathToFileURL } from 'node:url';

const REQUIRED_SECTIONS = ['Summary', 'Evidence', 'Merge Danger'];

const TEMPLATE_BOILERPLATE_LINES = [
  /^\s*[-*]?\s*\*\*Before:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*After:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*Door:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*Blast Radius:\*\*\s*$/i,
];

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function extractSection(body, heading) {
  const pattern = new RegExp(
    `^#{1,6}\\s+${escapeRegex(heading)}\\s*$([\\s\\S]*?)(?=^#{1,6}\\s+|$(?![\\s\\S]))`,
    'im'
  );
  const match = body.match(pattern);
  return match ? match[1] : null;
}

function stripEmptyBoilerplate(content) {
  const withoutComments = content.replace(/<!--[\s\S]*?-->/g, '');
  const meaningfulLines = withoutComments
    .split('\n')
    .map((line) => line.trim())
    .filter(
      (line) =>
        line.length > 0 &&
        !TEMPLATE_BOILERPLATE_LINES.some((pattern) => pattern.test(line))
    );
  return meaningfulLines.join('\n');
}

export function validatePrBody(rawBody) {
  const body = (rawBody ?? '').replace(/\r\n/g, '\n');
  const errors = [];

  for (const section of REQUIRED_SECTIONS) {
    const content = extractSection(body, section);
    if (content === null) {
      errors.push(`Missing required section: "## ${section}".`);
      continue;
    }

    if (stripEmptyBoilerplate(content).length === 0) {
      errors.push(`Section "## ${section}" must not be empty.`);
    }
  }

  return { valid: errors.length === 0, errors };
}

function main() {
  const result = validatePrBody(process.env.PR_BODY ?? '');
  if (!result.valid) {
    console.error('PR template check failed:');
    for (const error of result.errors) {
      console.error(`- ${error}`);
    }
    process.exitCode = 1;
    return;
  }

  console.log('PR template check passed.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main();
}
