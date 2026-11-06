import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Asset, Profile
from app.services import comfy_engine


def make_db():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def test_generic_comfy_template_submit_and_collect(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    generated_dir = tmp_path / "generated"
    workflow_dir.mkdir()

    workflow = {
        "1": {
            "class_type": "TestNode",
            "inputs": {
                "text": "{{POSITIVE_PROMPT}}",
                "negative": "{{NEGATIVE_PROMPT}}",
                "seed": "{{SEED}}",
                "prefix": "{{FILENAME_PREFIX}}",
                "width": "{{WIDTH}}",
                "height": "{{HEIGHT}}",
                "batch_size": "{{BATCH_SIZE}}",
                "cfg": "{{CFG}}",
            },
        }
    }
    (workflow_dir / "social_image.json").write_text(json.dumps(workflow), encoding="utf-8")
    (workflow_dir / "social_image.meta.json").write_text(json.dumps({
        "name": "Social Image",
        "description": "General social generation",
        "category": "image",
    }), encoding="utf-8")

    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))
    monkeypatch.setenv("CONTENT_OS_GENERATED_DIR", str(generated_dir))

    templates = comfy_engine.list_templates()
    assert len(templates) == 1
    assert templates[0]["id"] == "social_image"
    assert set(templates[0]["slots"]) == {
        "POSITIVE_PROMPT", "NEGATIVE_PROMPT", "SEED", "FILENAME_PREFIX",
        "WIDTH", "HEIGHT", "BATCH_SIZE", "CFG",
    }

    with patch("app.services.comfy_engine.comfyui_api.queue_prompt", return_value={
        "prompt_id": "prompt-123", "number": 7,
    }) as queue:
        queued = comfy_engine.submit(
            "social_image",
            positive_prompt="clean editorial photo",
            negative_prompt="text artifacts",
            seed=42,
            filename_prefix="content_os/demo",
            width=1080,
            height=1350,
            inputs={"CFG": 5.5, "BATCH_SIZE": 4},
            client_id="content-os-test",
        )

    assert queued["prompt_id"] == "prompt-123"
    rendered = queue.call_args.args[0]
    inputs = rendered["1"]["inputs"]
    assert inputs["text"] == "clean editorial photo"
    assert inputs["negative"] == "text artifacts"
    assert inputs["seed"] == 42
    assert inputs["width"] == 1080
    assert inputs["height"] == 1350
    assert inputs["batch_size"] == 4
    assert inputs["cfg"] == 5.5

    db = make_db()
    db.add(Profile(
        id="brand", name="Brand", profile_type="brand",
        description="", tone_prompt="", media_folder="",
    ))
    db.commit()

    history_payload = {
        "prompt-123": {
            "status": {"completed": True},
            "outputs": {
                "9": {
                    "images": [{
                        "filename": "result.png",
                        "subfolder": "content_os/demo",
                        "type": "output",
                    }]
                }
            },
        }
    }
    fake_png = b"not-a-real-png-but-valid-for-hash"
    with patch("app.services.comfy_engine.comfyui_api.history", return_value=history_payload), \
         patch("app.services.comfy_engine.comfyui_api.fetch_output", return_value=fake_png):
        collected = comfy_engine.collect_to_library(
            db, profile_id="brand", prompt_id="prompt-123", template_id="social_image",
        )

    assert collected["status"] == "completed"
    assert len(collected["registered_assets"]) == 1

    asset = db.scalar(select(Asset).where(Asset.profile_id == "brand"))
    assert asset is not None
    assert asset.source == "comfyui"
    assert asset.filename == "result.png"
    assert Path(asset.path).read_bytes() == fake_png
    tags = json.loads(asset.tags)
    assert "generated" in tags
    assert "comfyui" in tags
    assert "template:social_image" in tags
    assert "prompt:prompt-123" in tags

    # Re-collecting the same output is idempotent by content hash.
    with patch("app.services.comfy_engine.comfyui_api.history", return_value=history_payload), \
         patch("app.services.comfy_engine.comfyui_api.fetch_output", return_value=fake_png):
        comfy_engine.collect_to_library(
            db, profile_id="brand", prompt_id="prompt-123", template_id="social_image",
        )
    assert len(db.scalars(select(Asset).where(Asset.profile_id == "brand")).all()) == 1


def test_unresolved_template_slot_is_rejected(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    workflow_dir.mkdir()
    (workflow_dir / "broken.json").write_text(json.dumps({
        "1": {"class_type": "TestNode", "inputs": {"value": "{{CUSTOM_REQUIRED}}"}}
    }), encoding="utf-8")
    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))

    try:
        comfy_engine.render_template("broken", positive_prompt="x")
    except ValueError as exc:
        assert "CUSTOM_REQUIRED" in str(exc)
    else:
        raise AssertionError("Expected unresolved placeholder failure")


def test_template_filename_with_spaces_and_parentheses_is_supported(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    workflow_dir.mkdir()
    workflow = {
        "1": {
            "class_type": "TestNode",
            "inputs": {
                "text": "{{POSITIVE_PROMPT}}",
                "seed": "{{SEED}}",
                "prefix": "{{FILENAME_PREFIX}}",
            },
        }
    }
    name = "generowanie grafiki (comfyUI)"
    (workflow_dir / f"{name}.json").write_text(json.dumps(workflow), encoding="utf-8")
    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))

    templates = comfy_engine.list_templates()
    assert [x["id"] for x in templates] == [name]

    with patch("app.services.comfy_engine.comfyui_api.queue_prompt", return_value={
        "prompt_id": "prompt-human-name", "number": 1,
    }):
        queued = comfy_engine.submit(
            name,
            positive_prompt="test",
            seed=42,
            filename_prefix="content_os/test",
        )

    assert queued["template_id"] == name
    assert queued["prompt_id"] == "prompt-human-name"


def test_blank_seed_becomes_valid_random_integer(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    workflow_dir.mkdir()
    (workflow_dir / "random_seed.json").write_text(json.dumps({
        "1": {
            "class_type": "KSampler",
            "inputs": {"seed": "{{SEED}}", "text": "{{POSITIVE_PROMPT}}"},
        }
    }), encoding="utf-8")
    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))

    with patch("app.services.comfy_engine.comfyui_api.queue_prompt", return_value={
        "prompt_id": "prompt-random", "number": 2,
    }) as queue:
        comfy_engine.submit("random_seed", positive_prompt="test", seed=None)

    rendered = queue.call_args.args[0]
    generated_seed = rendered["1"]["inputs"]["seed"]
    assert isinstance(generated_seed, int)
    assert 0 <= generated_seed < 2**63


def test_preview_output_uses_existing_comfy_fetch_path(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    workflow_dir.mkdir()
    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))

    history_payload = {
        "prompt-preview": {
            "status": {"completed": True},
            "outputs": {
                "9": {
                    "images": [{
                        "filename": "preview.png",
                        "subfolder": "content_os/demo",
                        "type": "output",
                    }]
                }
            },
        }
    }
    with patch("app.services.comfy_engine.comfyui_api.history", return_value=history_payload):
        state = comfy_engine.inspect("prompt-preview")

    assert state["status"] == "completed"
    assert state["outputs"][0]["filename"] == "preview.png"
    assert state["outputs"][0]["kind"] == "images"


def test_generation_options_are_read_from_comfy_object_info():
    payload = {
        "UNETLoader": {"input": {"required": {"unet_name": [["model-a.safetensors", "model-b.safetensors"]]}}},
        "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["checkpoint-a.safetensors"]]}}},
        "VAELoader": {"input": {"required": {"vae_name": [["ae.safetensors"]]}}},
        "CLIPLoader": {"input": {"required": {"clip_name": [["qwen.safetensors"]]}}},
        "LoraLoader": {"input": {"required": {"lora_name": [["detail.safetensors"]]}}},
        "KSampler": {"input": {"required": {
            "sampler_name": [["res_multistep", "euler"]],
            "scheduler": [["simple", "normal"]],
        }}},
    }
    with patch("app.services.comfy_engine.comfyui_api.object_info", return_value=payload):
        options = comfy_engine.generation_options()

    assert options["unet_models"] == ["model-a.safetensors", "model-b.safetensors"]
    assert options["checkpoints"] == ["checkpoint-a.safetensors"]
    assert options["vae_models"] == ["ae.safetensors"]
    assert options["clip_models"] == ["qwen.safetensors"]
    assert options["loras"] == ["detail.safetensors"]
    assert options["samplers"] == ["res_multistep", "euler"]
    assert options["schedulers"] == ["simple", "normal"]


def test_template_metadata_exposes_runtime_defaults(tmp_path, monkeypatch):
    workflow_dir = tmp_path / "workflows"
    workflow_dir.mkdir()
    (workflow_dir / "runtime.json").write_text(json.dumps({
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "{{UNET_MODEL}}"}}
    }), encoding="utf-8")
    (workflow_dir / "runtime.meta.json").write_text(json.dumps({
        "name": "Runtime model",
        "defaults": {"UNET_MODEL": "default.safetensors", "STEPS": 8},
        "model_control": {"kind": "unet", "slot": "UNET_MODEL"},
    }), encoding="utf-8")
    monkeypatch.setenv("COMFYUI_WORKFLOW_DIR", str(workflow_dir))

    row = comfy_engine.list_templates()[0]
    assert row["defaults"]["UNET_MODEL"] == "default.safetensors"
    assert row["model_control"] == {"kind": "unet", "slot": "UNET_MODEL"}
