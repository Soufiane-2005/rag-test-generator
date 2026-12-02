"""Construit le prompt envoyé au modèle."""

from app.retrieval import RetrievedContext
from app.models import TestType


def _format_gwt_section(context: RetrievedContext) -> str:
    if not context.gwt_breakdown:
        return "Cette fonction n'a aucune branche conditionnelle détectée (pas de if/for/while/try)."

    lines = ["Branches détectées par l'analyse AST, à couvrir une par une :"]
    for case in context.gwt_breakdown:
        condition_part = f" (condition : {case.condition})" if case.condition else ""
        lines.append(
            f"- Ligne {case.line}, type '{case.branch_type}'{condition_part} → {case.suggested_test}"
        )
    return "\n".join(lines)


def _format_definitions_section(context: RetrievedContext) -> str:
    if not context.definitions:
        return ""
    parts = ["Voici le code des fonctions appelées par la fonction cible, pour connaître leur comportement exact :"]
    for name, code in context.definitions.items():
        parts.append(f"\nDéfinition de {name} :\n{code}")
    return "\n".join(parts)


def _format_examples_section(context: RetrievedContext) -> str:
    if not context.similar_examples:
        return ""
    parts = ["Voici des tests déjà écrits et validés pour des fonctions similaires de ce projet, à prendre comme référence de style :"]
    for chunk in context.similar_examples:
        parts.append(f"\nExemple (test de {chunk.function_name}) :\n{chunk.test_code}")
    return "\n".join(parts)


def _format_gap_feedback_section(gap_report: dict | None) -> str:
    if not gap_report:
        return ""
    lines = []
    if gap_report.get("missing_branches"):
        lines.extend([
            "IMPORTANT — Tentative précédente insuffisante. "
            f"Couverture obtenue : {gap_report['coverage_percent']:.1f}%. "
            "Les branches suivantes ne sont TOUJOURS PAS testées, ajoute les tests qui leur correspondent "
            "sans supprimer les tests déjà corrects :"
        ])
        for branch in gap_report["missing_branches"]:
            lines.append(
                f"- Ligne {branch['line']} ({branch['type']}, condition : {branch.get('condition')})"
            )
    if gap_report.get("tests_failed"):
        lines.extend([
            f"IMPORTANT — {gap_report['tests_failed']} test(s) ont échoué lors de l'exécution précédente. "
            "Corrige ces erreurs et conserve les tests déjà corrects. Sortie pytest :",
            gap_report.get("test_output", ""),
        ])
    target = gap_report.get("coverage_target")
    coverage = gap_report.get("coverage_percent")
    if target is not None and coverage is not None and coverage < target:
        lines.append(
            f"IMPORTANT — La couverture est de {coverage:.1f}%, sous la cible de {target:.1f}%."
        )
        if gap_report.get("coverage_diagnostic"):
            lines.append(gap_report["coverage_diagnostic"])
        if not gap_report.get("missing_branches"):
            lines.append(
                "Vérifie que le test importe la fonction cible depuis le module "
                "(par exemple `from fonction import NOM_DE_LA_FONCTION`) et ne "
                "redéfinit jamais cette fonction dans le fichier de test."
            )
    return "\n".join(lines)


def build_prompt(
    function_name: str,
    source_code: str,
    context: RetrievedContext,
    gap_report: dict | None = None,
    test_types: list[TestType] | None = None,
    routes: list[dict] | None = None,
) -> str:
    """Construit le prompt avec le contexte et les retours."""
    selected_types = test_types or [TestType.UNIT]

    sections = [
        f"Voici le code source complet du fichier à tester :\n\n{source_code}",
        f"\nLa fonction cible à tester est : {function_name}",
        f"\n{_format_gwt_section(context)}",
    ]

    definitions_section = _format_definitions_section(context)
    if definitions_section:
        sections.append(f"\n{definitions_section}")

    examples_section = _format_examples_section(context)
    if examples_section:
        sections.append(f"\n{examples_section}")

    gap_section = _format_gap_feedback_section(gap_report)
    if gap_section:
        sections.append(f"\n{gap_section}")

    type_instructions = {
        TestType.UNIT: (
            "tests unitaires focalisés sur la fonction cible, avec dépendances externes isolées "
            "uniquement si le code l'exige"
        ),
        TestType.INTEGRATION: (
            "tests d'intégration entre fonctions réellement présentes dans ce même fichier; "
            "n'invente aucun module ni dépendance"
        ),
        TestType.EDGE_CASE: (
            "tests de cas limites (valeurs nulles, bornes, entrées invalides) justifiés par "
            "les annotations, conditions et comportement réel du code"
        ),
        TestType.API: (
            "tests HTTP avec fastapi.testclient.TestClient et l'application réelle importée "
            "du module fonction; ne teste que les routes statiquement détectées ci-dessous"
        ),
    }
    sections.append("\nTypes de tests demandés :")
    sections.extend(f"- {test_type.value}: {type_instructions[test_type]}" for test_type in selected_types)
    if TestType.API in selected_types:
        sections.append(f"Routes FastAPI détectées : {routes or []}")
    sections.append(
        "\nConsigne : liste d'abord, une par une, les branches ci-dessus et le test "
        "correspondant, puis génère le code des tests pytest pour "
        f"{function_name}. Une fois le code écrit, vérifie toi-même que chaque "
        "branche listée a bien un test qui l'exécute réellement — si ce n'est pas "
        "le cas, complète le code avant de répondre. N'inclus pas de raisonnement. "
        "Préfixe les noms des tests par le type (test_unit_, test_integration_, "
        "test_api_ ou test_edge_case_) afin de rendre leur nature explicite. "
        "Ne redéfinis jamais la fonction cible dans le fichier de test ; importe-la "
        "depuis le module `fonction` "
        "avec `from fonction import ...`. Réponds uniquement avec un bloc de code "
        "Python contenant les tests pytest."
    )

    return "\n".join(sections)
