import json
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_REVISION = "5df8da1a719944671ebdae201991efdde512662c"


def test_molmo3_manifest_matches_pinned_upstream_config_facts():
    manifest = json.loads((ROOT / "models/molmo3-4b.json").read_text(encoding="utf-8"))

    assert manifest["source"]["repo_id"] == "allenai/Molmo3-4B"
    assert manifest["source"]["revision"] == UPSTREAM_REVISION
    assert manifest["identity"]["architecture"] == "Molmo3ForConditionalGeneration"
    assert manifest["identity"]["model_type"] == "molmo3"

    language = manifest["architecture_profile"]["language_model"]
    assert language["layers"] == 36
    assert language["hidden_size"] == 2560
    assert language["intermediate_size"] == 9728
    assert language["attention_heads"] == 32
    assert language["key_value_heads"] == 8
    assert language["vocabulary_size"] == 152064
    assert language["tied_embeddings"] is False

    vision = manifest["architecture_profile"]["vision_encoder"]
    assert vision["layers"] == 25
    assert vision["selected_feature_layer_indices"] == [24, 18]
    assert vision["technical_report_layer_count"] == 27
    assert "Preserve both observations" in vision["layer_count_discrepancy"]


def test_molmo3_manifest_does_not_overstate_runtime_or_memory_readiness():
    manifest = json.loads((ROOT / "models/molmo3-4b.json").read_text(encoding="utf-8"))

    assert manifest["runtime"]["inference_ready"] is False
    assert manifest["runtime"]["native_cpu_forward_implemented"] is False
    assert manifest["runtime"]["native_vulkan_full_graph_implemented"] is False
    assert manifest["resource_targets"]["host_ram_gib"] == 4
    assert manifest["resource_targets"]["vram_gib"] == 2
    assert manifest["resource_targets"]["upstream_gpu_recommendation_gib"] == 16
    assert manifest["verification"]["target_memory_verified"] is False
    assert manifest["checkpoint"]["tensor_inventory_verified"] is False


def test_molmo3_reference_dependencies_are_separate_from_olmo3_reference_stack():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]

    assert "transformers>=4.57.6,<5" in extras["reference"]
    assert "transformers>=5.26" in extras["molmo3-reference"]
    assert "torch>=2.10" in extras["molmo3-reference"]
    assert "torchvision" in extras["molmo3-reference"]
    assert "torchcodec>=0.11" in extras["molmo3-video-reference"]
