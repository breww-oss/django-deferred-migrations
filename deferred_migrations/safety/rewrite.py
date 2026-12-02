import ast
import re
from dataclasses import dataclass
from dataclasses import field

DEPENDENCY_LINE = '("deferred_migrations", "0001_initial"),'
# Any import that brings RemoveConstraint in by name: on the import line, anywhere in a parenthesised list, or through a star import.
DIRECT_CONSTRAINT_IMPORT = re.compile(r"^from django\.db\.migrations(?:\.operations)?(?:\.\w+)? import (?:\([^)]*\bRemoveConstraint\b|[^\n(]*\bRemoveConstraint\b|\*)", re.MULTILINE)
DIRECT_IMPORT = re.compile(r"^from django\.db\.migrations(?:\.operations)?(?:\.\w+)? import .*\b(RemoveField|DeleteModel)\b", re.MULTILINE)
PACKAGE_IMPORT = re.compile(r"^from deferred_migrations\.operations import (?P<names>.+)$", re.MULTILINE)
DJANGO_IMPORT = re.compile(r"^from django\.db import .*\bmigrations\b.*$", re.MULTILINE)
DEPENDENCIES_OPEN = re.compile(r"^(?P<indent>[ \t]*)dependencies = \[\n", re.MULTILINE)
DEPENDENCIES_EMPTY = re.compile(r"^(?P<indent>[ \t]*)dependencies = \[\]\n", re.MULTILINE)


@dataclass
class RewriteResult:
    source: str
    changed: bool
    problems: list[str] = field(default_factory=list)


# The assignment on one line, keeping any trailing comment.
ATOMIC_LINE = re.compile(r"^(?P<indent>[ \t]*)atomic[ \t]*=[ \t]*(?P<value>[^#\n]*?)[ \t]*(?P<comment>#[^\n]*)?$")


# Every class-level assignment to atomic in the file, found by parsing it: text in a docstring or comment, or a RunPython(atomic=...) keyword, is not one.
def atomic_assignments(text: str) -> list[ast.Assign | ast.AnnAssign] | None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None

    return [
        statement
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for statement in node.body
        if (isinstance(statement, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "atomic" for target in statement.targets)) or (isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id == "atomic")
    ]


def rewrite_migration_source(source: str, remove_field_count: int, delete_model_count: int, remove_constraint_count: int = 0, make_non_atomic: bool = False) -> RewriteResult:
    problems: list[str] = []
    text = source

    if DIRECT_IMPORT.search(text):
        return RewriteResult(source, False, ["RemoveField/DeleteModel is imported directly; rewrite this migration by hand."])

    # A deferred operation raises ImproperlyConfigured inside SeparateDatabaseAndState, so a blind textual swap here would produce a migration that cannot be applied.
    # Deliberately a whole-text match: it also refuses a migration whose wrapper has nothing to do with the removal, and one that only mentions the name in a comment. That costs the automation, not safety, since check_deploy_safety still reports the E001.
    if (remove_field_count or delete_model_count) and "SeparateDatabaseAndState" in text:
        return RewriteResult(source, False, ["The migration uses SeparateDatabaseAndState, which the deferred operations cannot be nested in; rewrite this migration by hand."])

    replacements = {"migrations.RemoveField(": ("DeferredRemoveField(", remove_field_count), "migrations.DeleteModel(": ("DeferredDeleteModel(", delete_model_count)}

    # A RemoveConstraint only needs rewriting when the migration leaves its transaction; an atomic one keeps it as written.
    if make_non_atomic:
        # The rewrite matches the text migrations.RemoveConstraint(, so a directly imported RemoveConstraint( call would be missed while a comment quoting the text could make the count look right.
        if DIRECT_CONSTRAINT_IMPORT.search(text):
            return RewriteResult(source, False, ["RemoveConstraint is imported directly; rewrite this migration by hand."])

        replacements["migrations.RemoveConstraint("] = ("RemoveConstraintIfExists(", remove_constraint_count)
    needed: set[str] = set()

    for old, (new, expected) in replacements.items():
        if text.count(old) != expected:
            problems.append(f"Expected {expected} occurrence(s) of {old} but found {text.count(old)}; rewrite by hand.")
            continue

        if expected:
            text = text.replace(old, new)
            needed.add(new.rstrip("("))

    if problems:
        return RewriteResult(source, False, problems)

    if needed:
        if (match := PACKAGE_IMPORT.search(text)) and match.group("names").strip().startswith("("):
            return RewriteResult(source, False, ["The deferred_migrations import is parenthesised; rewrite this migration by hand."])

        if match := PACKAGE_IMPORT.search(text):
            names = sorted(needed | {name.strip() for name in match.group("names").split(",")})
            text = text[: match.start()] + chr(10).join(f"from deferred_migrations.operations import {name}" for name in names) + text[match.end() :]
        elif match := DJANGO_IMPORT.search(text):
            text = text[: match.end()] + "\n\n" + chr(10).join(f"from deferred_migrations.operations import {name}" for name in sorted(needed)) + text[match.end() :]
        else:
            return RewriteResult(source, False, ["Could not find `from django.db import migrations` to add the import after."])

    if make_non_atomic:
        if (dependencies := DEPENDENCIES_OPEN.search(text) or DEPENDENCIES_EMPTY.search(text)) is None:
            return RewriteResult(source, False, ["Could not find the dependencies list to add atomic = False before."])

        if (assignments := atomic_assignments(text)) is None:
            return RewriteResult(source, False, ["The migration could not be parsed to find its atomic setting; set atomic = False by hand."])

        if len(assignments) > 1:
            return RewriteResult(source, False, ["The migration assigns atomic more than once; set atomic = False by hand."])

        if assignments:
            statement = assignments[0]
            lines = text.split("\n")
            match = ATOMIC_LINE.match(lines[statement.lineno - 1]) if statement.lineno == statement.end_lineno else None
            value = statement.value

            if match is None or not isinstance(value, ast.Constant) or value.value not in (True, False):
                return RewriteResult(source, False, ["The migration sets atomic in a form the rewriter cannot change; set atomic = False by hand."])

            if value.value is True:
                comment = f"  {match.group('comment')}" if match.group("comment") else ""
                lines[statement.lineno - 1] = f"{match.group('indent')}atomic = False{comment}"
                text = "\n".join(lines)
        else:
            indent = dependencies.group("indent")
            text = text[: dependencies.start()] + f"{indent}atomic = False\n\n" + text[dependencies.start() :]

    if DEPENDENCY_LINE not in text:
        if match := DEPENDENCIES_OPEN.search(text):
            indent = match.group("indent")
            text = text[: match.end()] + f"{indent}    {DEPENDENCY_LINE}\n" + text[match.end() :]
        elif match := DEPENDENCIES_EMPTY.search(text):
            indent = match.group("indent")
            text = text[: match.start()] + f"{indent}dependencies = [\n{indent}    {DEPENDENCY_LINE}\n{indent}]\n" + text[match.end() :]
        else:
            return RewriteResult(source, False, ["Could not find the dependencies list to add the deferred_migrations dependency."])

    return RewriteResult(text, text != source, [])
