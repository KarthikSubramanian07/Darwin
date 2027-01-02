"""Central config: env, feature flags, and demo-tuned run parameters.

Every sponsor integration is independently disableable. With all three FEATURES off,
Darwin runs fully offline (local sandbox + local scorer + canned mutations) and the
fitness curve must still climb. That flag-off path is the demo floor.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _flag(name: str, default: str = "1") -> bool:
    return os.getenv(name, default).strip() not in ("0", "false", "False", "")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Features:
    daytona: bool = field(default_factory=lambda: _flag("FEATURE_DAYTONA"))
    braintrust: bool = field(default_factory=lambda: _flag("FEATURE_BRAINTRUST"))
    fireworks: bool = field(default_factory=lambda: _flag("FEATURE_FIREWORKS"))


@dataclass(frozen=True)
class Config:
    # --- secrets ---
    daytona_api_key: str = field(default_factory=lambda: os.getenv("DAYTONA_API_KEY", ""))
    braintrust_api_key: str = field(default_factory=lambda: os.getenv("BRAINTRUST_API_KEY", ""))
    fireworks_api_key: str = field(default_factory=lambda: os.getenv("FIREWORKS_API_KEY", ""))
    fireworks_base_url: str = field(
        default_factory=lambda: os.getenv(
            "FIREWORKS_BASE_URL", "https://api.fireworks.ai/inference/v1"
        )
    )
    # Route model inference (mutation + race) through the Braintrust gateway so every call is
    # traced and scored in Braintrust. Provider key lives in Braintrust AI-providers settings.
    use_braintrust_gateway: bool = field(
        default_factory=lambda: _flag("USE_BRAINTRUST_GATEWAY")
    )
    braintrust_gateway_url: str = field(
        default_factory=lambda: os.getenv(
            "BRAINTRUST_GATEWAY_URL", "https://gateway.braintrust.dev/v1"
        )
    )

    # --- feature flags ---
    features: Features = field(default_factory=Features)
    # Opt-in: without Daytona, run model-written code on this machine, which is not isolated.
    # Stricter than _flag: only an explicit yes counts.
    allow_local_exec: bool = field(
        default_factory=lambda: os.getenv("DARWIN_ALLOW_LOCAL_EXEC", "").strip().lower()
        in ("1", "true")
    )

    # --- run params (demo-tuned defaults) ---
    population_size: int = field(default_factory=lambda: _int("POPULATION_SIZE", 8))
    generations: int = field(default_factory=lambda: _int("GENERATIONS", 6))
    elite_k: int = field(default_factory=lambda: _int("ELITE_K", 2))
    max_total_sandboxes: int = field(default_factory=lambda: _int("MAX_TOTAL_SANDBOXES", 48))
    max_wall_clock_s: int = field(default_factory=lambda: _int("MAX_WALL_CLOCK_S", 180))
    random_seed: int = field(default_factory=lambda: _int("RANDOM_SEED", 1337))
    # Only 1 is accepted: there is no approval step during a run (see main.build_engine).
    auto_approve: bool = field(default_factory=lambda: _flag("AUTO_APPROVE"))
    # demo: generation index at which one deliberately-regressing canary child is seeded so the
    # auto-reject + rollback beat happens on stage (SPEC section 7). -1 = off.
    seed_regression_gen: int = field(default_factory=lambda: _int("SEED_REGRESSION_GEN", -1))


    @property
    def model_calls_enabled(self) -> bool:
        """True when a model writes the mutations, False when they come from the built-in ladder."""
        return bool(self.features.fireworks and self.fireworks_api_key)

def load_config() -> Config:
    """Build a Config from the current environment."""
    return Config()
