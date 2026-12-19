from app.core.module_types import MigrationSpec, ModuleSpec

MODULE = ModuleSpec(
    id="japanese",
    version="0.3.0",
    title_en="Japanese",
    title_ru="Японский",
    dashboard_url="/japanese",
    icon="あ",
    order=40,
    router="app.modules.japanese.router:router",
    models="app.modules.japanese.models",
    migrations=MigrationSpec(
        path="migrations",
        baseline_revision="japanese_0001",
        tables=(
            "japanese_lesson_progress",
            "japanese_card",
            "japanese_exercise_result",
            "japanese_study_day",
        ),
    ),
    templates="templates",
)
