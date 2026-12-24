"""Event exposure của thí nghiệm do backend quyết định (tracking-and-experiment 4.3)."""

from ecom_common.experiments import Choice
from ecom_events.envelope import Actor, Envelope, ExperimentAssignment, build_envelope

TOPIC = "experiment.exposure.logged.v1"


def assignment(choice: Choice | None) -> list[ExperimentAssignment]:
    return [ExperimentAssignment(experiment_id=choice.experiment_id, variant=choice.variant)] if choice else []


def build_exposure(choice: Choice, *, surface: str, producer: str, user_id: str | None = None,
                   session_id: str | None = None, anonymous_id: str | None = None) -> Envelope:
    """Gọi lúc biến thể **đã** ảnh hưởng tới câu trả lời, không phải lúc gán nhóm."""
    return build_envelope(
        TOPIC, {"experiment_id": choice.experiment_id, "variant": choice.variant, "unit": choice.unit,
                "unit_id": choice.unit_id, "surface": surface},
        producer=producer, actor=Actor(type="user", id=user_id or "anonymous"), user_id=user_id,
        session_id=session_id, anonymous_id=anonymous_id, experiment_assignments=assignment(choice))
