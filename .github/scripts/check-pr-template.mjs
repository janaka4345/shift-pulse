import { pathToFileURL } from 'node:url';

const REQUIRED_SECTIONS = ['Summary', 'Evidence', 'Merge Danger'];

const TEMPLATE_BOILERPLATE_LINES = [
  /^\s*[-*]?\s*\*\*Before:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*After:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*Door:\*\*\s*$/i,
  /^\s*[-*]?\s*\*\*Blast Radius:\*\*\s*$/i,
];

function extractSection(body, heading) {
  const target = heading.toLowerCase();
  const lines = body.split('\n');
  let inFence = false;
  let fenceChar = '';
  let sectionLevel = null;
  const captured = [];

  for (const line of lines) {
    const fenceMatch = line.match(/^\s*(`{3,}|~{3,})/);
    if (fenceMatch) {
      if (!inFence) {
        inFence = true;
        fenceChar = fenceMatch[1][0];
      } else if (fenceMatch[1][0] === fenceChar) {
        inFence = false;
        fenceChar = '';
      }
    }

    if (!inFence) {
      const headingMatch = line.match(/^(#{1,6})\s+(.+?)\s*$/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        const title = headingMatch[2].toLowerCase();

        if (sectionLevel === null) {
          if (title === target) {
            sectionLevel = level;
          }
          continue;
        }

        if (level <= sectionLevel) {
          break;
        }
      }
    }

    if (sectionLevel !== null) {
      captured.push(line);
    }
  }

  return sectionLevel === null ? null : captured.join('\n');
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
