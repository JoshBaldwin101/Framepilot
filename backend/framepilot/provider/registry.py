"""Static model registry. Never silently substitute another model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelInfo:
    slug: str
    label: str
    efforts: tuple[str, ...]
    window: int
    max_output: int
    max_input: int | None
    supports_configuration_update: bool
    supports_all_turns: bool
    supports_image_compression: bool


MODELS: dict[str, ModelInfo] = {
    "gpt-6-luna": ModelInfo(
        slug="gpt-6-luna",
        label="GPT-6 Luna",
        efforts=("none", "low", "medium", "high", "xhigh", "max"),
        window=1_050_000,
        max_output=128_000,
        max_input=None,
        supports_configuration_update=True,
        supports_all_turns=True,
        supports_image_compression=True,
    ),
    "gpt-6.1-terra": ModelInfo(
        slug="gpt-6.1-terra",
        label="GPT-6.1 Terra",
        efforts=("none", "low", "medium", "high", "xhigh", "max"),
        window=1_050_000,
        max_output=128_000,
        max_input=None,
        supports_configuration_update=True,
        supports_all_turns=True,
        supports_image_compression=True,
    ),
    "gpt-6.2-sol": ModelInfo(
        slug="gpt-6.2-sol",
        label="GPT-6.2 Sol",
        efforts=("low", "medium", "high", "xhigh", "max"),
        window=1_050_000,
        max_output=128_000,
        max_input=922_000,
        supports_configuration_update=True,
        supports_all_turns=True,
        supports_image_compression=True,
    ),
}


def get_model(slug: str) -> ModelInfo:
    try:
        return MODELS[slug]
    except KeyError as exc:
        raise ValueError(f"Unknown model: {slug}") from exc


def validate_model_effort(slug: str, effort: str) -> None:
    info = get_model(slug)
    if effort not in info.efforts:
        raise ValueError(f"{info.label} does not allow reasoning effort {effort}")
