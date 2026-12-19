"""Bounded, read-only static project graph. Never load project modules."""
import ast
import os
import posixpath
import re
from pathlib import Path
from . import coding

JS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def build(folder):
    root = coding.target(folder, ".")
    nodes, edges, files = [], set(), {}
    ids = {}
    references = set()

    def external(owner, target, name):
        if target is not None:
            if len(references) >= 30000:
                raise OverflowError
            references.add((owner, target, name))

    skipped = total = scanned = 0
    limited = False

    def add(parent, name, kind, line=0):
        key = (parent, name)
        if key not in ids:
            if len(nodes) >= 12000:
                raise OverflowError
            ids[key] = len(nodes)
            nodes.append(dict(parent=parent, name=name, kind=kind, line=line))
        return ids[key]

    def link(src, dst, kind):
        if dst is not None and src != dst:
            if len(edges) >= 30000:
                raise OverflowError
            edges.add((src, dst, kind))

    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in coding.SKIP
                         and not (Path(base)/d).is_symlink())
        scanned += 1 + len(names)
        if scanned > 20000 or len(files) >= 800:
            limited = True
            break
        for name in sorted(names):
            if name.startswith(".") or not name.endswith((".py", *JS)):
                continue
            path = Path(base)/name
            rel = path.relative_to(root)
            if path.is_symlink() or not path.is_file():
                continue
            if len(files) >= 800 or len(rel.parts) > 40 or len(nodes) > 11000:
                limited = True
                break
            parent = -1
            for part in rel.parts[:-1]:
                parent = add(parent, part, "folder")
            files[rel.as_posix()] = add(parent, name, "file")

    def module(path):
        return files.get(path+".py", files.get(path+"/__init__.py"))

    for path, fid in files.items():
        try:
            text = coding.read(coding.target(folder, path))
            total += len(text)
            if total > 8000000:
                limited = True
                break
            base = posixpath.dirname(path)
            if path.endswith(".py"):
                tree = ast.parse(text)
                aliases, imported = {}, {}
                class Visitor(ast.NodeVisitor):
                    owner = fid

                    def visit_Import(self, node):
                        for item in node.names:
                            target = module(item.name.replace(".", "/"))
                            aliases[item.asname or item.name] = target
                            link(self.owner, target, "imports")

                    def visit_ImportFrom(self, node):
                        prefix = base.split("/") if base and node.level else []
                        if node.level > 1:
                            prefix = prefix[:max(0,len(prefix)-node.level+1)]
                        if node.module:
                            prefix.extend(node.module.split("."))
                        for item in node.names:
                            target = module("/".join([*prefix, item.name]))
                            if target is None:
                                target = module("/".join(prefix))
                                imported[item.asname or item.name] = item.name
                            aliases[item.asname or item.name] = target
                            link(self.owner, target, "imports")

                    def visit_Call(self, node):
                        func = node.func
                        if isinstance(func, ast.Name):
                            dest = aliases.get(func.id)
                            scope = self.owner
                            while dest is None and scope >= 0:
                                dest = ids.get((scope, func.id))
                                scope = nodes[scope]["parent"]
                            if func.id in imported:
                                external(self.owner, dest, imported[func.id])
                            else:
                                link(self.owner, dest, "calls")
                        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                            obj = func.value.id
                            dest = (ids.get((nodes[self.owner]["parent"], func.attr))
                                    if obj in ("self", "cls") else aliases.get(obj))
                            if obj in ("self", "cls"):
                                link(self.owner, dest, "calls")
                            else:
                                external(self.owner, dest, func.attr)
                        self.generic_visit(node)

                    def enter(self, node):
                        parent = self.owner
                        self.owner = ids[parent, node.name]
                        self.generic_visit(node)
                        self.owner = parent

                    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = enter

                def declare(node, parent):
                    if isinstance(node, DEFS):
                        parent = add(parent, node.name, "class" if isinstance(node, ast.ClassDef)
                                     else "function", node.lineno)
                    for child in ast.iter_child_nodes(node):
                        declare(child, parent)
                declare(tree, fid)
                Visitor().visit(tree)
            else:
                modules = {}
                for spec in re.findall(r"""(?:\bfrom\s*|\bimport\s*|\brequire\s*\(\s*)['"](\.[^'"\n]+)['"]""", text):
                    dest = posixpath.normpath(posixpath.join(base, spec))
                    for suffix in ("", *JS, *("/index"+ext for ext in JS)):
                        if dest+suffix in files:
                            modules[spec] = files[dest+suffix]
                            link(fid, modules[spec], "imports")
                            break
                imported = {}
                for bindings, spec in re.findall(r"""\bimport\s*\{([^}]{1,2000})\}\s*from\s*['"](\.[^'"\n]+)['"]""", text):
                    if spec in modules:
                        for binding in bindings.split(","):
                            names = binding.strip().split()
                            if names:
                                imported[names[-1]] = (modules[spec], names[0])
                symbols = {}
                rows = text.splitlines()
                for line, row in enumerate(rows, 1):
                    match = re.match(r"\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(class|function|const|let|var)\s+([\w$]+)", row)
                    if match:
                        kind, name = match.groups()
                        if kind in ("class", "function") or "=>" in row or "= function" in row:
                            symbols[line] = add(fid, name, "class" if kind=="class" else "function", line)
                owner = fid
                for line, row in enumerate(rows, 1):
                    owner = symbols.get(line, owner)
                    for name in re.findall(r"\b([a-zA-Z_$][\w$]*)\s*\(", row):
                        if name in imported:
                            external(owner, *imported[name])
                        else:
                            link(owner, ids.get((fid, name)), "calls")
                    if row.startswith("}") or (line in symbols and row.rstrip().endswith(";")):
                        owner = fid
        except (SyntaxError, ValueError, OSError, RecursionError):
            skipped += 1
        except OverflowError:
            limited = True
            break
    for owner, target, name in sorted(references):
        if len(edges) >= 30000:
            limited = True
            break
        link(owner, ids.get((target, name), target), "calls")
    return dict(nodes=nodes, edges=sorted(edges), skipped=skipped, limited=limited, files=len(files))


def paths(graph):
    """Each node's readable path: folders and files joined by "/", symbols after a ":" (core/pdf.py:_Face.subset)."""
    nodes, out = graph["nodes"], []
    for n in nodes:
        parent = n["parent"]
        if parent < 0:
            out.append(n["name"])
        else:
            base, kind = out[parent], nodes[parent]["kind"]
            sep = "/" if kind == "folder" else ":" if kind == "file" else "."
            out.append(base + sep + n["name"])
    return out


def outline(graph, focus=-1, budget=24000):
    """The map as compact text for a model: the files and their symbols, the links between files,
    and every symbol-level link inside the focus. Names and links only, never file contents."""
    nodes, edges = graph["nodes"], graph["edges"]
    path = paths(graph)

    def file_of(i):
        while i >= 0 and nodes[i]["kind"] not in ("file", "folder"):
            i = nodes[i]["parent"]
        return i

    def inside(i, root):
        while i >= 0:
            if i == root:
                return True
            i = nodes[i]["parent"]
        return root < 0
    symbols = {}
    for i, n in enumerate(nodes):
        if n["kind"] in ("class", "function") and nodes[n["parent"]]["kind"] == "file":
            symbols.setdefault(n["parent"], []).append(n["name"])
    links = {}
    for a, b, kind in edges:
        fa, fb = file_of(a), file_of(b)
        if fa != fb and fa >= 0 and fb >= 0:
            links.setdefault((fa, fb), set()).add(kind)
    head = [f"Project map: {graph['files']} files, {len(edges)} links (static scan: Python imports and calls, "
            "estimated JS/TS links). Paths: folder/file.py:Class.method."]
    if graph.get("limited"):
        head.append("The scan stopped at its size limit, so the map is partial.")
    if focus >= 0:
        head.append(f"The user is looking at {path[focus]} ({nodes[focus]['kind']}).")
    detail = []
    if focus >= 0:  # the focus's links across its edge first, then its own parts and the links among them
        crossing = [(a, b, k) for a, b, k in edges if inside(a, focus) != inside(b, focus)]
        within = [(a, b, k) for a, b, k in edges if inside(a, focus) and inside(b, focus)]
        detail.append(f"\n## Links between {path[focus]} and the rest of the project")
        detail += [f"- {path[a]} {kind} {path[b]}" for a, b, kind in crossing][:400] or ["- none found"]
        detail.append(f"\n## Inside {path[focus]}")
        detail += [f"- {path[i]} ({n['kind']}{', line ' + str(n['line']) if n.get('line') else ''})"
                   for i, n in enumerate(nodes) if i != focus and inside(i, focus)][:300]
        detail.append(f"\n## Links inside {path[focus]}")
        detail += [f"- {path[a]} {kind} {path[b]}" for a, b, kind in within][:400]
    files = [f"- {path[f]}: {', '.join(sorted(symbols.get(f, []))[:25])}"
             + (f" (+{len(symbols[f]) - 25} more)" if len(symbols.get(f, [])) > 25 else "")
             for f, n in enumerate(nodes) if n["kind"] == "file"]
    deps = [f"- {path[a]} -> {path[b]} ({', '.join(sorted(k))})" for (a, b), k in sorted(links.items(), key=lambda x: path[x[0][0]])]
    parts = list(head)
    shares = ((detail, .45), (["\n## Files and their top-level symbols", *files], .3),
              (["\n## Links between files", *deps], .25)) if detail else \
             ((["\n## Files and their top-level symbols", *files], .5), (["\n## Links between files", *deps], .5))
    for lines, share in shares:  # each section gets its share of the budget
        used = 0
        for line in lines:
            if used + len(line) > budget * share:
                parts.append("- … (cut to fit)")
                break
            parts.append(line)
            used += len(line) + 1
    return "\n".join(parts)
