from backend.api.pipeline_state import get_pipeline, reset_pipeline, update_pipeline


def test_pipeline_state_is_resettable_and_copy_safe():
    reset_pipeline()
    update_pipeline("ai_engine", "running")
    snapshot = get_pipeline()
    assert snapshot["ai_engine"]["status"] == "running"

    snapshot["ai_engine"]["status"] = "corrupted"
    assert get_pipeline()["ai_engine"]["status"] == "running"
