"""AST mutation generator for oracle test-strength verification."""

from __future__ import annotations

import ast
import copy


class _MutantCollector(ast.NodeVisitor):
    """Collects single-site AST mutations of a reference solution."""

    def __init__(self, tree: ast.Module) -> None:
        self.base_tree = tree
        self.mutants: list[str] = []

    def _emit(self, mutated_tree: ast.Module) -> None:
        ast.fix_missing_locations(mutated_tree)
        code = ast.unparse(mutated_tree)
        if code not in self.mutants:
            self.mutants.append(code)

    def _clone_and_replace(self, target_node: ast.AST, replacement: ast.AST) -> None:
        new_tree = copy.deepcopy(self.base_tree)
        for parent in ast.walk(new_tree):
            for field, value in ast.iter_fields(parent):
                if isinstance(value, list):
                    for idx, item in enumerate(value):
                        if (
                            isinstance(item, ast.AST)
                            and getattr(item, "lineno", None) == getattr(target_node, "lineno", -1)
                            and getattr(item, "col_offset", None)
                            == getattr(target_node, "col_offset", -2)
                            and type(item) is type(target_node)
                        ):
                            value[idx] = copy.deepcopy(replacement)
                            self._emit(new_tree)
                            return
                elif (
                    isinstance(value, ast.AST)
                    and getattr(value, "lineno", None) == getattr(target_node, "lineno", -1)
                    and getattr(value, "col_offset", None)
                    == getattr(target_node, "col_offset", -2)
                    and type(value) is type(target_node)
                ):
                    setattr(parent, field, copy.deepcopy(replacement))
                    self._emit(new_tree)
                    return

    def visit_Compare(self, node: ast.Compare) -> None:  # noqa: N802
        op_swaps: dict[type[ast.cmpop], ast.cmpop] = {
            ast.Lt: ast.GtE(),
            ast.LtE: ast.Gt(),
            ast.Gt: ast.LtE(),
            ast.GtE: ast.Lt(),
            ast.Eq: ast.NotEq(),
            ast.NotEq: ast.Eq(),
            ast.In: ast.NotIn(),
            ast.NotIn: ast.In(),
        }
        if node.ops and type(node.ops[0]) in op_swaps:
            mut = copy.deepcopy(node)
            mut.ops[0] = op_swaps[type(node.ops[0])]
            self._clone_and_replace(node, mut)
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:  # noqa: N802
        op_swaps: dict[type[ast.operator], ast.operator] = {
            ast.Add: ast.Sub(),
            ast.Sub: ast.Add(),
            ast.Mult: ast.FloorDiv(),
        }
        if type(node.op) in op_swaps:
            mut = copy.deepcopy(node)
            mut.op = op_swaps[type(node.op)]
            self._clone_and_replace(node, mut)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:  # noqa: N802
        if isinstance(node.value, bool):
            self._clone_and_replace(node, ast.Constant(value=not node.value))
        elif isinstance(node.value, int) and not isinstance(node.value, bool):
            new_val = node.value + 1 if node.value >= 0 else node.value - 1
            self._clone_and_replace(node, ast.Constant(value=new_val))
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:  # noqa: N802
        if node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            self._clone_and_replace(node, ast.Return(value=ast.Constant(value=None)))
        self.generic_visit(node)


def generate_ast_mutants(source_code: str, max_mutants: int = 12) -> list[str]:
    """Generate up to `max_mutants` single-site AST mutants of `source_code`."""
    tree = ast.parse(source_code)
    collector = _MutantCollector(tree)
    collector.visit(tree)
    return collector.mutants[:max_mutants]
