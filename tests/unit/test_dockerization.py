"""Static checks for the local Docker runtime configuration."""

import tomllib
from pathlib import Path, PurePosixPath

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_dockerfile_uses_python_311_and_runtime_extras_without_dev() -> None:
    dockerfile = (_PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "FROM python:3.11-slim" in dockerfile
    assert "WORKDIR /app" in dockerfile
    assert "pip install --no-cache-dir '.[api,ml,azure]'" in dockerfile
    assert ".[dev" not in dockerfile
    assert "pytest" not in dockerfile
    assert "USER app" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert (
        'CMD ["uvicorn", "industrial_maintenance.api.app:app", '
        '"--host", "0.0.0.0", "--port", "8000"]'
    ) in dockerfile


def test_runtime_dependency_groups_include_api_server_and_model_loader() -> None:
    with (_PROJECT_ROOT / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)

    optional_dependencies = project["project"]["optional-dependencies"]
    assert any(
        dependency.startswith("fastapi")
        for dependency in optional_dependencies["api"]
    )
    assert any(
        dependency.startswith("uvicorn")
        for dependency in optional_dependencies["api"]
    )
    assert "scikit-learn==1.8.0" in optional_dependencies["ml"]
    assert "openai>=1.66.0" in optional_dependencies["azure"]
    assert "azure-search-documents>=11.6" in optional_dependencies["azure"]
    dockerfile = (_PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert ".[api,ml,azure]" in dockerfile
    assert "dev" not in (_PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_dockerignore_excludes_secrets_artifacts_and_development_files() -> None:
    dockerignore = (_PROJECT_ROOT / ".dockerignore").read_text(
        encoding="utf-8"
    )
    excluded = set(dockerignore.splitlines())

    assert {
        ".git",
        ".venv",
        "__pycache__",
        "tests",
        "reports/*",
        "reports/ml/*",
        "data",
        "models",
        "artifacts",
        "tmp",
        "temp",
    } <= excluded
    assert {
        ".env",
        ".env.*",
        "*.env",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "*.pem",
        "*.key",
        "*.secret",
    } <= excluded
    assert "*.joblib" in excluded
    assert [line for line in dockerignore.splitlines() if line.startswith("!")] == [
        "!reports/ml/",
        "!reports/ml/machine_failure_pipeline.joblib",
    ]


def test_dockerignore_includes_only_target_model_from_reports() -> None:
    rules = (_PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()

    def included(path: str) -> bool:
        parts = PurePosixPath(path).parts
        for end in range(1, len(parts) + 1):
            current = PurePosixPath(*parts[:end])
            ignored = False
            for rule in rules:
                if not rule or rule.startswith("#"):
                    continue
                exception = rule.startswith("!")
                pattern = rule.lstrip("!").rstrip("/")
                if current.match(pattern):
                    ignored = not exception
            if ignored:
                return False
        return True

    assert included("reports/ml/machine_failure_pipeline.joblib")
    for path in (
        "reports/other.csv",
        "reports/other/model.joblib",
        "reports/ml/other.joblib",
        "reports/ml/other.onnx",
        "reports/ml/metrics.json",
        "reports/ml/nested/model.joblib",
        "models/other.joblib",
        "src/other.joblib",
        "data/raw/input.csv",
        ".env",
        ".env.example",
        "reports/ml/.env",
        "secrets.key",
        "private.pem",
        "credentials.secret",
        "tmp/test.txt",
        "__pycache__/test.pyc",
    ):
        assert not included(path), path


def test_docker_image_copies_readable_model_without_local_environment() -> None:
    dockerfile = (_PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert (
        "COPY reports/ml/machine_failure_pipeline.joblib "
        "/app/reports/ml/machine_failure_pipeline.joblib"
    ) in dockerfile
    assert "chmod 0644 /app/reports/ml/machine_failure_pipeline.joblib" in dockerfile
    assert "COPY models" not in dockerfile
    assert "COPY . ." not in dockerfile
    assert ".env" not in dockerfile
    assert [line for line in dockerfile.splitlines() if line.startswith("COPY ")] == [
        "COPY pyproject.toml README.md ./",
        "COPY src ./src",
        "COPY reports/ml/machine_failure_pipeline.joblib "
        "/app/reports/ml/machine_failure_pipeline.joblib",
    ]


def test_readme_documents_bundled_artifact_and_health_endpoint() -> None:
    readme = (_PROJECT_ROOT / "README.md").read_text(encoding="utf-8")

    assert "INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT" in readme
    assert "machine_failure_pipeline.joblib" in readme
    assert "/health" in readme
    assert "Rebuild the image after updating the model file" in readme
    assert "docker build -t industrial-predictive-maintenance-agent:local ." in (
        readme
    )
