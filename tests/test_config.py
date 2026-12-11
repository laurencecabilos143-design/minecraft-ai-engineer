"""Tests for configuration loading and validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcai.config import (
    ExecutionPolicy,
    Settings,
    find_config_path,
    get_secret,
    is_secret_name,
    load_settings,
    redact_mapping,
)
from mcai.errors import ConfigError


def _write_config(tmp_path, body: str):
    path = tmp_path / "mcai.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(env={})

    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"
    assert settings.execution.allowed_executables == ()
    assert settings.execution.timeout_seconds == 60.0
    assert settings.execution.max_output_bytes == 1_000_000
    assert "PATH" in settings.execution.env_allowlist
    assert "bash" in settings.execution.denied_executables


def test_loads_toml(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
environment = "test"
log_level = "debug"
log_format = "text"

[execution]
allowed_executables = ["java", "gradle"]
timeout_seconds = 12.5
max_output_bytes = 2048
workspace_root = "{tmp_path / 'ws'}"
""",
    )

    settings = load_settings(path, env={})

    assert settings.environment == "test"
    assert settings.log_level == "DEBUG"
    assert settings.log_format == "text"
    assert settings.execution.allowed_executables == ("java", "gradle")
    assert settings.execution.timeout_seconds == 12.5
    assert settings.execution.max_output_bytes == 2048
    assert settings.execution.workspace_root == tmp_path / "ws"


def test_env_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        env={
            "MCAI_ENVIRONMENT": "production",
            "MCAI_LOG_LEVEL": "warning",
            "MCAI_LOG_FORMAT": "text",
            "MCAI_WORKSPACE_ROOT": str(tmp_path / "ws"),
            "MCAI_EXEC_ALLOWED": "java, gradle",
            "MCAI_EXEC_DENIED": "rm, sudo",
            "MCAI_EXEC_TIMEOUT": "3.5",
            "MCAI_EXEC_MAX_OUTPUT": "4096",
            "MCAI_EXEC_ENV_ALLOWLIST": "PATH, HOME",
        }
    )

    assert settings.environment == "production"
    assert settings.log_level == "WARNING"
    assert settings.log_format == "text"
    assert settings.execution.allowed_executables == ("java", "gradle")
    assert settings.execution.denied_executables == ("rm", "sudo")
    assert settings.execution.timeout_seconds == 3.5
    assert settings.execution.max_output_bytes == 4096
    assert settings.execution.env_allowlist == ("PATH", "HOME")
    assert settings.execution.workspace_root == tmp_path / "ws"


def test_env_overrides_file(tmp_path):
    path = _write_config(
        tmp_path,
        'environment = "development"\nlog_level = "INFO"\n',
    )
    settings = load_settings(
        path,
        env={"MCAI_ENVIRONMENT": "production", "MCAI_LOG_LEVEL": "debug"},
    )

    assert settings.environment == "production"
    assert settings.log_level == "DEBUG"


def test_empty_env_allowlist_is_allowed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(env={"MCAI_EXEC_ALLOWED": ""})
    assert settings.execution.allowed_executables == ()


def test_missing_explicit_config_raises(tmp_path):
    with pytest.raises(ConfigError, match="config file not found"):
        load_settings(tmp_path / "missing.toml", env={})


def test_missing_env_config_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="MCAI_CONFIG"):
        load_settings(env={"MCAI_CONFIG": str(tmp_path / "missing.toml")})


def test_unknown_top_level_key_raises(tmp_path):
    path = _write_config(tmp_path, "bogus = 1\n")
    with pytest.raises(ConfigError, match="unknown config keys"):
        load_settings(path, env={})


def test_unknown_execution_key_raises(tmp_path):
    path = _write_config(tmp_path, "[execution]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown execution config keys"):
        load_settings(path, env={})


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_invalid_timeout_raises(tmp_path, value):
    path = _write_config(tmp_path, f"[execution]\ntimeout_seconds = {value}\n")
    with pytest.raises(ConfigError):
        load_settings(path, env={})


def test_invalid_timeout_env_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="MCAI_EXEC_TIMEOUT"):
        load_settings(env={"MCAI_EXEC_TIMEOUT": "soon"})


def test_invalid_log_level_raises(tmp_path):
    path = _write_config(tmp_path, 'log_level = "LOUD"\n')
    with pytest.raises(ConfigError, match="log_level"):
        load_settings(path, env={})


def test_invalid_log_format_raises(tmp_path):
    path = _write_config(tmp_path, 'log_format = "xml"\n')
    with pytest.raises(ConfigError, match="log_format"):
        load_settings(path, env={})


def test_allowed_executables_must_be_list(tmp_path):
    path = _write_config(tmp_path, '[execution]\nallowed_executables = "java"\n')
    with pytest.raises(ConfigError, match="must be a list"):
        load_settings(path, env={})


def test_invalid_toml_raises(tmp_path):
    path = _write_config(tmp_path, "this is not toml =\n")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_settings(path, env={})


def test_find_config_path_default_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert find_config_path(env={}) is None


def test_find_config_path_explicit(tmp_path):
    path = _write_config(tmp_path, "")
    assert find_config_path(path, env={}) == path


def test_to_dict_is_json_serializable():
    data = Settings().to_dict()
    assert json.loads(json.dumps(data))["execution"]["timeout_seconds"] == 60.0


def test_execution_policy_rejects_empty_entry():
    with pytest.raises(ConfigError, match="must not be empty"):
        ExecutionPolicy(allowed_executables=("java", ""))


def test_secret_name_detection():
    assert is_secret_name("GITHUB_TOKEN")
    assert is_secret_name("db_password")
    assert is_secret_name("OPENAI_API_KEY")
    assert not is_secret_name("PATH")


def test_get_secret_reads_env_without_defaulting():
    assert get_secret("TOKEN", env={"TOKEN": "value"}) == "value"
    assert get_secret("TOKEN", env={}) is None
    assert get_secret("TOKEN", env={"TOKEN": ""}) is None


def test_redact_mapping_masks_nested_secrets():
    redacted = redact_mapping(
        {
            "run_id": "r1",
            "api_key": "abc",
            "nested": {"password": "p", "ok": 1},
            "items": [{"token": "t"}],
        }
    )
    assert redacted["run_id"] == "r1"
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["nested"]["password"] == "***REDACTED***"
    assert redacted["nested"]["ok"] == 1
    assert redacted["items"][0]["token"] == "***REDACTED***"


def test_execution_policy_rejects_none_entries():
    with pytest.raises(ConfigError, match="must be a list"):
        ExecutionPolicy(allowed_executables=None)  # type: ignore[arg-type]


def test_knowledge_defaults():
    settings = Settings()
    assert str(settings.knowledge.database_path) == "data/knowledge.db"
    assert settings.knowledge.chunk_size == 1200
    assert settings.knowledge.chunk_overlap == 200
    assert "docs.neoforged.net" in settings.knowledge.allowed_domains
    assert settings.to_dict()["knowledge"]["chunk_size"] == 1200


def test_knowledge_toml(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
[knowledge]
database_path = "{tmp_path / 'kb.db'}"
cache_dir = "{tmp_path / 'cache'}"
chunk_size = 800
chunk_overlap = 100
max_github_files = 7
allowed_domains = ["example.com", "docs.example.com"]
""",
    )
    settings = load_settings(path, env={})
    assert settings.knowledge.database_path == tmp_path / "kb.db"
    assert settings.knowledge.cache_dir == tmp_path / "cache"
    assert settings.knowledge.chunk_size == 800
    assert settings.knowledge.chunk_overlap == 100
    assert settings.knowledge.max_github_files == 7
    assert settings.knowledge.allowed_domains == ("example.com", "docs.example.com")


def test_knowledge_env_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        env={
            "MCAI_KNOWLEDGE_DB": str(tmp_path / "env.db"),
            "MCAI_KNOWLEDGE_CACHE_DIR": str(tmp_path / "env-cache"),
            "MCAI_KNOWLEDGE_TIMEOUT": "9.5",
            "MCAI_KNOWLEDGE_DELAY": "0",
            "MCAI_KNOWLEDGE_CACHE_TTL": "60",
            "MCAI_KNOWLEDGE_MAX_DOWNLOAD": "2048",
            "MCAI_KNOWLEDGE_MAX_GITHUB_FILES": "3",
            "MCAI_KNOWLEDGE_CHUNK_SIZE": "640",
            "MCAI_KNOWLEDGE_CHUNK_OVERLAP": "64",
            "MCAI_KNOWLEDGE_ALLOWED_DOMAINS": "example.com, docs.example.com",
        }
    )
    knowledge = settings.knowledge
    assert knowledge.database_path == tmp_path / "env.db"
    assert knowledge.cache_dir == tmp_path / "env-cache"
    assert knowledge.request_timeout_seconds == 9.5
    assert knowledge.request_delay_seconds == 0.0
    assert knowledge.cache_ttl_seconds == 60
    assert knowledge.max_download_bytes == 2048
    assert knowledge.max_github_files == 3
    assert knowledge.chunk_size == 640
    assert knowledge.chunk_overlap == 64
    assert knowledge.allowed_domains == ("example.com", "docs.example.com")


def test_unknown_knowledge_key_raises(tmp_path):
    path = _write_config(tmp_path, "[knowledge]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown knowledge config keys"):
        load_settings(path, env={})


def test_knowledge_chunk_overlap_must_be_smaller(tmp_path):
    path = _write_config(tmp_path, "[knowledge]\nchunk_size = 100\nchunk_overlap = 100\n")
    with pytest.raises(ConfigError, match="chunk_overlap"):
        load_settings(path, env={})


def test_knowledge_allowed_domains_reject_urls():
    from mcai.config import KnowledgeSettings

    with pytest.raises(ConfigError, match="hostname"):
        KnowledgeSettings(allowed_domains=("https://example.com/path",))


def test_knowledge_negative_delay_rejected():
    from mcai.config import KnowledgeSettings

    with pytest.raises(ConfigError, match="non-negative"):
        KnowledgeSettings(request_delay_seconds=-1)


def test_embedding_defaults():
    settings = Settings()
    assert settings.embeddings.provider == "local-hash"
    assert settings.embeddings.dimensions == 512
    assert settings.embeddings.enabled is True
    assert settings.to_dict()["embeddings"]["provider"] == "local-hash"
    assert "api_key" not in settings.to_dict()["embeddings"]


def test_embedding_toml(tmp_path):
    path = _write_config(
        tmp_path,
        """
[embeddings]
provider = "openai"
model = "test-embed"
dimensions = 256
base_url = "https://embed.example.com/v1"
api_key_env = "TEST_EMBED_KEY"
timeout_seconds = 12
batch_size = 8
hybrid_weight = 0.7
candidate_limit = 20
""",
    )
    settings = load_settings(path, env={})
    assert settings.embeddings.provider == "openai"
    assert settings.embeddings.model == "test-embed"
    assert settings.embeddings.dimensions == 256
    assert settings.embeddings.base_url == "https://embed.example.com/v1"
    assert settings.embeddings.api_key_env == "TEST_EMBED_KEY"
    assert settings.embeddings.hybrid_weight == 0.7
    assert settings.embeddings.candidate_limit == 20


def test_embedding_env_overrides():
    settings = load_settings(
        env={
            "MCAI_EMBEDDINGS_PROVIDER": "none",
            "MCAI_EMBEDDINGS_MODEL": "env-model",
            "MCAI_EMBEDDINGS_DIMENSIONS": "128",
            "MCAI_EMBEDDINGS_HYBRID_WEIGHT": "0.25",
            "MCAI_EMBEDDINGS_BATCH_SIZE": "4",
        }
    )
    assert settings.embeddings.provider == "none"
    assert settings.embeddings.model == "env-model"
    assert settings.embeddings.dimensions == 128
    assert settings.embeddings.hybrid_weight == 0.25
    assert settings.embeddings.batch_size == 4
    assert settings.embeddings.enabled is False


def test_unknown_embedding_key_raises(tmp_path):
    path = _write_config(tmp_path, "[embeddings]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown embeddings config keys"):
        load_settings(path, env={})


def test_openai_embedding_provider_requires_base_url():
    from mcai.config import EmbeddingSettings

    with pytest.raises(ConfigError, match="base_url"):
        EmbeddingSettings(provider="openai", model="m")


def test_embedding_dimensions_bounds():
    from mcai.config import EmbeddingSettings

    with pytest.raises(ConfigError, match="between 8 and 4096"):
        EmbeddingSettings(dimensions=4)
    with pytest.raises(ConfigError, match="between 8 and 4096"):
        EmbeddingSettings(dimensions=8192)


def test_embedding_hybrid_weight_bounds():
    from mcai.config import EmbeddingSettings

    with pytest.raises(ConfigError, match="between 0 and 1"):
        EmbeddingSettings(hybrid_weight=1.5)


def test_embedding_api_key_env_must_be_a_name():
    from mcai.config import EmbeddingSettings

    with pytest.raises(ConfigError, match="environment variable name"):
        EmbeddingSettings(api_key_env="not a name")


def test_llm_defaults_and_to_dict():
    settings = Settings()
    assert settings.llm.provider == "none"
    assert settings.llm.model == "gpt-4o-mini"
    assert settings.llm.enabled is False
    assert settings.to_dict()["llm"]["provider"] == "none"
    assert "api_key" not in settings.to_dict()["llm"]


def test_llm_toml(tmp_path):
    path = _write_config(
        tmp_path,
        """
[llm]
provider = "openai"
model = "test-model"
base_url = "https://llm.example.com/v1"
api_key_env = "TEST_LLM_KEY"
timeout_seconds = 12
max_tokens = 256
temperature = 0.1
max_sources = 4
max_source_chars = 1200
""",
    )
    settings = load_settings(path, env={})
    assert settings.llm.provider == "openai"
    assert settings.llm.model == "test-model"
    assert settings.llm.base_url == "https://llm.example.com/v1"
    assert settings.llm.api_key_env == "TEST_LLM_KEY"
    assert settings.llm.max_tokens == 256
    assert settings.llm.temperature == 0.1
    assert settings.llm.max_sources == 4


def test_llm_env_overrides():
    settings = load_settings(
        env={
            "MCAI_LLM_PROVIDER": "openai",
            "MCAI_LLM_MODEL": "env-model",
            "MCAI_LLM_BASE_URL": "https://env.example.com/v1",
            "MCAI_LLM_API_KEY_ENV": "ENV_LLM_KEY",
            "MCAI_LLM_MAX_TOKENS": "99",
            "MCAI_LLM_TEMPERATURE": "0.5",
        }
    )
    assert settings.llm.provider == "openai"
    assert settings.llm.model == "env-model"
    assert settings.llm.base_url == "https://env.example.com/v1"
    assert settings.llm.api_key_env == "ENV_LLM_KEY"
    assert settings.llm.max_tokens == 99
    assert settings.llm.temperature == 0.5


def test_unknown_llm_key_raises(tmp_path):
    path = _write_config(tmp_path, "[llm]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown llm config keys"):
        load_settings(path, env={})


def test_runtime_defaults():
    settings = Settings()
    assert settings.runtime.container_engine == "auto"
    assert settings.runtime.runtime_root == Path("data/runtime")
    assert settings.runtime.network == "none"
    assert settings.runtime.memory_limit == "4g"
    assert settings.to_dict()["runtime"]["network"] == "none"


def test_runtime_config_and_env_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = _write_config(
        tmp_path,
        f"""
[runtime]
container_engine = "podman"
image_client = "client:test"
image_server = "server:test"
runtime_root = "{tmp_path / 'runtime'}"
memory_limit = "2g"
cpu_limit = 1.5
pids_limit = 32
network = "none"
shutdown_grace_seconds = 5
""",
    )
    settings = load_settings(
        path,
        env={
            "MCAI_RUNTIME_ENGINE": "docker",
            "MCAI_RUNTIME_MEMORY": "3g",
            "MCAI_RUNTIME_CPUS": "2.5",
            "MCAI_RUNTIME_SCREENSHOTS": "false",
        },
    )

    assert settings.runtime.container_engine == "docker"
    assert settings.runtime.image_client == "client:test"
    assert settings.runtime.image_server == "server:test"
    assert settings.runtime.runtime_root == tmp_path / "runtime"
    assert settings.runtime.memory_limit == "3g"
    assert settings.runtime.cpu_limit == 2.5
    assert settings.runtime.pids_limit == 32
    assert settings.runtime.shutdown_grace_seconds == 5
    assert settings.runtime.screenshots is False


def test_runtime_rejects_unsafe_network_and_memory(tmp_path):
    for body in (
        '[runtime]\nnetwork = "bridge"\n',
        '[runtime]\nmemory_limit = "lots"\n',
    ):
        path = _write_config(tmp_path, body)
        with pytest.raises(ConfigError):
            load_settings(path, env={})


def test_runtime_host_and_capture_config_and_env_overrides(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
[runtime]
backend = "host"
allow_host_execution = true
display = ":99"
capture_screenshots = true
capture_start_delay_seconds = 2
capture_timeout_seconds = 30
capture_interval_seconds = 1
max_screenshots = 2
runtime_root = "{tmp_path / 'runtime'}"
""",
    )
    settings = load_settings(
        path,
        env={
            "MCAI_RUNTIME_BACKEND": "container",
            "MCAI_RUNTIME_ALLOW_HOST": "false",
            "MCAI_RUNTIME_DISPLAY": ":101",
            "MCAI_RUNTIME_CAPTURE": "false",
            "MCAI_RUNTIME_CAPTURE_TIMEOUT": "45",
            "MCAI_RUNTIME_MAX_SCREENSHOTS": "4",
        },
    )
    assert settings.runtime.backend == "container"
    assert settings.runtime.allow_host_execution is False
    assert settings.runtime.display == ":101"
    assert settings.runtime.capture_screenshots is False
    assert settings.runtime.capture_start_delay_seconds == 2.0
    assert settings.runtime.capture_timeout_seconds == 45.0
    assert settings.runtime.capture_interval_seconds == 1.0
    assert settings.runtime.max_screenshots == 4
    assert settings.to_dict()["runtime"]["backend"] == "container"
    assert settings.to_dict()["runtime"]["display"] == ":101"


def test_runtime_rejects_unsafe_backend_and_display(tmp_path):
    for body in (
        '[runtime]\nbackend = "shell"\n',
        '[runtime]\ndisplay = ":0; rm -rf /"\n',
        '[runtime]\nmax_screenshots = 0\n',
    ):
        path = _write_config(tmp_path, body)
        with pytest.raises(ConfigError):
            load_settings(path, env={})


def test_vision_defaults_and_serialization():
    settings = Settings()
    assert settings.vision.provider == "none"
    assert settings.vision.api_key_env == "MCAI_VISION_API_KEY"
    assert settings.vision.max_images == 4
    assert settings.vision.report_root == Path("data/vision")
    data = settings.to_dict()["vision"]
    assert data["provider"] == "none"
    assert data["max_image_pixels"] == 20_000_000


def test_vision_toml_and_env_overrides(tmp_path):
    path = _write_config(
        tmp_path,
        f"""
[vision]
provider = "openai"
model = "vision-test"
base_url = "https://vision.example/v1"
api_key_env = "TEST_VISION_KEY"
max_images = 2
max_image_bytes = 5000
max_image_pixels = 100000
min_image_dimension = 8
report_root = "{tmp_path / 'reports'}"
""",
    )
    settings = load_settings(
        path,
        env={
            "MCAI_VISION_MODEL": "vision-env",
            "MCAI_VISION_MAX_IMAGES": "3",
            "MCAI_VISION_REPORT_ROOT": str(tmp_path / "env-reports"),
        },
    )
    assert settings.vision.provider == "openai"
    assert settings.vision.model == "vision-env"
    assert settings.vision.max_images == 3
    assert settings.vision.max_image_bytes == 5000
    assert settings.vision.report_root == tmp_path / "env-reports"


def test_vision_rejects_unknown_provider_and_bad_limits(tmp_path):
    path = _write_config(tmp_path, '[vision]\nprovider = "magic"\n')
    with pytest.raises(ConfigError, match="vision.provider"):
        load_settings(path, env={})

    path = _write_config(tmp_path, "[vision]\nmax_images = 0\n")
    with pytest.raises(ConfigError, match="max_images"):
        load_settings(path, env={})

    path = _write_config(tmp_path, "[vision]\nmax_image_pixels = 0\n")
    with pytest.raises(ConfigError, match="max_image_pixels"):
        load_settings(path, env={})


def test_unknown_vision_key_raises(tmp_path):
    path = _write_config(tmp_path, "[vision]\nbogus = 1\n")
    with pytest.raises(ConfigError, match="unknown vision config keys"):
        load_settings(path, env={})
