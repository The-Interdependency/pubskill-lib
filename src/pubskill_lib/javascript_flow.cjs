// Parse supplied source bytes only. The virtual compiler host never loads a project.
"use strict";
const fs = require("node:fs");
const path = require("node:path").posix;
const ts = require(process.argv[2]);
const texts = JSON.parse(fs.readFileSync(0, "utf8"));
const events = [];
const root = "/source/";
const files = new Map();
const locations = new Map();
const functions = new Map();
const ids = new Map();
const params = new Map();
const reassigned = new Set();
const invalidFiles = new Set();
const printer = ts.createPrinter({removeComments: true, newLine: ts.NewLineKind.LineFeed});

for (const [file, text] of Object.entries(texts)) {
  const absolute = root + file;
  let source;
  try {
    // Files acquire cross-file bindings only through an explicit relative import.
    source = ts.createSourceFile(absolute, text, {languageVersion: ts.ScriptTarget.Latest,
      setExternalModuleIndicator: sf => { sf.externalModuleIndicator = true; }}, true);
  } catch {
    events.push(["gap", file, 1, "JS/TS parser could not read this source"]);
    invalidFiles.add(absolute);
    continue;
  }
  if (source.parseDiagnostics.length) {
    for (const diagnostic of source.parseDiagnostics) {
      const line = 1 + source.getLineAndCharacterOfPosition(diagnostic.start || 0).line;
      events.push(["gap", file, line, "JS/TS syntax error TS" + diagnostic.code]);
    }
    invalidFiles.add(absolute);
  } else {
    files.set(absolute, source);
    locations.set(source, file);
    events.push(["analyzed", file]);
  }
}
const options = {allowJs: true, noLib: true, noEmit: true, types: [], target: ts.ScriptTarget.Latest,
                 jsx: ts.JsxEmit.Preserve, module: ts.ModuleKind.ESNext};
// Resolve a relative import only when the source set contains one candidate.
const suffixes = [".ts", ".tsx", ".js", ".jsx", ".mts", ".mjs", ".cts", ".cjs"];
function resolveLocal(specifier, from) {
  if (!specifier.startsWith("./") && !specifier.startsWith("../")) return undefined;
  const base = path.join(path.dirname(from), specifier);
  const choices = path.extname(base) ? [base] :
    suffixes.flatMap(ext => [base + ext, path.join(base, "index" + ext)]);
  const hits = choices.filter(file => files.has(file) || invalidFiles.has(file));
  if (hits.length !== 1 || !files.has(hits[0])) return undefined;
  return {resolvedFileName: hits[0], extension: path.extname(hits[0]), isExternalLibraryImport: false};
}
const host = {
  getCurrentDirectory: () => root, getCanonicalFileName: x => x, getNewLine: () => "\n",
  useCaseSensitiveFileNames: () => true, getDefaultLibFileName: () => "", writeFile() {},
  getSourceFile: file => files.get(file), fileExists: file => files.has(file),
  readFile: file => files.get(file)?.text, getDirectories: () => [],
  resolveModuleNames: (names, from) => names.map(name => resolveLocal(name, from)),
};
const program = ts.createProgram([...files.keys()], options, host);
const checker = program.getTypeChecker();
function line(n) { return 1 + n.getSourceFile().getLineAndCharacterOfPosition(n.getStart()).line; }
function gap(n, message) { events.push(["gap", locations.get(n.getSourceFile()), line(n), message]); }
function nameOf(n) { return n && ts.isIdentifier(n) ? n.text : undefined; }
function declaringName(n) {
  if (ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n)) return nameOf(n.name);
  if ((ts.isArrowFunction(n) || ts.isFunctionExpression(n)) && ts.isVariableDeclaration(n.parent))
    return nameOf(n.parent.name);
}
function index(n, scope, file) {
  if (ts.isTypeNode(n) || ts.isInterfaceDeclaration(n) || ts.isTypeAliasDeclaration(n)) return;
  function recordWrite(target) {
    if (ts.isIdentifier(target)) reassigned.add(checker.getSymbolAtLocation(target));
    else if (ts.isArrayLiteralExpression(target)) target.elements.forEach(recordWrite);
    else if (ts.isObjectLiteralExpression(target)) {
      for (const p of target.properties) {
        if (ts.isShorthandPropertyAssignment(p)) reassigned.add(checker.getShorthandAssignmentValueSymbol(p));
        else if (ts.isPropertyAssignment(p)) recordWrite(p.initializer);
        else if (ts.isSpreadAssignment(p)) recordWrite(p.expression);
      }
    } else if (ts.isSpreadElement(target)) recordWrite(target.expression);
    else if (ts.isBinaryExpression(target) && target.operatorToken.kind === ts.SyntaxKind.EqualsToken) recordWrite(target.left);
  }
  if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment &&
      n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) recordWrite(n.left);
  else if ((ts.isPostfixUnaryExpression(n) || ts.isPrefixUnaryExpression(n)) &&
           [ts.SyntaxKind.PlusPlusToken, ts.SyntaxKind.MinusMinusToken].includes(n.operator)) recordWrite(n.operand);
  else if (ts.isForInStatement(n) || ts.isForOfStatement(n)) recordWrite(n.initializer);

  if (ts.isClassDeclaration(n) || ts.isClassExpression(n)) {
    const name = nameOf(n.name);
    if (!name) { gap(n, "anonymous class scope unresolved"); return; }
    scope = [...scope, name];
  }
  if (ts.isFunctionLike(n)) {
    if (!n.body) return;
    const name = declaringName(n);
    if (!name) { gap(n, "anonymous function, computed member, or accessor scope unresolved"); return; }
    scope = [...scope, name];
    const id = file + "::" + scope.join(".");
    ids.set(id, (ids.get(id) || 0) + 1);
    functions.set(n, id);
  }
  ts.forEachChild(n, child => index(child, scope, file));
}
for (const [source, file] of locations) index(source, [], file);

function parameterName(p, i) { return nameOf(p.name) || ("$" + (i + 1)); }
function bindNames(binding, value) {
  if (ts.isIdentifier(binding)) {
    const symbol = checker.getSymbolAtLocation(binding);
    if (symbol) params.set(symbol, value);
  } else {
    for (const element of binding.elements) if (!ts.isOmittedExpression(element)) bindNames(element.name, value);
  }
}
for (const [n, id] of functions) {
  if (ids.get(id) !== 1) { gap(n, "multiple function definitions for " + id); continue; }
  events.push(["function", id, locations.get(n.getSourceFile()), line(n)]);
  n.parameters.forEach((p, i) => bindNames(p.name, id + "#param:" + parameterName(p, i)));
}

// Print a source expression while discarding comments, assertions and type arguments.
function expression(n) {
  if (!n) return "undefined";
  n = unwrap(n);
  const result = ts.transform(n, [context => {
    function removeTypes(node) {
      if (ts.isAsExpression(node) || ts.isTypeAssertionExpression(node) ||
          ts.isSatisfiesExpression(node) || ts.isNonNullExpression(node)) return removeTypes(node.expression);
      if (ts.isTypeNode(node)) return undefined;
      return ts.visitEachChild(node, removeTypes, context);
    }
    return removeTypes;
  }]);
  try { return printer.printNode(ts.EmitHint.Expression, result.transformed[0], n.getSourceFile()); }
  finally { result.dispose(); }
}

function directTarget(ref) {
  if (!ts.isIdentifier(ref)) return;
  let symbol = checker.getSymbolAtLocation(ref);
  if (reassigned.has(symbol)) return;
  if (symbol && (symbol.flags & ts.SymbolFlags.Alias)) {
    // Bind only a directly imported value declaration. Type-only exports and
    // barrel modules need additional resolution evidence.
    const imp = symbol.declarations?.[0];
    let importDecl = imp;
    while (importDecl && !ts.isImportDeclaration(importDecl)) importDecl = importDecl.parent;
    if (!importDecl || imp.isTypeOnly || importDecl.importClause?.isTypeOnly) return;
    const module = resolveLocal(importDecl.moduleSpecifier.text, ref.getSourceFile().fileName);
    symbol = checker.getAliasedSymbol(symbol);
    if (!module || symbol?.declarations?.[0]?.getSourceFile().fileName !== module.resolvedFileName) return;
  }
  if (reassigned.has(symbol)) return;
  if (symbol?.declarations?.length !== 1) return;
  const d = symbol.declarations[0];
  // Declarations from another script must be linked by an actual source import.
  if (d.getSourceFile() !== ref.getSourceFile() &&
      !(checker.getSymbolAtLocation(ref)?.flags & ts.SymbolFlags.Alias)) return;
  const fn = ts.isVariableDeclaration(d) && (d.parent.flags & ts.NodeFlags.Const) ? d.initializer : d;
  if (fn && functions.has(fn) && ids.get(functions.get(fn)) === 1) return fn;
}
function unwrap(n) {
  while (ts.isParenthesizedExpression(n) || ts.isNonNullExpression(n) ||
         ts.isAsExpression(n) || ts.isTypeAssertionExpression(n) || ts.isSatisfiesExpression(n)) n = n.expression;
  return n;
}
function sourceOf(n, fn, knownSymbol) {
  n = unwrap(n);
  if (n.kind === ts.SyntaxKind.ThisKeyword) return functions.get(fn) + "#this";
  if (ts.isPropertyAccessExpression(n)) {
    const base = sourceOf(n.expression, fn);
    if (base) return base + "." + n.name.text;
  }
  if (ts.isElementAccessExpression(n)) {
    const base = sourceOf(n.expression, fn);
    if (base) return base + "[" + expression(n.argumentExpression) + "]";
  }
  if (!ts.isIdentifier(n)) return;
  const symbol = knownSymbol || checker.getSymbolAtLocation(n);
  if (params.has(symbol)) return reassigned.has(symbol) ? undefined : params.get(symbol);
  const decl = symbol?.valueDeclaration || symbol?.declarations?.[0];
  if (!decl || !locations.has(decl.getSourceFile())) return;
  if (decl.getSourceFile() !== n.getSourceFile()) return;
  if (decl.pos >= fn.pos && decl.end <= fn.end) return;
  for (let scope = decl.parent; scope; scope = scope.parent) {
    if (functions.has(scope)) return functions.get(scope) + "#binding:" + n.text;
  }
  return locations.get(decl.getSourceFile()) + "#binding:" + n.text;
}

function protocol(fn) {
  const async = fn.modifiers?.some(m => m.kind === ts.SyntaxKind.AsyncKeyword);
  if (fn.asteriskToken) return async ? "async_iterator" : "iterator";
  if (async) return "promise";
}

function analyze(fn, id) {
  const file = locations.get(fn.getSourceFile());
  const consume = (port, kind, n) => events.push(["consume", id, port, kind, file, line(n)]);
  const emit = (port, kind, n, value) => events.push(["emit", id, port, kind, file, line(n), expression(value)]);
  function write(target, n, value) {
    const port = sourceOf(target, fn);
    // Assigning a parameter's own binding is local. Mutating its fields is outward.
    if (port && !(ts.isIdentifier(target) && port.startsWith(id + "#param:"))) {
      emit(port, "write", n, value);
    } else if (ts.isPropertyAccessExpression(target) || ts.isElementAccessExpression(target)) {
      gap(n, "mutation receiver or alias unresolved");
    }
    if (ts.isPropertyAccessExpression(target) || ts.isElementAccessExpression(target)) {
      visit(target.expression);
      if (ts.isElementAccessExpression(target)) visit(target.argumentExpression);
    }
  }
  function call(n, used) {
    const ref = unwrap(n.expression);
    const dest = directTarget(ref);
    if (dest) {
      const target = functions.get(dest);
      consume(target, "call", n);
      if (used) {
        const result = protocol(dest);
        consume(target + "#" + (result || "return"), "call_result", n);
        if (result === "promise" && ts.isAwaitExpression(n.parent)) consume(target + "#return", "await_result", n);
      }
      let variableArity = false;
      n.arguments.forEach((arg, i) => {
        variableArity ||= ts.isSpreadElement(arg);
        if (variableArity || dest.parameters.some(p => !!p.dotDotDotToken)) {
          if (i === 0 || ts.isSpreadElement(arg)) gap(arg, "spread/rest argument binding unresolved");
        } else if (dest.parameters[i]) {
          emit(target + "#param:" + parameterName(dest.parameters[i], i), "argument", arg, arg);
        } else {
          gap(arg, "argument has no corresponding declared parameter");
        }
      });
    } else {
      const globalConsole = ts.isPropertyAccessExpression(ref) && ts.isIdentifier(ref.expression) &&
        ref.expression.text === "console" && !checker.getSymbolAtLocation(ref.expression);
      if (globalConsole && ["log", "info", "warn", "error"].includes(ref.name.text)) {
        const stream = ["warn", "error"].includes(ref.name.text) ? "stream:stderr" : "stream:stdout";
        events.push(["emit", id, stream, "write", file, line(n), n.arguments.map(expression).join(", ")]);
      } else {
        const source = n.getSourceFile();
        const start = source.getLineAndCharacterOfPosition(n.getStart());
        let site = id + "#call:" + (start.line + 1) + ":" + start.character;
        // Nested calls can start at the same source character (factory()(x)).
        // Add the span end when this is a longer call at the same start.
        let base = ref;
        while (ts.isPropertyAccessExpression(base) || ts.isElementAccessExpression(base)) base = unwrap(base.expression);
        if (ts.isCallExpression(base) && base.getStart() === n.getStart()) {
          const end = source.getLineAndCharacterOfPosition(n.end);
          site += "@" + (end.line + 1) + ":" + end.character;
        }
        n.arguments.forEach((arg, i) => {
          emit(site + "#arg:" + i, "callsite_argument", arg, arg);
          if (ts.isSpreadElement(arg)) gap(arg, "spread argument binding unresolved");
        });
        if (used) consume(site + "#result", "callsite_result", n);
        gap(n, "call target or effects unresolved: " + expression(ref));
        visit(ref);
      }
    }
    n.arguments.forEach(arg => visit(arg));
  }
  function visit(n, used = true) {
    if (!n || ts.isTypeNode(n) || ts.isFunctionLike(n) || ts.isClassLike(n) ||
        ts.isInterfaceDeclaration(n) || ts.isTypeAliasDeclaration(n)) return;
    if (ts.isReturnStatement(n) || ts.isThrowStatement(n)) {
      const kind = ts.isReturnStatement(n) ? "return" : "throw";
      let crossesBoundary = true;
      for (let child = n, parent = n.parent; parent && parent !== fn; child = parent, parent = parent.parent) {
        if (!ts.isTryStatement(parent)) continue;
        if (kind === "throw" && child === parent.tryBlock && parent.catchClause) {
          crossesBoundary = false;
          break;
        }
        if (parent.finallyBlock && child !== parent.finallyBlock) {
          crossesBoundary = false;
          gap(n, kind + " completion through finally unresolved");
          break;
        }
      }
      if (crossesBoundary) emit(id + "#" + kind, kind, n, n.expression);
      visit(n.expression); return;
    }
    if (ts.isYieldExpression(n)) {
      emit(id + "#yield", n.asteriskToken ? "yield_from" : "yield", n, n.expression); visit(n.expression); return;
    }
    if (ts.isExpressionStatement(n)) { visit(n.expression, false); return; }
    if (ts.isVoidExpression(n)) { visit(n.expression, false); return; }
    if (ts.isForStatement(n)) {
      visit(n.initializer, false); visit(n.condition); visit(n.incrementor, false); visit(n.statement); return;
    }
    if (ts.isBinaryExpression(n)) {
      const operator = n.operatorToken.kind;
      if (operator === ts.SyntaxKind.CommaToken) { visit(n.left, false); visit(n.right, used); return; }
      if ([ts.SyntaxKind.AmpersandAmpersandToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken].includes(operator)) {
        visit(n.left); visit(n.right, used); return;
      }
    }
    if (ts.isConditionalExpression(n)) { visit(n.condition); visit(n.whenTrue, used); visit(n.whenFalse, used); return; }
    if (ts.isParenthesizedExpression(n) || ts.isAsExpression(n) ||
        ts.isTypeAssertionExpression(n) || ts.isNonNullExpression(n) || ts.isSatisfiesExpression(n)) {
      visit(n.expression, used); return;
    }
    if (ts.isCallExpression(n)) { call(n, used); return; }
    if (ts.isNewExpression(n)) gap(n, "constructor effects unresolved");
    if (ts.isJsxElement(n) || ts.isJsxSelfClosingElement(n)) gap(n, "JSX component or runtime effects unresolved");
    if (ts.isVariableDeclaration(n) || ts.isBindingElement(n) || ts.isParameter(n)) {
      visit(n.initializer);
      if (ts.isBindingPattern(n.name)) n.name.elements.forEach(el => visit(el));
      return;
    }
    if (ts.isPropertyAssignment(n)) { if (ts.isComputedPropertyName(n.name)) visit(n.name.expression); visit(n.initializer); return; }
    if (ts.isShorthandPropertyAssignment(n)) {
      const symbol = checker.getShorthandAssignmentValueSymbol(n);
      const port = sourceOf(n.name, fn, symbol);
      if (port) consume(port, "read", n.name);
      else if (!symbol) gap(n, "shorthand property binding unresolved");
      return;
    }
    if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment &&
        n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) {
      if (n.operatorToken.kind !== ts.SyntaxKind.EqualsToken) visit(n.left);
      write(n.left, n, n.operatorToken.kind === ts.SyntaxKind.EqualsToken ? n.right : n); visit(n.right); return;
    }
    if ((ts.isPostfixUnaryExpression(n) || ts.isPrefixUnaryExpression(n)) &&
        [ts.SyntaxKind.PlusPlusToken, ts.SyntaxKind.MinusMinusToken].includes(n.operator)) {
      visit(n.operand); write(n.operand, n, n); return;
    }
    if (ts.isDeleteExpression(n)) { write(n.expression, n, n); return; }
    if (ts.isPropertyAccessExpression(n) || ts.isElementAccessExpression(n)) {
      const port = sourceOf(n, fn);
      if (port) consume(port, "read", n);
      visit(n.expression);
      if (ts.isElementAccessExpression(n)) visit(n.argumentExpression);
      return;
    }
    if (ts.isIdentifier(n) || n.kind === ts.SyntaxKind.ThisKeyword) {
      const port = sourceOf(n, fn);
      if (port) consume(port, "read", n);
      else if (ts.isIdentifier(n) && n.text !== "undefined") {
        const symbol = checker.getSymbolAtLocation(n);
        const decl = symbol?.valueDeclaration || symbol?.declarations?.[0];
        if (params.has(symbol) && reassigned.has(symbol)) gap(n, "reassigned parameter binding unresolved: " + n.text);
        else if (!decl || decl.getSourceFile() !== n.getSourceFile()) gap(n, "external binding unresolved: " + n.text);
      }
      return;
    }
    ts.forEachChild(n, child => visit(child));
  }
  const result = protocol(fn);
  if (result) events.push(["emit", id, id + "#" + result, "call_protocol", file, line(fn), result]);
  fn.parameters.forEach(p => visit(p));
  if (ts.isArrowFunction(fn) && !ts.isBlock(fn.body)) emit(id + "#return", "return", fn.body, fn.body);
  visit(fn.body);
}
for (const [fn, id] of functions) {
  if (ids.get(id) !== 1) continue;
  const start = events.length;
  try { analyze(fn, id); }
  catch {
    events.length = start;
    gap(fn, "JS/TS function analysis could not complete");
  }
}
process.stdout.write(JSON.stringify(events));
