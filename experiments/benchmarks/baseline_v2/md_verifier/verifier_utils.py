"""Java evidence inventory and version-2 documentation metrics.

Public declared API only; no inferred call resolution or synthesized record methods.
Unavailable scores are None, never fabricated zero-quality observations.
"""
import hashlib
import math
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BETA = 0.75
METRIC_VERSION = 'baseline-v2'
EXCLUDED_DIRS = frozenset({'.git', '.gradle', '.mvn', 'build', 'target', 'test', 'tests', 'testFixtures', 'node_modules'})
_TYPES = {'class_declaration': 'class', 'interface_declaration': 'interface',
          'enum_declaration': 'enum', 'record_declaration': 'record',
          'annotation_type_declaration': 'annotation'}
_local = threading.local()


def _get_parser():
    if not hasattr(_local, 'parser'):
        import tree_sitter_java
        from tree_sitter import Language, Parser
        _local.parser = Parser(Language(tree_sitter_java.language()))
    return _local.parser


def _modifiers(node):
    return {c.type for m in node.children if m.type == 'modifiers' for c in m.children}


def _parse_file(file_path, rel_path):
    source = Path(file_path).read_bytes()
    root = _get_parser().parse(source).root_node
    if root.has_error:
        raise ValueError(f'Java parse error: {rel_path}')
    package = 'default_package'
    for child in root.named_children:
        if child.type == 'package_declaration':
            names = [n for n in child.named_children if n.type in {'identifier', 'scoped_identifier'}]
            if names:
                package = names[-1].text.decode('utf-8')
    blocks = []

    def emit(node, kind, name, owner):
        body = node.child_by_field_name('body')
        end = body.start_byte if body else node.end_byte
        signature = source[node.start_byte:end].decode('utf-8').strip()
        qualified = '.'.join(filter(None, [package if package != 'default_package' else '', owner, name]))
        identity = f'{rel_path}\0{qualified}\0{signature}'
        blocks.append({'type': kind, 'name': name, 'file': rel_path,
                       'qualified_name': qualified, 'signature': signature,
                       'entity_id': hashlib.sha256(identity.encode()).hexdigest()[:24],
                       'line_start': node.start_point.row + 1, 'line_end': node.end_point.row + 1,
                       'key_indicator': 'public_declared_api'})

    def visit_type(node, owner='', implicit=False):
        mods = _modifiers(node)
        if 'private' in mods or 'protected' in mods or not ('public' in mods or implicit):
            return
        name = node.child_by_field_name('name').text.decode('utf-8')
        emit(node, _TYPES[node.type], name, owner)
        nested_owner = '.'.join(filter(None, [owner, name]))
        body = node.child_by_field_name('body')
        if body is None:
            return
        interface = node.type in {'interface_declaration', 'annotation_type_declaration'}
        children = list(body.named_children)
        # Enum members after the semicolon live in an extra body-declarations node.
        children = [grand for child in children for grand in
                    (child.named_children if child.type == 'enum_body_declarations' else [child])]
        for child in children:
            if child.type in _TYPES:
                visit_type(child, nested_owner, interface)
            elif child.type in {'method_declaration', 'constructor_declaration', 'compact_constructor_declaration', 'annotation_type_element_declaration'}:
                cm = _modifiers(child)
                if 'private' in cm or 'protected' in cm or not ('public' in cm or interface):
                    continue
                nn = child.child_by_field_name('name')
                if nn:
                    emit(child, 'constructor' if 'constructor' in child.type else 'method', nn.text.decode('utf-8'), nested_owner)

    for node in root.named_children:
        if node.type in _TYPES:
            visit_type(node)
    return package, blocks


def _process_java_file(file_path: str, rel_path: str) -> list[dict]:
    return _parse_file(file_path, rel_path)[1]


def extract_inventory(repository_path: str, max_workers: int = 4) -> dict:
    root = Path(repository_path)
    if not root.exists():
        raise FileNotFoundError(repository_path)
    if not root.is_dir():
        raise ValueError(f'Not a directory: {repository_path}')
    tasks = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and not Path(directory, d).is_symlink())
        for name in sorted(files):
            file = Path(directory, name)
            if name.endswith('.java') and not file.is_symlink():
                tasks.append((str(file), file.relative_to(root).as_posix()))
    tasks.sort(key=lambda t: t[1])
    def parse_task(task):
        try:
            package, blocks = _parse_file(*task)
            return package, blocks, None
        except (ValueError, OSError, UnicodeError) as exc:
            return None, [], {'file': task[1], 'error': f'{type(exc).__name__}: {exc}'}

    if max_workers == 1:
        results = [parse_task(task) for task in tasks]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(parse_task, tasks))
    packages = {}
    errors = [error for _, _, error in results if error]
    for package, blocks, error in results:
        if blocks:
            packages.setdefault(package, []).extend(blocks)
    output = []
    bid = 0
    for pid, package in enumerate(sorted(packages), 1):
        blocks = packages[package]
        for block in blocks:
            bid += 1
            block['block_id'] = f'B{bid:03d}'
        output.append({'package_id': f'P{pid:03d}', 'package_name': package,
                       'key_indicator': 'declared_package', 'info': blocks})
    return {'status': 'partial' if errors else 'ok', 'packages': output,
            'files_attempted': len(tasks), 'files_parsed': len(tasks) - len(errors),
            'errors': errors, 'metric_version': METRIC_VERSION}


def codebase_to_blocks(repository_path: str, max_workers: int = 4) -> list[dict]:
    """Strict compatibility API. Use extract_inventory for explicit partial results."""
    report = extract_inventory(repository_path, max_workers)
    if report['errors']:
        raise ValueError('; '.join(e['error'] for e in report['errors']))
    return report['packages']


def calculate_correct_verdicts_ratio(verdicts):
    if not verdicts:
        return None
    answers = [v.get('answer') for v in verdicts]
    if any(a not in {'yes', 'no', 'unknown'} for a in answers):
        raise ValueError('Verdict answer must be yes, no, or unknown')
    return answers.count('yes') / len(answers)


def calculate_coverage_adjusted_fidelity(verdicts: list, md_doc_path: str):
    """Compatibility name: v2 is support precision, without word-density penalty."""
    return calculate_correct_verdicts_ratio(verdicts)


def calculate_f_quality_score(md_to_code, code_to_md, beta=BETA):
    if md_to_code is None or code_to_md is None:
        return None
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in (md_to_code, code_to_md)):
        raise ValueError('Scores must be finite values in [0, 1]')
    if not math.isfinite(beta) or beta <= 0:
        raise ValueError('beta must be positive and finite')
    denominator = beta ** 2 * md_to_code + code_to_md
    return (1 + beta ** 2) * md_to_code * code_to_md / denominator if denominator else 0.0
