"""Where everything lies in the storage folder (plan, section 4.4)."""

from pathlib import Path

from darkcad.domain.project import Project, Revision, Rubrik
from darkcad.domain.rules import DrawingRules, ProjectRules, RubrikRules, Scope

RULES = "Rules"
PROJECTS = "Projects"
DRAWING_RULES = "Zeichnungen.md"
PROJECT_RULES = "Projektregeln.md"

INPUTS = "Inputs"
MODEL = "FreeCAD"
MODEL_SUFFIX = ".FCStd"
OUTPUTS = "Outputs"
HISTORY = "Historie"
# Pictures and texts of a conversation in the AI window, inside the history.
ATTACHMENTS = "Anhänge"
# What a revision consists of. CAD Lock protects all of it but the history.
PROTECTED = (INPUTS, MODEL, OUTPUTS, RULES)
REVISION_FOLDERS = (*PROTECTED, HISTORY)


def rubrik_dir(root: Path, rubrik: Rubrik) -> Path:
    return root / PROJECTS / rubrik.value


def project_dir(root: Path, project: Project) -> Path:
    return rubrik_dir(root, project.rubrik) / project.folder


def revision_dir(root: Path, revision: Revision) -> Path:
    return project_dir(root, revision.project) / revision.folder


def model_file(root: Path, revision: Revision) -> Path:
    return revision_dir(root, revision) / MODEL / f"{revision.identifier}{MODEL_SUFFIX}"


def rule_file(root: Path, scope: Scope) -> Path:
    match scope:
        case RubrikRules(rubrik):
            return root / RULES / f"{rubrik.value}.md"
        case DrawingRules():
            return root / RULES / DRAWING_RULES
        case ProjectRules(revision):
            return revision_dir(root, revision) / RULES / PROJECT_RULES
