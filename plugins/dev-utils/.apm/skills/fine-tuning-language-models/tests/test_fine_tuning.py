"""
Purpose:
    Offline tests for the fine-tuning scripts. No GPU, network or training stack.

Key Input Dependencies:
    - pytest. The YAML template test also needs PyYAML and is skipped without it.

Usage:
    python3 -m pytest tests -q
"""

import json
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import build_eval_payloads
import chat_dataset
import generate_modelfile
import train

EXAMPLES = SKILL / "assets" / "examples"


def turn(role, content):
    return {"role": role, "content": content}


GOOD = {"messages": [turn("user", "Where is my order?"), turn("assistant", "In transit.")]}


def write_rows(path, *rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return path


@pytest.fixture
def config(tmp_path):
    """A JSON config, so these tests do not need PyYAML."""
    data = write_rows(tmp_path / "train.jsonl", GOOD)
    cfg = {
        "base_model": "example/model",
        "data": {"train_file": str(data), "classification": "internal"},
        "lora": {"r": 8, "lora_alpha": 8, "lora_dropout": 0.0, "target_modules": ["q_proj"]},
        "training": {"seed": 1, "learning_rate": 0.1, "per_device_train_batch_size": 2, "warmup_ratio": 0.03},
        "export": {"output_dir": str(tmp_path / "out"), "hub_adapter_repo": "example/adapter"},
        "profiles": {"smoke": {"load_in_4bit": True, "max_seq_length": 64, "per_device_train_batch_size": 1}},
    }

    def save(**changes):
        for section, values in changes.items():
            cfg[section] = {**cfg[section], **values} if isinstance(values, dict) else values
        path = tmp_path / "config.json"
        path.write_text(json.dumps(cfg))
        return str(path)

    return save


@pytest.mark.parametrize(
    "messages",
    [
        None,
        [],
        ["text"],
        [turn("robot", "hi"), turn("assistant", "hi")],
        [turn("user", "  "), turn("assistant", "hi")],
        [turn("user", None), turn("assistant", "hi")],
        [turn("user", "hi")],
        [turn("system", "only")],
        [turn("assistant", "hi"), turn("user", "hi")],
        [turn("user", "a"), turn("user", "b"), turn("assistant", "c")],
        [turn("user", "a"), turn("system", "b"), turn("assistant", "c")],
        [{**turn("user", "a"), "name": "x"}, turn("assistant", "c")],
    ],
)
def test_invalid_messages_are_rejected(messages):
    assert chat_dataset.check_messages(messages)


def test_bundled_examples_are_valid():
    report = chat_dataset.validate_dataset(EXAMPLES / "train.jsonl", EXAMPLES / "eval.jsonl")
    assert report["valid"] and report["train"]["rows"] == 3


def test_empty_and_malformed_files_fail_without_showing_text(tmp_path, capsys):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("\n")
    assert chat_dataset.main([str(empty)]) == 1
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"messages": "SECRET"}\nSECRET not json\n[1]\n')
    capsys.readouterr()
    assert chat_dataset.main([str(bad)]) == 1
    out = capsys.readouterr().out
    assert "SECRET" not in out
    assert [p["line"] for p in json.loads(out)["train"]["problems"]] == [1, 2, 3]
    assert chat_dataset.main([str(tmp_path / "absent.jsonl")]) == 2


def test_unicode_line_separator_stays_inside_its_row(tmp_path):
    row = {"messages": [turn("user", "one\u2028two"), turn("assistant", "ok")]}
    rows, problems = chat_dataset.load_chat_rows(write_rows(tmp_path / "u.jsonl", row, GOOD))
    assert rows == [row, GOOD] and not problems


def test_overlap_ignores_case_and_spacing(tmp_path):
    same = {"messages": [turn("user", "where  is MY order?"), turn("assistant", "Lost.")]}
    report = chat_dataset.validate_dataset(
        write_rows(tmp_path / "t.jsonl", GOOD), write_rows(tmp_path / "e.jsonl", same)
    )
    assert report["overlap"] == {"shared_rows": 0, "shared_questions": 1} and not report["valid"]


def test_manifest_must_match_the_data(tmp_path):
    data = write_rows(tmp_path / "t.jsonl", GOOD)
    manifest = tmp_path / "manifest.json"
    digest = chat_dataset.summarize(data)[0]["sha256"]
    manifest.write_text(json.dumps({"classification": "internal", "files": {"t.jsonl": digest}}))
    assert chat_dataset.validate_dataset(data, manifest=manifest)["valid"]
    write_rows(data, GOOD, GOOD)
    assert not chat_dataset.validate_dataset(data, manifest=manifest)["valid"]


def test_dry_run_resolves_and_writes_nothing(config, tmp_path, capsys):
    path = config()
    before = sorted(tmp_path.rglob("*"))
    assert train.main(["--config", path, "--dry-run", "--base-model", "example/other"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["base_model"] == "example/other"
    assert result["runtime"] == {"load_in_4bit": True, "max_seq_length": 64}
    assert result["training"]["per_device_train_batch_size"] == 1
    assert result["resolved"]["dataset"]["status"] == "valid" and not result["resolved"]["blockers"]
    assert sorted(tmp_path.rglob("*")) == before
    assert not {"torch", "unsloth", "trl"} & set(sys.modules)


def test_dry_run_reports_missing_and_rejects_invalid_data(config, tmp_path, capsys):
    path = config()
    assert train.main(["--config", path, "--dry-run", "--dataset", str(tmp_path / "later.jsonl")]) == 0
    assert "dataset is missing" in capsys.readouterr().err
    bad = write_rows(tmp_path / "bad.jsonl", {"messages": []})
    assert train.main(["--config", path, "--dry-run", "--dataset", str(bad)]) == 1
    assert train.main(["--config", path, "--dataset", str(bad)]) == 1


def test_config_problems_are_explained(config, tmp_path, capsys):
    assert train.main(["--config", config(), "--profile", "huge", "--dry-run"]) == 2
    assert "available: smoke" in capsys.readouterr().err
    assert train.main(["--config", str(tmp_path / "none.json"), "--dry-run"]) == 2
    assert train.main(["--config", config(profiles={"smoke": {}}), "--dry-run"]) == 2
    assert "load_in_4bit" in capsys.readouterr().err


@pytest.mark.parametrize(
    "classification, export, token, allowed",
    [
        ("public", {}, True, True),
        ("internal", {}, True, True),
        ("internal", {"hub_private": False}, True, False),
        ("restricted", {}, True, False),
        ("", {}, True, False),
        ("public", {}, False, False),
        ("public", {"hub_adapter_repo": ""}, True, False),
    ],
)
def test_push_needs_token_repository_and_classification(
    config, monkeypatch, capsys, classification, export, token, allowed
):
    monkeypatch.setenv("HF_TOKEN", "SECRET") if token else monkeypatch.delenv("HF_TOKEN", raising=False)
    path = config(data={"classification": classification}, export=export)
    assert train.main(["--config", path, "--dry-run", "--push"]) == 0
    out = capsys.readouterr()
    assert (not json.loads(out.out)["resolved"]["blockers"]) is allowed
    assert "SECRET" not in out.out + out.err
    if not allowed:
        assert train.main(["--config", path, "--push"]) == 2


def test_stricter_manifest_classification_wins(config, tmp_path):
    manifest = tmp_path / "manifest.json"
    digest = chat_dataset.summarize(tmp_path / "train.jsonl")[0]["sha256"]
    manifest.write_text(json.dumps({"classification": "restricted", "files": {"train.jsonl": digest}}))
    cfg = train.load_config(Path(config(data={"classification": "public", "manifest": str(manifest)})), "smoke")
    assert train.inspect_data(cfg)["classification"] == "restricted"


def test_upload_is_off_without_push_even_if_the_config_asks(config, tmp_path):
    cfg = train.load_config(Path(config(training={"push_to_hub": True})), "smoke")
    fields = {"push_to_hub", "hub_model_id", "hub_private_repo", "max_length", "warmup_steps"}
    off = train.sft_arguments(cfg, tmp_path, True, False, fields)
    assert off["push_to_hub"] is False and "hub_model_id" not in off
    assert off["max_length"] == 64 and off["warmup_steps"] == 0.03
    on = train.sft_arguments(cfg, tmp_path, True, True, fields)
    assert on["push_to_hub"] is True and on["hub_private_repo"] is True


def test_resume_and_export_need_earlier_output(config, capsys):
    path = config()
    assert train.main(["--config", path, "--resume"]) == 2
    assert train.main(["--config", path, "--stage", "gguf"]) == 2
    err = capsys.readouterr().err
    assert "needs a checkpoint" in err and "no adapter" in err


def test_template_config_resolves_every_profile(capsys):
    yaml = pytest.importorskip("yaml")
    template = SKILL / "assets" / "configs" / "training_config.yaml"
    for profile in yaml.safe_load(template.read_text())["profiles"]:
        args = ["--config", str(template), "--profile", profile, "--dataset", str(EXAMPLES / "train.jsonl")]
        assert train.main([*args, "--dry-run"]) == 0


def test_payloads_never_contain_the_expected_answer(tmp_path):
    out = tmp_path / "payloads"
    rows = write_rows(tmp_path / "p.jsonl", {"id": "a", **GOOD}, {"id": "b", "prompt": "Hi"})
    assert build_eval_payloads.main(["--prompts", str(rows), "--out-dir", str(out), "--system", "Be brief."]) == 0
    payload = json.loads((out / "a.json").read_text())
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]
    assert json.loads((out / "references.jsonl").read_text()) == {"id": "a", "expected": "In transit."}


@pytest.mark.parametrize("ids", [["../x"], ["a", "A"], [""], [3]])
def test_payload_ids_are_safe_file_names(tmp_path, ids):
    rows = write_rows(tmp_path / "p.jsonl", *({"id": i, "prompt": "Hi"} for i in ids))
    assert build_eval_payloads.main(["--prompts", str(rows), "--out-dir", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o").exists()


def test_modelfile_quotes_text_and_has_no_default_persona(tmp_path):
    text = generate_modelfile.generate_modelfile("m.gguf", 'Say "hi"\nthen stop.')
    assert 'SYSTEM """Say "hi"\nthen stop."""' in text
    assert "\nSYSTEM" not in generate_modelfile.generate_modelfile("m.gguf")
    with pytest.raises(ValueError):
        generate_modelfile.generate_modelfile("m.gguf", 'a """ b')
    template = tmp_path / "t.txt"
    template.write_text("{{ .Prompt }}")
    args = ["--gguf", "m.gguf", "--output", str(tmp_path / "Modelfile"), "--template-file", str(template)]
    assert generate_modelfile.main(args) == 2
    assert generate_modelfile.main([*args, "--stop", "<end>"]) == 0
