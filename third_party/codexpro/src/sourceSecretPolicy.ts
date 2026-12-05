import path from "node:path";
import { parser } from "@lezer/python";
import { firstSecretFinding, locateSecretFindings, type LocatedSecretFinding, type SecretFinding } from "./redact.js";

type PythonTree = ReturnType<typeof parser.parse>;
type PythonNode = ReturnType<PythonTree["resolveInner"]>;
type Span = { from: number; to: number; separatorAt: number };

// These two application identifiers were independently reviewed by the owner.
// They name entries in the local credential store, not the stored values.
// This is a fixed semantic fact, not an externally writable allowlist.
const REVIEWED_STORE_NAMES = new Map<string, string>([
  ["BRIDGE_TOKEN_CRED_NAME", "LocalDevMCPBridge/WindowsBridgeToken"],
  ["TUNNEL_TOKEN_CRED_NAME", "LocalDevMCPBridge/CloudflareTunnelToken"]
]);

function sameNode(a: PythonNode | null, b: PythonNode): boolean {
  return Boolean(a && a.name === b.name && a.from === b.from && a.to === b.to);
}

function valueSpan(source: string, finding: LocatedSecretFinding): Span | undefined {
  const separator = finding.rule === "generic-assignment" ? "=" :
    finding.rule === "generic-field" ? ":" : undefined;
  if (!separator) return undefined;
  const fragment = source.slice(finding.from, finding.to);
  const index = fragment.indexOf(separator);
  if (index < 0) return undefined;
  const tail = fragment.slice(index + 1);
  const from = finding.from + index + 1 + tail.length - tail.trimStart().length;
  return { from, to: finding.to, separatorAt: finding.from + index };
}

function exactCallee(node: PythonNode, span: Span): boolean {
  return node.from === span.from && node.to === span.to &&
    (node.name === "VariableName" || node.name === "MemberExpression") &&
    node.parent?.name === "CallExpression" &&
    sameNode(node.parent.firstChild, node);
}

function reviewedIdentifier(source: string, node: PythonNode, finding: LocatedSecretFinding): boolean {
  if (node.name !== "String" || node.parent?.name !== "AssignStatement" || node.nextSibling) return false;
  const name = node.parent.firstChild;
  if (!name || name.name !== "VariableName" || name.from !== finding.from ||
      name.nextSibling?.name !== "AssignOp" || !sameNode(name.nextSibling.nextSibling, node)) return false;
  const known = REVIEWED_STORE_NAMES.get(source.slice(name.from, name.to));
  if (known === undefined) return false;
  const literal = source.slice(node.from, node.to);
  return literal === JSON.stringify(known) || literal === "'" + known + "'";
}

export type PythonFindingClassification = "indirect_reference" | "control_flow" |
  "reviewed_identifier" | "literal_requires_review" | "credential_pattern" | "requires_review";

export function classifyPythonFinding(tree: PythonTree, source: string, finding: LocatedSecretFinding): PythonFindingClassification {
  const span = valueSpan(source, finding);
  if (!span) return "credential_pattern";

  if (finding.rule === "generic-field") {
    const colon = tree.resolveInner(span.separatorAt, 1);
    if (colon.name !== ":" || colon.from !== span.separatorAt ||
        colon.parent?.name !== "Body" || colon.parent.parent?.name !== "IfStatement" ||
        !/[\r\n]/.test(source.slice(colon.to, span.from))) return "requires_review";
    for (let node: PythonNode | null = tree.resolveInner(span.from, 1); node; node = node.parent) {
      if (exactCallee(node, span)) return "control_flow";
    }
    return "requires_review";
  }

  for (let node: PythonNode | null = tree.resolveInner(span.from, 1); node; node = node.parent) {
    if (node.from !== span.from || node.to !== span.to) continue;
    if (node.name === "String") {
      return reviewedIdentifier(source, node, finding) ? "reviewed_identifier" : "literal_requires_review";
    }
    if (exactCallee(node, span)) return "indirect_reference";
  }
  return "requires_review";
}

export function parseValidPython(source: string): PythonTree | undefined {
  try {
    const tree = parser.parse(source);
    let valid = true;
    tree.iterate({ enter(node) { if (node.type.isError) valid = false; } });
    return valid ? tree : undefined;
  } catch {
    return undefined;
  }
}

// Check typed assignments using the existing literal rules, not a second
// keyword dictionary. A type annotation does not turn a literal into a reference.
function findAnnotatedLiteral(tree: PythonTree, source: string): SecretFinding | undefined {
  let found: SecretFinding | undefined;
  tree.iterate({
    enter(ref) {
      if (found) return false;
      if (ref.name !== "AssignStatement") return;
      const target = ref.node.firstChild;
      if (!target || (target.name !== "VariableName" && target.name !== "MemberExpression")) return;
      const annotation = target.nextSibling;
      const operator = annotation?.nextSibling;
      const value = operator?.nextSibling;
      if (annotation?.name !== "TypeDef" || operator?.name !== "AssignOp" ||
          value?.name !== "String" || value.nextSibling) return;
      const normalized = source.slice(target.from, target.to) + " = " + source.slice(value.from, value.to);
      const finding = firstSecretFinding(normalized);
      if (finding) found = { rule: finding.rule, line: source.slice(0, target.from).split(/\r\n|\n|\r/).length };
    }
  });
  return found;
}

// The output scanner remains conservative. This separate source classifier
// corrects only proven syntax errors in the generic keyword detector.
// Named credentials and unknown findings never enter the syntax exception path.
export function firstSourceSecretFinding(source: string, filePath: string): SecretFinding | undefined {
  const isPython = path.extname(filePath).toLowerCase() === ".py";
  let tree: PythonTree | undefined;
  let parsed = false;
  for (const finding of locateSecretFindings(source)) {
    const result = { rule: finding.rule, line: finding.line };
    if (!isPython || (finding.rule !== "generic-assignment" && finding.rule !== "generic-field")) return result;
    if (!parsed) { tree = parseValidPython(source); parsed = true; }
    if (!tree) return result;
    const classification = classifyPythonFinding(tree, source, finding);
    if (classification !== "indirect_reference" && classification !== "control_flow" &&
        classification !== "reviewed_identifier") return result;
  }
  // The annotation pass only concerns names handled by the existing keyword rules.
  if (isPython && source.includes(":") && source.includes("=") &&
      /(?:api[_-]?key|token|secret|password|private[_-]?key)/i.test(source)) {
    if (!parsed) tree = parseValidPython(source);
    if (tree) return findAnnotatedLiteral(tree, source);
  }
  return undefined;
}
